"""Cooperative parallel driver of PR-EO v2.

Each worker process runs ipmtc_preo2.solve with its own seed and exchanges
incumbents, candidate partitions and restart statistics through a Manager
dictionary. The returned schedule is the best one published by any worker.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from ipmtc_core import IPMTCInstance, load_instance, gpca_switches
from ipmtc_preo2 import Solution, signature, solve

RESTART_P = {"incumbent": 0.20, "pool": 0.30}
POOL_CAP = 24
POLL_SECONDS = 0.5


class Hooks:
    """Interface between a worker and the shared state of the pool."""
    def __init__(self, shared, lock, wid: int) -> None:
        """Bind the hooks to the shared dictionary, its lock and the worker id."""
        self.shared = shared
        self.lock = lock
        self.wid = wid
        self._last_poll = 0.0
        self._seen_mk = None
        self._pool = shared["pool"]
        self._sigs = shared["pool_sigs"]

    def publish(self, solution: Solution) -> None:
        """Publish a solution if it improves the shared best makespan."""
        value = solution.makespan
        if value >= self.shared["best_mk"]:
            return
        with self.lock:
            if value < self.shared["best_mk"]:
                self.shared["best_mk"] = value
                self.shared["best"] = [list(s) for s in solution.seqs]
                self.shared["best_by"] = self.wid

    def offer(self, solution: Solution) -> None:
        """Add a distinct solution to the shared pool of partitions."""
        sig = signature(solution)
        if sig in self._sigs:
            return
        with self.lock:
            if sig in self._sigs:
                return
            self._pool.append([list(s) for s in solution.seqs])
            self._sigs.append(sig)
            while len(self._pool) > POOL_CAP:
                self._pool.pop(0)
                self._sigs.pop(0)

    def incumbent(self, inst: IPMTCInstance) -> Optional[Solution]:
        """Return the shared incumbent at most once per polling interval."""
        now = time.perf_counter()
        if now - self._last_poll < POLL_SECONDS:
            return None
        self._last_poll = now
        value = self.shared["best_mk"]
        if self._seen_mk is not None and value >= self._seen_mk:
            return None
        self._seen_mk = value
        seqs = self.shared["best"]
        return Solution(inst, seqs) if seqs else None

    def restart_source(self, inst: IPMTCInstance, rng,
                       arm: Optional[str] = None) -> Optional[Solution]:
        """Return a restart solution from the shared incumbent, the pool or the combined source."""
        if arm == "incumbent":
            seqs = self.shared["best"]
            return Solution(inst, seqs) if seqs else None
        if arm == "pool":
            pool = list(self._pool)
            return Solution(inst, rng.choice(pool)) if pool else None
        if arm is None:
            draw = rng.random()
            if draw < RESTART_P["incumbent"]:
                seqs = self.shared["best"]
                if seqs:
                    return Solution(inst, seqs)
            elif draw < RESTART_P["incumbent"] + RESTART_P["pool"]:
                pool = list(self._pool)
                if pool:
                    return Solution(inst, rng.choice(pool))
        return None

    def bandit_state(self) -> Dict[str, Tuple[int, float]]:
        """Return the merged restart statistics of all workers."""
        return dict(self.shared.get("bandit", {}))

    def share_bandit(self, bandit) -> None:
        """Merge the local restart statistics into the shared ones."""
        with self.lock:
            merged = dict(self.shared.get("bandit", {}))
            for arm, (n, r) in bandit.snapshot().items():
                have = merged.get(arm, (0, 0.0))
                merged[arm] = (max(have[0], n), max(have[1], r))
            self.shared["bandit"] = merged


def _walker(path: str, budget: float, run_seed: int, wid: int,
            shared, lock, out, config=None, prior=None) -> None:
    """Worker entry point: run PR-EO v2 with the hooks and report the result."""
    try:
        result = solve(path, budget=budget, seed=run_seed * 10 ** 4 + wid,
                       hooks=Hooks(shared, lock, wid), config=config,
                       prior=prior)
        out.put((wid, True, int(result["makespan"]), result))
    except BaseException:
        import traceback
        out.put((wid, False, None, traceback.format_exc()))


def solve_pool(instance: str | Path, budget: float = 60.0, run_seed: int = 1,
               workers: Optional[int] = None, config=None,
               prior=None) -> Dict[str, object]:
    """Run the cooperative solver on one instance with the given budget, seed and worker count and
    return the best result.
    """
    workers = workers or mp.cpu_count()
    if workers <= 1:
        return solve(instance, budget=budget, seed=run_seed * 10 ** 4,
                     config=config, prior=prior)
    inst = load_instance(instance)
    manager = mp.Manager()
    shared = manager.dict(best=None, best_mk=float("inf"), best_by=-1,
                          pool=manager.list(), pool_sigs=manager.list(),
                          bandit={})
    lock = manager.Lock()
    out = manager.Queue()
    started = time.time()
    procs = [mp.Process(target=_walker,
                        args=(str(instance), budget, run_seed, w, shared, lock,
                              out, config, prior))
             for w in range(workers)]
    for p in procs:
        p.start()

    replies = []
    for _ in procs:
        try:
            replies.append(out.get(timeout=budget * 3 + 120))
        except Exception as exc:
            for q in procs:
                if q.is_alive():
                    q.terminate()
            raise RuntimeError(
                f"only {len(replies)} of {workers} walkers reported: {exc}")
    for p in procs:
        p.join(60)
        if p.is_alive():
            p.terminate()
            p.join()
            raise RuntimeError(f"walker {p.name} did not exit")
    failed = [(wid, tb) for wid, ok, _v, tb in replies if not ok]
    if failed:
        raise RuntimeError(
            f"{len(failed)} of {workers} walkers failed; first traceback:\n"
            f"{failed[0][1]}")
    bad_exit = [p.exitcode for p in procs if p.exitcode not in (0, None)]
    if bad_exit:
        raise RuntimeError(f"walker exit codes {bad_exit}")

    collected = [(wid, value, res) for wid, _ok, value, res in replies]
    if len(collected) != workers:
        raise RuntimeError(f"expected {workers} results, got {len(collected)}")
    wid, value, best = min(collected, key=lambda x: x[1])

    shared_seqs = shared["best"]
    if shared_seqs is not None and shared["best_mk"] < value:
        candidate = Solution(inst, [list(s) for s in shared_seqs])
        assert candidate.valid(), "shared incumbent is not a valid partition"
        verified = [sum(inst.processing[j] for j in s)
                    + inst.change_cost * gpca_switches(s, inst)
                    for s in candidate.seqs]
        assert max(verified) == shared["best_mk"], "shared incumbent mis-scored"
        best = dict(best)
        best["makespan"] = shared["best_mk"]
        best["machine_schedules"] = [
            {"machine": i, "jobs": s,
             "processing": sum(inst.processing[j] for j in s),
             "switches": gpca_switches(s, inst), "completion": verified[i]}
            for i, s in enumerate(candidate.seqs)]
        wid = shared["best_by"]

    best = dict(best)
    best["format"] = "ipmtc-solution-v3-pool"
    best["workers"] = workers
    best["run_seed"] = run_seed
    best["winning_walker"] = wid
    best["walker_makespans"] = sorted(v for _, v, _ in collected)
    best["wall_seconds"] = time.time() - started
    return best


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command-line entry point for a single instance."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("instance")
    parser.add_argument("--budget", type=float, default=60.0)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=0)
    parser.add_argument("--output", default=None)
    args = parser.parse_args(argv)
    result = solve_pool(args.instance, budget=args.budget, run_seed=args.seed,
                        workers=args.workers or None)
    if args.output:
        Path(args.output).write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items()
                      if k != "machine_schedules"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
