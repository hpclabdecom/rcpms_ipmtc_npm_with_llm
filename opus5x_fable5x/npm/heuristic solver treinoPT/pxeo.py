"""PX-EO, layer 1: direct sequence search for SSP-NPM (the procedure called 'classic').

Cooperative extremal optimization over explicit machine sequences evaluated by the
compiled KTNS kernel: relocations and swaps between machines with best-insertion
sequencing, descent on the decreasing vector of machine costs (makespan) or on their
sum (TFT, TS), rank-based perturbations (exponent TAU), moves of clusters of
similar jobs, and bounded exact machine subproblems. The later layers (pxeo2 to
pxeo6) reuse this state and walker.
"""
from __future__ import annotations
import argparse, glob, json, math, os, random, sys, time
from typing import Dict, FrozenSet, List, Optional, Tuple
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fable_eval import parse, evaluate
from npmx import Kernel

from paths import INST_I as I1, INST_II as I2, NPM_DIR

TAU = 1.4
STALL = 40
NODE_CAP = 60000


class Estado:
    """Search state: machine sequences, their evaluated costs and the job assignment."""
    def __init__(self, inst, K: Kernel, obj: str):
        """Bind the instance, kernel and objective and prepare eligibility and memo tables."""
        self.inst, self.K, self.obj = inst, K, obj
        self.m, self.n = inst["m"], inst["j"]
        self.cap, self.sw, self.proc, self.tools = inst["cap"], inst["sw"], inst["proc"], inst["tools"]
        self.elig = [[k for k in range(self.m) if len(self.tools[j]) <= self.cap[k]] for j in range(self.n)]
        self.seqs: List[List[int]] = [[] for _ in range(self.m)]
        self.cost: List[int] = [0] * self.m
        self.assign: List[int] = [-1] * self.n
        self.memo: Dict[Tuple[int, FrozenSet[int]], Tuple[int, List[int], bool]] = {}

    def total(self) -> int:
        """Objective value: largest machine cost (makespan) or sum of machine costs (TFT, TS)."""
        return max(self.cost) if self.obj == "fmax" else sum(self.cost)

    def vetor(self) -> Tuple:
        """Comparison key: decreasing cost vector for makespan, the sum otherwise."""
        if self.obj == "fmax":
            return tuple(sorted(self.cost, reverse=True))
        return (sum(self.cost),)

    def cota_uniao(self, k: int, S) -> int:
        """Union lower bound of a job set on machine k under the current objective."""
        U = set().union(*(self.tools[j] for j in S)) if S else set()
        z = max(0, len(U) - self.cap[k])
        if self.obj == "ts": return z
        if self.obj == "fmax": return sum(self.proc[k][j] for j in S) + self.sw[k] * z
        ps = sorted(self.proc[k][j] for j in S); n = len(ps)
        return sum((n - i) * ps[i] for i in range(n)) + self.sw[k] * z

    def set_seq(self, k: int, seq: List[int]):
        """Set the sequence of machine k and update its cost and the assignment."""
        self.seqs[k] = list(seq)
        self.cost[k] = self.K.seq_cost(seq, k, self.obj) if seq else 0
        for j in seq: self.assign[j] = k

    def marginal(self, k: int, j: int) -> int:
        """Cost reduction of machine k when job j is removed."""
        seq = [x for x in self.seqs[k] if x != j]
        return self.cost[k] - (self.K.seq_cost(seq, k, self.obj) if seq else 0)

    def exato_maquina(self, k: int, time_limit: float = 0.5, node_cap: int = NODE_CAP) -> bool:
        """Re-sequence machine k exactly (bounded nodes and time, memoized by job set) and keep the
        result if it improves.
        """
        S = self.seqs[k]
        if len(S) < 3: return False
        key = (k, frozenset(S)); r = self.memo.get(key)
        if r is None:
            seq0, c0 = self.K.local_search(S, k, self.obj)
            if self.obj == "tft":
                c, sq, proven, _ = self.K.tft_exact(S, k, time_limit=time_limit, seq0=seq0, node_limit=node_cap)
            else:
                z, sq, proven, _ = self.K.ssp_exact(S, k, time_limit=time_limit, seq0=seq0, node_limit=node_cap)
                c = self.K.seq_cost(sq, k, self.obj)
            r = (c, sq, proven); self.memo[key] = r
        c, sq, _ = r
        if c < self.cost[k]:
            self.set_seq(k, sq); return True
        return False

    def copy(self) -> "Estado":
        """Return an independent copy of the state."""
        e = Estado.__new__(Estado)
        e.__dict__.update(self.__dict__)
        e.seqs = [list(s) for s in self.seqs]; e.cost = list(self.cost); e.assign = list(self.assign)
        return e

    def check(self):
        """Assert that every job is assigned once to a machine whose magazine can hold its tools."""
        seen = sorted(j for s in self.seqs for j in s)
        assert seen == list(range(self.n)), "cobertura"
        for k, s in enumerate(self.seqs):
            for j in s: assert len(self.tools[j]) <= self.cap[k], "elegibilidade"
            assert self.cost[k] == (self.K.seq_cost(s, k, self.obj) if s else 0), "custo"


def construir_afinidade(E: Estado, rng: random.Random, ruido: float = 0.0) -> Estado:
    """Construction by tool affinity: assign jobs in decreasing tool count to the machine with the
    smallest union growth.
    """
    E = E.copy(); parts = [[] for _ in range(E.m)]
    U = [set() for _ in range(E.m)]; P = [0] * E.m
    order = sorted(range(E.n), key=lambda j: (-len(E.tools[j]), rng.random()))
    for j in order:
        best = None
        for k in E.elig[j]:
            newU = len(U[k] | E.tools[j]); z = max(0, newU - E.cap[k])
            if E.obj == "ts": c = z
            elif E.obj == "fmax": c = P[k] + E.proc[k][j] + E.sw[k] * z
            else: c = (P[k] + E.proc[k][j]) * (len(parts[k]) + 1) + E.sw[k] * z
            if E.obj == "fmax": key = c
            else: key = c - (E.cota_uniao(k, parts[k]) if E.obj == "ts" else 0)
            key *= 1 + ruido * rng.random()
            if best is None or key < best[0]: best = (key, k)
        k = best[1]; parts[k].append(j); U[k] |= E.tools[j]; P[k] += E.proc[k][j]
    for k in range(E.m):
        seq = seq_afinidade(E, k, parts[k]); seq, _ = E.K.local_search(seq, k, E.obj) if seq else (seq, 0)
        E.set_seq(k, seq)
    return E


def seq_afinidade(E: Estado, k: int, S: List[int]) -> List[int]:
    """Order a job set: shortest processing time for TFT, greedy tool overlap otherwise."""
    if not S: return []
    if E.obj == "tft":
        return sorted(S, key=lambda j: E.proc[k][j])
    rem = set(S); cur = max(rem, key=lambda j: len(E.tools[j])); seq = [cur]; rem.remove(cur)
    while rem:
        nxt = max(rem, key=lambda j: (len(E.tools[j] & E.tools[cur]), -len(E.tools[j])))
        seq.append(nxt); rem.remove(nxt); cur = nxt
    return seq


def construir_lpt(E: Estado, rng: random.Random) -> Estado:
    """Construction by longest processing time with best insertion."""
    E = E.copy()
    for k in range(E.m): E.set_seq(k, [])
    order = sorted(range(E.n), key=lambda j: (-min(E.proc[k][j] for k in E.elig[j]), rng.random()))
    for j in order:
        best = None
        for k in E.elig[j]:
            c, pos = E.K.best_insertion(E.seqs[k], k, E.obj, j)
            key = c if E.obj == "fmax" else c - E.cost[k]
            if best is None or key < best[0]: best = (key, k, pos)
        _, k, pos = best
        s = E.seqs[k]; s.insert(pos, j); E.set_seq(k, s)
    return E


def construir_concentrada(E: Estado, rng: random.Random) -> Estado:
    """Construction that concentrates jobs on the larger machines first."""
    E = E.copy()
    for k in range(E.m): E.set_seq(k, [])
    order = sorted(range(E.n), key=lambda j: rng.random())
    big = E.m - 1
    for j in order:
        k = big if big in E.elig[j] else max(E.elig[j])
        E.seqs[k].append(j)
    for k in range(E.m):
        E.set_seq(k, seq_afinidade(E, k, E.seqs[k]))
    return E


class Walker:
    """One cooperative worker of the direct sequence search."""
    def __init__(self, inst, obj: str, seed: int, K: Optional[Kernel] = None, log=None):
        """Create the worker with its random stream, kernel and base state."""
        self.inst, self.obj = inst, obj
        self.rng = random.Random(seed)
        self.K = K or Kernel(inst)
        self.log = log
        self.base = Estado(inst, self.K, obj)
        self.best: Optional[Estado] = None
        self.evals = 0

    def realoca(self, E: Estado, j: int, k2: int) -> Optional[Tuple[Tuple, int, List[int], int, List[int]]]:
        """Evaluate the relocation of job j to machine k2 with best insertion; return the move or None.
        """
        k1 = E.assign[j]
        if k2 == k1 or k2 not in E.elig[j]: return None
        seq1 = [x for x in E.seqs[k1] if x != j]
        c1 = self.K.seq_cost(seq1, k1, self.obj) if seq1 else 0
        c2, pos = self.K.best_insertion(E.seqs[k2], k2, self.obj, j)
        self.evals += 1
        seq2 = list(E.seqs[k2]); seq2.insert(pos, j)
        cost = list(E.cost); cost[k1] = c1; cost[k2] = c2
        vec = tuple(sorted(cost, reverse=True)) if self.obj == "fmax" else (sum(cost),)
        return vec, k1, seq1, k2, seq2

    def aplica(self, E: Estado, mv):
        """Apply a relocation or swap move."""
        _, k1, seq1, k2, seq2 = mv
        E.set_seq(k1, seq1); E.set_seq(k2, seq2)

    def troca(self, E: Estado, j: int, j2: int):
        """Evaluate the swap of jobs j and j2 between their machines with best insertion; return the
        move or None.
        """
        k1, k2 = E.assign[j], E.assign[j2]
        if k1 == k2 or k2 not in E.elig[j] or k1 not in E.elig[j2]: return None
        s1 = [x for x in E.seqs[k1] if x != j]; s2 = [x for x in E.seqs[k2] if x != j2]
        c2, p2 = self.K.best_insertion(s2, k2, self.obj, j); s2.insert(p2, j)
        c1, p1 = self.K.best_insertion(s1, k1, self.obj, j2); s1.insert(p1, j2)
        self.evals += 2
        cost = list(E.cost); cost[k1] = c1; cost[k2] = c2
        vec = tuple(sorted(cost, reverse=True)) if self.obj == "fmax" else (sum(cost),)
        return vec, k1, s1, k2, s2

    def polish(self, E: Estado, deadline: float, max_rounds: int = 200) -> Estado:
        """Descent over relocations and swaps until no move improves the comparison key or the deadline
        passes.
        """
        rounds = 0
        while rounds < max_rounds and time.time() < deadline:
            rounds += 1; cur = E.vetor(); improved = False
            if self.obj == "fmax":
                order_m = sorted(range(E.m), key=lambda k: -E.cost[k])[:max(1, E.m // 2)]
            else:
                order_m = sorted(range(E.m), key=lambda k: -E.cost[k])
            for k in order_m:
                if improved: break
                jobs = sorted(E.seqs[k], key=lambda j: -E.marginal(k, j))
                for j in jobs:
                    targets = sorted((k2 for k2 in E.elig[j] if k2 != k), key=lambda k2: E.cost[k2])
                    for k2 in targets:
                        mv = self.realoca(E, j, k2)
                        if mv and mv[0] < cur:
                            self.aplica(E, mv); improved = True; break
                    if improved: break
                    for k2 in targets[:2]:
                        for j2 in E.seqs[k2][:8]:
                            mv = self.troca(E, j, j2)
                            if mv and mv[0] < cur:
                                self.aplica(E, mv); improved = True; break
                        if improved: break
                    if improved: break
            if not improved:
                k = max(range(E.m), key=lambda k: E.cost[k])
                if E.exato_maquina(k, time_limit=0.3): continue
                break
        return E

    def rank_pick(self, n: int) -> int:
        """Draw a rank in [0, n) biased towards the top by the exponent TAU."""
        return min(n - 1, int(n * (self.rng.random() ** TAU)))

    def kick(self, E: Estado):
        """Extremal-optimization perturbation: choose a machine by cost rank and move part of its jobs
        to other machines.
        """
        ms = sorted(range(E.m), key=lambda k: -E.cost[k])
        k = ms[self.rank_pick(E.m)]
        if len(E.seqs[k]) <= 1: k = ms[0]
        if len(E.seqs[k]) <= 1: return
        q = self.rng.randint(1, min(3, len(E.seqs[k]) - 1))
        jobs = sorted(E.seqs[k], key=lambda j: -E.marginal(k, j))
        chosen = []
        for _ in range(q):
            cand = [j for j in jobs if j not in chosen]
            if not cand: break
            chosen.append(cand[self.rank_pick(len(cand))])
        seq = [x for x in E.seqs[k] if x not in chosen]; E.set_seq(k, seq)
        for j in chosen:
            opts = []
            for k2 in E.elig[j]:
                c, pos = self.K.best_insertion(E.seqs[k2], k2, self.obj, j); self.evals += 1
                key = c if self.obj == "fmax" else c - E.cost[k2]
                opts.append((key, k2, pos))
            opts.sort()
            pick = opts[0] if self.rng.random() < 0.7 else opts[self.rng.randrange(min(3, len(opts)))]
            _, k2, pos = pick
            s = E.seqs[k2]; s.insert(pos, j); E.set_seq(k2, s)

    def move_cacho(self, E: Estado):
        """Move a cluster of two or three jobs that share tools from the critical machine."""
        k = max(range(E.m), key=lambda k: E.cost[k])
        if len(E.seqs[k]) < 4: return
        j0 = self.rng.choice(E.seqs[k])
        cacho = sorted(E.seqs[k], key=lambda j: -len(E.tools[j] & E.tools[j0]))[:self.rng.randint(2, 3)]
        targets = [k2 for k2 in range(E.m) if k2 != k and all(k2 in E.elig[j] for j in cacho)]
        if not targets: return
        k2 = min(targets, key=lambda t: E.cost[t])
        rest = [x for x in E.seqs[k] if x not in cacho]; E.set_seq(k, rest)
        s = list(E.seqs[k2])
        for j in cacho:
            c, pos = self.K.best_insertion(s, k2, self.obj, j); s.insert(pos, j)
        E.set_seq(k2, s)

    def intensifica(self, E: Estado, deadline: float):
        """Run the kernel local search on every machine, most loaded first."""
        for k in sorted(range(E.m), key=lambda k: -E.cost[k]):
            if time.time() > deadline: break
            seq, c = self.K.local_search(E.seqs[k], k, self.obj)
            if c < E.cost[k]: E.set_seq(k, seq)
            E.exato_maquina(k, time_limit=0.5)

    def run(self, time_limit: float = 60.0, iters: Optional[int] = None, shared=None, wid: int = 0) -> Estado:
        """Search loop from several constructions with polish, kicks, intensification and restarts;
        shares incumbents when cooperative.
        """
        t0 = time.time(); deadline = t0 + time_limit
        seeds = [construir_afinidade(self.base, self.rng), construir_lpt(self.base, self.rng),
                 construir_afinidade(self.base, self.rng, ruido=0.3), construir_concentrada(self.base, self.rng)]
        for s in seeds: s.memo = self.base.memo
        seeds = [self.polish(s, deadline) for s in seeds]
        b = min(seeds, key=lambda s: s.vetor()); self.best = b.copy()
        if self.log: self.log(f"[w{wid}] sementes {[s.total() for s in seeds]} -> {b.total()}")
        h = 0; it = 0; last_share = time.time()
        while time.time() < deadline and (iters is None or it < iters):
            it += 1
            s = b.copy()
            if it % 7 == 0: self.move_cacho(s)
            else: self.kick(s)
            s = self.polish(s, deadline)
            if s.vetor() < b.vetor():
                b = s; h = 0
                if b.vetor() < self.best.vetor():
                    self.best = b.copy()
                    if self.log: self.log(f"[w{wid}] {time.time()-t0:7.1f}s it {it} melhor {self.best.total()}")
            else:
                h += 1
            if h in (10, 25):
                self.intensifica(b, deadline)
                if b.vetor() < self.best.vetor(): self.best = b.copy()
            if h >= STALL:
                src = self.rng.random()
                if shared is not None and src < 0.4 and shared.get("best") is not None and shared["best"][0] <= self.best.total():
                    b = self.from_shared(shared["best"])
                elif src < 0.7:
                    b = self.polish(construir_afinidade(self.base, self.rng, ruido=0.5), deadline)
                else:
                    b = self.best.copy()
                    for _ in range(4): self.kick(b)
                    b = self.polish(b, deadline)
                h = 0
            if shared is not None and time.time() - last_share > 1.0:
                last_share = time.time()
                cur = shared.get("best")
                if cur is None or self.best.total() < cur[0]:
                    shared["best"] = (self.best.total(), [list(x) for x in self.best.seqs])
                elif cur[0] < b.total() and self.rng.random() < 0.3:
                    b = self.from_shared(cur)
        self.best.check()
        return self.best

    def from_shared(self, rec) -> Estado:
        """Rebuild a state from a shared incumbent record."""
        E = self.base.copy()
        for k, s in enumerate(rec[1]): E.set_seq(k, s)
        return E


def _worker(args):
    """Process entry point of one walker."""
    path, obj, seed, time_limit, iters, wid, shared = args
    inst = parse(path)
    w = Walker(inst, obj, seed, log=(lambda s: print(s, flush=True)) if wid == 0 else None)
    b = w.run(time_limit, iters, shared, wid)
    return b.total(), [list(x) for x in b.seqs], w.evals


def run_parallel(path: str, obj: str, time_limit: float, workers: int, seed: int = 0, iters=None):
    """Run cooperative walkers on one instance and return the best result."""
    import multiprocessing as mp
    import npmx; npmx.build()
    if workers <= 1:
        return _worker((path, obj, seed, time_limit, iters, 0, None))
    with mp.Manager() as man:
        shared = man.dict()
        with mp.Pool(workers) as pool:
            res = pool.map(_worker, [(path, obj, seed * 10000 + w, time_limit, iters, w, shared) for w in range(workers)])
    best = min(res, key=lambda r: r[0])
    return best[0], best[1], sum(r[2] for r in res)


def main(argv=None):
    """Command-line entry point for a single instance."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--set", default="II"); ap.add_argument("--name", required=True)
    ap.add_argument("--obj", default="fmax"); ap.add_argument("--time", type=float, default=60.0)
    ap.add_argument("--iters", type=int, default=None); ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--seed", type=int, default=0); ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    path = f"{I1 if a.set == 'I' else I2}/{a.name}"
    t0 = time.time()
    val, seqs, evals = run_parallel(path, a.obj, a.time, a.workers, a.seed, a.iters)
    inst = parse(path); ev = evaluate(inst, seqs)
    assert ev[a.obj] == val, ("re-avaliacao independente divergiu", ev, val)
    rec = dict(instance=a.name, objective=a.obj, value=val, all=ev, sequence=seqs, seconds=round(time.time() - t0, 1),
               workers=a.workers, seed=a.seed, evals=evals, algo="px-eo/1")
    print("\n== melhor", a.obj, "=", val, " (ts,fmax,tft) =", (ev["ts"], ev["fmax"], ev["tft"]), f"em {rec['seconds']} s, {evals} avaliacoes")
    for k, s in enumerate(seqs): print(f"   maquina {k} (C={inst['cap'][k]}, sw={inst['sw'][k]}): {s}")
    if a.out:
        with open(a.out, "a") as fh: fh.write(json.dumps(rec) + "\n")


if __name__ == "__main__":
    main()
