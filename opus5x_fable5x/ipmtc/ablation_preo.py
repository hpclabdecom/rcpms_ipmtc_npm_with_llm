#!/usr/bin/env python3
"""Ablation of the periodic repartitioning of PR-EO v2 on 48 instances of the development sample (IPMTC-II), on the Xeon.

The first arm differs from the campaign solver in one mechanism; the second is the campaign solver itself:

  noresplit      the periodic exact repartitioning of the current permutation (ipmtc_preo2.exact_resplit, every
                 `resplit_period` = 6 kicks) is switched off; the constructions keep their dynamic program
  control        the campaign solver, unchanged, run again: the difference between two executions of the same
                 program with the same seeds, which bounds what the pairing can resolve (run last)

Protocol of the campaign: 44 walkers, the PT-matched group allowance, the campaign seeds of runs 1 to 3, every
schedule re-evaluated by the reference port. Each run is paired with the campaign run of the same instance and run
number (results/ipmtc/opus5/full_44w_xeon). The 48 instances are 16 per job count, taken at regular steps from the
development sample ordered by (tools, capacity, tool-change time, name): reference/ablation_sample_48.json.

    python ablation_preo.py --plan        # arms, runs on disk, pending runs, hours of allowance; writes nothing
    python ablation_preo.py --rehearsal   # checks, one 20-second run per arm into results/smoke, GO / NO-GO
    python ablation_preo.py               # the campaign; stop it and run it again at any time
    python ablation_preo.py --status      # progress
    python ablation_preo.py --report      # paired comparison with the campaign runs, CSVs

Output: results/ipmtc/opus5/ablation_44w_xeon/<arm>/<instance>_r<run>.json, ablation_preo_instances.csv and
ablation_preo_summary.csv. Every arm is compared with the campaign runs and, once the control exists, with the
control runs. A positive difference means that the arm without the mechanism is worse.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import platform
import random
import shutil
import statistics
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import ipmtc_final_campaign as CF
import ipmtc_pool
import ablation_preo_arms as ARMS_MODULE
from ipmtc_core import load_instance
from ipmtc_preo2 import DEFAULTS, get_kernel
from campaign_common import atomic_write_json, bind_protocol, load_valid_json, protocol_manifest

ROOT = CF.ROOT
OUT = ROOT / "results" / "ipmtc" / "opus5" / "ablation_44w_xeon"
SMOKE = ROOT / "results" / "smoke" / "ablation_preo"
CAMPAIGN = {50: ROOT / "results" / "ipmtc" / "opus5" / "full_44w_xeon" / "ipmtc_10runs",
            100: ROOT / "results" / "ipmtc" / "opus5" / "full_44w_xeon" / "ipmtc_10runs",
            200: ROOT / "results" / "ipmtc" / "opus5" / "full_44w_xeon" / "ipmtc_10runs_200jobs"}
MANIFEST = ROOT / "calibration_instances" / "ipmtc" / "manifest_ipmtc.csv"
SAMPLE = HERE / "reference" / "ablation_sample_48.json"
LOG = OUT / "ablation_preo_xeon.log"
LOCK = OUT / ".ablation_preo.lock"
PER_SIZE, RUNS, WORKERS, ATTEMPTS = 16, 3, 44, 3
BOOTSTRAP, BOOTSTRAP_SEED = 10000, 20261126
ARMS = {
    "noresplit": dict(walker=ARMS_MODULE.walker_noresplit, config=None,
                      label="without the periodic exact repartitioning"),
    "control": dict(walker=None, config=None, label="campaign solver, unchanged, run again"),
}
SOURCES = [HERE / f for f in ("ablation_preo.py", "ablation_preo_arms.py", "ipmtc_final_campaign.py",
                              "ipmtc_preo2.py", "ipmtc_pool.py", "ipmtc_fast.py", "ipmtc_kernel.c")]


# ---------------------------------------------------------------------------------------------------------- sample
def draw_sample() -> Dict[str, List[str]]:
    """Draw the 48 ablation instances, 16 per job count, at regular steps of the ordered development
    sample.
    """
    by_size: Dict[int, List[Tuple[int, int, int, str]]] = {}
    with MANIFEST.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            by_size.setdefault(int(row["n"]), []).append((int(row["l"]), int(row["C"]), int(row["delta"]), row["stem"]))
    out: Dict[str, List[str]] = {}
    for n in sorted(by_size):
        rows = sorted(by_size[n])
        out[str(n)] = [rows[int((i + 0.5) * len(rows) / PER_SIZE)][3] for i in range(PER_SIZE)]
    return out


def sample() -> Dict[str, List[str]]:
    """Read the frozen ablation sample."""
    return json.loads(SAMPLE.read_text(encoding="utf-8"))["instances"]


def stems() -> List[str]:
    """Return the instance stems of the ablation sample in job-count order."""
    s = sample()
    return [x for n in sorted(s, key=int) for x in s[n]]


# ----------------------------------------------------------------------------------------------------------- files
def arm_dir(arm: str, smoke: bool = False) -> Path:
    """Return the output folder of an arm."""
    return (SMOKE if smoke else OUT) / arm


def record(arm: str, stem: str, run: int, smoke: bool = False) -> Optional[dict]:
    """Return the valid record of an (arm, instance, run), or None."""
    path = arm_dir(arm, smoke) / f"{stem}_r{run}.json"
    data = load_valid_json(path) if path.exists() else None
    return data if data is not None and data.get("ablation_arm") == arm else None


def campaign_record(meta: dict, stem: str, run: int) -> Optional[dict]:
    """Return the campaign record of the same instance and run, or None."""
    path = CAMPAIGN[meta[stem][1]] / f"{stem}_r{run}.json"
    return load_valid_json(path) if path.exists() else None


def tasks() -> List[Tuple[str, int, str]]:
    """List all (arm, run, instance) tasks in run-major order."""
    names = stems()
    return [(arm, run, stem) for arm in ARMS for run in range(1, RUNS + 1) for stem in names]


def pending() -> List[Tuple[str, int, str]]:
    """List the tasks without a valid record."""
    return [t for t in tasks() if record(t[0], t[2], t[1]) is None]


# ------------------------------------------------------------------------------------------------------- execution
def run_one(arm: str, stem: str, run: int, meta: dict, budget: float, workers: int, smoke: bool = False) -> dict:
    """Run one arm on one instance and run with the campaign protocol and write its record."""
    spec = ARMS[arm]
    out_dir = arm_dir(arm, smoke)
    out_dir.mkdir(parents=True, exist_ok=True)
    ipmtc_pool._walker = spec["walker"] or ARMS_MODULE.CAMPAIGN_WALKER
    try:
        result = CF.execute(stem, meta[stem][0], budget, run, workers, out_dir, spec["config"])
    finally:
        ipmtc_pool._walker = ARMS_MODULE.CAMPAIGN_WALKER
    result = dict(result)
    result["ablation_arm"] = arm
    result["ablation_config"] = dict(DEFAULTS, **(spec["config"] or {}))
    result["budget_source"] = "PT-matched group budget" if not smoke else "rehearsal"
    if arm == "noresplit" and int(result["resplits"]) != 0:
        raise RuntimeError(f"{stem} run {run}: the noresplit arm reports {result['resplits']} repartitions; "
                           "the switch did not reach the walkers")
    atomic_write_json(out_dir / f"{stem}_r{run}.json", result)
    return result


def log(text: str) -> None:
    """Append a time-stamped line to the ablation log and print it."""
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {text}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def take_lock():
    """Take an exclusive lock so that only one copy of the ablation runs on a machine."""
    import errno
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    fh = open(LOCK, "a+")
    try:
        if fh.tell() == 0 and os.path.getsize(LOCK) == 0:
            fh.write("lock\n"); fh.flush()
        if os.name == "nt":
            import msvcrt
            fh.seek(0); msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as e:
        if e.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK, getattr(errno, "EDEADLOCK", errno.EDEADLK)):
            raise SystemExit(f"another copy of this campaign is running on this machine (lock {LOCK}); "
                             "use --status to follow it. If no other copy is running, start it with --no-lock.")
        print(f"  note: the lock file could not be locked ({e}); make sure no other copy of the campaign is running",
              flush=True)
    return fh


def machine() -> str:
    """Describe the machine (host, processor, threads, system, Python)."""
    return f"{platform.node()}, {platform.processor() or platform.machine()}, {os.cpu_count()} hardware threads, " \
           f"{platform.system()} {platform.release()}, Python {platform.python_version()}"


def check_inputs(meta: dict) -> List[str]:
    """Check that the sample, the campaign records and the budgets needed by the ablation are present.
    """
    bad = []
    if not SAMPLE.exists():
        return [f"{SAMPLE} is missing"]
    if sample() != draw_sample():
        bad.append(f"{SAMPLE.name} differs from the sample drawn from {MANIFEST}")
    names = stems()
    if len(names) != 3 * PER_SIZE or len(set(names)) != len(names):
        bad.append(f"{SAMPLE.name}: {len(set(names))} distinct instances, {3 * PER_SIZE} expected")
    missing = [s for s in names if s not in meta or not Path(meta[s][0]).exists()]
    if missing:
        bad.append(f"{len(missing)} instance files of the sample are missing under {CF.INSTANCE_ROOT}, e.g. {missing[0]}")
        return bad
    table = CF.budgets()
    no_budget = [s for s in names if meta[s][1:] not in table]
    if no_budget:
        bad.append(f"no PT-matched allowance for {len(no_budget)} instances, e.g. {no_budget[0]}")
    unpaired = [(s, r) for s in names for r in range(1, RUNS + 1) if campaign_record(meta, s, r) is None]
    if unpaired:
        bad.append(f"{len(unpaired)} campaign runs to pair with are missing under results/ipmtc/opus5/full_44w_xeon, "
                   f"e.g. {unpaired[0][0]} run {unpaired[0][1]}")
    if not get_kernel(load_instance(meta[names[0]][0])):
        import ipmtc_ckernel
        bad.append("the compiled kernel is not active (the campaign ran with it): " + ipmtc_ckernel.diagnose().strip()
                   + "  ->  pip install ziglang")
    return bad


def show_plan(meta: dict) -> float:
    """Print, per arm, the runs on disk, the pending runs and the hours of allowance."""
    table = CF.budgets()
    names = stems()
    total = 0.0
    print(f"{'arm':14s} {'runs':>9s} {'pending':>8s} {'allowance h':>12s}   mechanism changed")
    for arm, spec in ARMS.items():
        todo = [(run, s) for run in range(1, RUNS + 1) for s in names if record(arm, s, run) is None]
        hours = sum(table[meta[s][1:]] for _, s in todo) / 3600
        total += hours
        expected = RUNS * len(names)
        print(f"{arm:14s} {expected - len(todo):4d}/{expected:<4d} {len(todo):8d} {hours:12.1f}   {spec['label']}")
    print(f"{'pending':14s} {'':9s} {'':8s} {total:12.1f}   (allowances; process start and verification add a few "
          f"seconds per run)")
    return total


def campaign(workers: int, use_lock: bool = True) -> int:
    """Run all pending tasks."""
    meta = CF.inventory()
    problems = check_inputs(meta)
    if problems:
        for p in problems:
            print("  !! " + p)
        raise SystemExit("NO-GO: fix the points above")
    if (os.cpu_count() or 0) < workers:
        raise SystemExit(f"this machine has {os.cpu_count()} hardware threads; the protocol runs {workers} walkers. "
                         "Run the ablation on the Xeon of the IPMTC campaign.")
    lock = take_lock() if use_lock else open(os.devnull)
    table = CF.budgets()
    for arm, spec in ARMS.items():
        bind_protocol(arm_dir(arm), protocol_manifest(
            ROOT, "preo2-ablation", SOURCES, arm=arm, config=json.dumps(spec["config"] or {}, sort_keys=True),
            runs=RUNS, workers=workers, seed=CF.SEED, sample=SAMPLE.name, budgets="PT-matched group budgets"))
    todo = pending()
    hours = sum(table[meta[s][1:]] for _, _, s in todo) / 3600
    log(f"ablation start on {machine()}: {len(todo)} runs pending, {hours:.1f} h of allowance")
    done = 0
    for arm, run, stem in todo:
        budget = table[meta[stem][1:]]
        for attempt in range(1, ATTEMPTS + 1):
            try:
                result = run_one(arm, stem, run, meta, budget, workers)
                break
            except Exception as exc:  # a failed run is retried; the campaign resumes from disk in any case
                log(f"{arm} {stem} r{run}: attempt {attempt}/{ATTEMPTS} failed: {str(exc).splitlines()[0]}")
                time.sleep(20)
        else:
            log(f"{arm} {stem} r{run}: {ATTEMPTS} attempts failed; campaign stopped. Run the command again to resume.")
            lock.close()
            return 1
        done += 1
        ref = campaign_record(meta, stem, run)
        diff = 100.0 * (int(result["makespan"]) - int(ref["makespan"])) / int(ref["makespan"])
        print(f"[{done:4d}/{len(todo):4d}] {arm:13s} r{run} n={meta[stem][1]:3d} {stem[:42]:42s} "
              f"campaign {int(ref['makespan']):6d}  arm {int(result['makespan']):6d}  {diff:+7.3f} %  "
              f"({result['wall_seconds']:.0f} s)", flush=True)
        if done % 48 == 0:
            log(f"{done} of {len(todo)} runs done")
    log("ablation complete on this machine; next: python ablation_preo.py --report")
    lock.close()
    return 0


# ---------------------------------------------------------------------------------------------------------- report
def sign_test(pos: int, neg: int) -> float:
    """Exact two-sided sign test p-value."""
    n = pos + neg
    if n == 0:
        return 1.0
    k = min(pos, neg)
    return min(1.0, 2 * sum(math.comb(n, j) for j in range(k + 1)) / (1 << n))


def interval(values: List[float]) -> Tuple[float, float]:
    """Percentile bootstrap 95% interval of a mean."""
    if len(values) < 2:
        return float("nan"), float("nan")
    rng, n = random.Random(BOOTSTRAP_SEED), len(values)
    means = sorted(sum(rng.choice(values) for _ in range(n)) / n for _ in range(BOOTSTRAP))
    return means[int(0.025 * BOOTSTRAP)], means[int(0.975 * BOOTSTRAP) - 1]


def report(smoke: bool = False) -> int:
    """Pair every arm with the campaign runs and with the control runs and write the per-instance and
    summary CSVs.
    """
    meta = CF.inventory()
    names = stems()
    rows, summary = [], []
    for reference in ("campaign", "control"):
        for arm in ARMS:
            if arm == reference:
                continue
            for stem in names:
                pairs = []
                for run in range(1, RUNS + 1):
                    mine = record(arm, stem, run, smoke)
                    ref = campaign_record(meta, stem, run) if reference == "campaign" else record("control", stem, run, smoke)
                    if mine is not None and ref is not None:
                        pairs.append((ref, mine))
                if not pairs:
                    continue
                diffs = [100.0 * (int(b["makespan"]) - int(a["makespan"])) / int(a["makespan"]) for a, b in pairs]
                _, n, m, l, C = meta[stem]
                rows.append(dict(
                    reference=reference, arm=arm, instance=stem, n=n, m=m, l=l, C=C, runs=len(pairs),
                    reference_best=min(int(a["makespan"]) for a, _ in pairs),
                    arm_best=min(int(b["makespan"]) for _, b in pairs),
                    reference_mean=round(statistics.mean(int(a["makespan"]) for a, _ in pairs), 3),
                    arm_mean=round(statistics.mean(int(b["makespan"]) for _, b in pairs), 3),
                    paired_diff_pct=round(statistics.mean(diffs), 5),
                    runs_worse=sum(d > 0 for d in diffs), runs_equal=sum(d == 0 for d in diffs),
                    runs_better=sum(d < 0 for d in diffs),
                    reference_kicks=round(statistics.mean(int(a["kicks"]) for a, _ in pairs), 1),
                    arm_kicks=round(statistics.mean(int(b["kicks"]) for _, b in pairs), 1),
                    reference_resplits=round(statistics.mean(int(a["resplits"]) for a, _ in pairs), 1),
                    arm_resplits=round(statistics.mean(int(b["resplits"]) for _, b in pairs), 1),
                    arm_overrun_pct_max=round(max(float(b["overrun_pct"]) for _, b in pairs), 2)))
    if not rows:
        print(f"no ablation runs under {SMOKE if smoke else OUT} yet")
        return 0
    for reference in ("campaign", "control"):
        for arm in ARMS:
            mine = [r for r in rows if r["arm"] == arm and r["reference"] == reference]
            if not mine:
                continue
            against = "the campaign runs" if reference == "campaign" else "the control runs of this experiment"
            print(f"\n=== PR-EO v2, arm '{arm}' ({ARMS[arm]['label']}) against {against}, paired by instance and seed")
            print(f"  {'jobs':>5s} {'inst':>5s} {'runs':>5s} {'mean diff %':>12s} {'95% interval':>20s} "
                  f"{'runs +/=/-':>12s} {'inst +/=/-':>12s} {'p (inst)':>9s} {'kicks arm/ref':>14s}")
            for label, block in [(str(n), [r for r in mine if r["n"] == n]) for n in (50, 100, 200)] + [("all", mine)]:
                if not block:
                    continue
                diffs = [float(r["paired_diff_pct"]) for r in block]
                low, high = interval(diffs)
                worse, equal, better = (sum(int(r[k]) for r in block) for k in ("runs_worse", "runs_equal", "runs_better"))
                iw, ib = sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)
                kicks = statistics.mean(r["arm_kicks"] for r in block) / max(1e-9, statistics.mean(r["reference_kicks"] for r in block))
                summary.append(dict(reference=reference, arm=arm, jobs=label, instances=len(block),
                                    runs=worse + equal + better, mean_diff_pct=round(statistics.mean(diffs), 4),
                                    ci95_low=round(low, 4), ci95_high=round(high, 4), runs_worse=worse,
                                    runs_equal=equal, runs_better=better, inst_worse=iw,
                                    inst_equal=len(diffs) - iw - ib, inst_better=ib,
                                    p_sign_inst=round(sign_test(iw, ib), 5), kicks_ratio=round(kicks, 3)))
                print(f"  {label:>5s} {len(block):5d} {worse + equal + better:5d} {statistics.mean(diffs):+12.3f} "
                      f"{'[%+.3f, %+.3f]' % (low, high):>20s} {'%d/%d/%d' % (worse, equal, better):>12s} "
                      f"{'%d/%d/%d' % (iw, len(diffs) - iw - ib, ib):>12s} {sign_test(iw, ib):9.4f} {kicks:14.3f}")
    print("\n  diff: mean over instances of the paired percentage difference of the arm from the reference run of the same")
    print("  instance and seed (positive = the arm is worse); +/=/-: worse / equal / better; interval: percentile")
    print(f"  bootstrap over instances, {BOOTSTRAP} resamples; p: exact two-sided sign test over instances; kicks: mean")
    print("  number of perturbations of the returned walker, arm over reference. The control arm against the campaign")
    print("  runs is the difference between two executions of the same program with the same seeds.")
    target = SMOKE if smoke else OUT
    for name, table in (("ablation_preo_instances.csv", rows), ("ablation_preo_summary.csv", summary)):
        with (target / name).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(table[0]), lineterminator="\n")
            writer.writeheader(); writer.writerows(table)
        print(f"  written: {target / name}")
    return 0


# ------------------------------------------------------------------------------------------------------- rehearsal
def rehearsal(workers: int) -> int:
    """Run one short run per arm into results/smoke and check the arms behave as intended."""
    print(f"machine: {machine()}")
    meta = CF.inventory()
    problems = check_inputs(meta)
    cores = os.cpu_count() or 1
    if cores < workers:
        print(f"  note: {cores} hardware threads here; the campaign itself needs {workers}")
    w = min(workers, max(2, cores))
    if not problems:
        if SMOKE.exists():
            shutil.rmtree(SMOKE)
        stem = stems()[0]
        seen = {}
        for arm in ("control", "noresplit"):
            print(f"\n--- rehearsal run, 20 s, {w} walkers: {arm} on {stem}", flush=True)
            try:
                result = run_one(arm, stem, 1, meta, 20.0, w, smoke=True)
            except Exception as exc:
                problems.append(f"rehearsal run of '{arm}' failed: {str(exc).splitlines()[0]}")
                continue
            seen[arm] = result
            print(f"    makespan {result['makespan']}, verified {result['verified_makespan']}, kicks {result['kicks']}, "
                  f"repartitions {result['resplits']}, {result['wall_seconds']:.1f} s")
            if record(arm, stem, 1, smoke=True) is None:
                problems.append(f"rehearsal run of '{arm}' left no valid record")
        if "control" in seen and int(seen["control"]["resplits"]) == 0:
            problems.append("the unmodified solver reports no repartition in the rehearsal: the noresplit arm cannot be checked")
        if "noresplit" in seen and int(seen["noresplit"]["resplits"]) != 0:
            problems.append("the noresplit arm still repartitions")
    print("\nplan of the ablation:")
    if SAMPLE.exists():
        show_plan(meta)
    for p in problems:
        print("  !! " + p)
    print("\nNO-GO" if problems else "\nGO: python ablation_preo.py")
    return 1 if problems else 0


def status() -> None:
    """Print the plan and the last lines of the log."""
    show_plan(CF.inventory())
    if LOG.exists():
        print(f"\nlast lines of {LOG}:")
        for line in LOG.read_text(encoding="utf-8").splitlines()[-8:]:
            print("  " + line)


def main(argv=None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workers", type=int, default=WORKERS, help=f"walkers per run (protocol: {WORKERS})")
    ap.add_argument("--no-lock", action="store_true",
                    help="start the campaign without the lock that refuses a second copy on the same machine")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--plan", action="store_true"); g.add_argument("--status", action="store_true")
    g.add_argument("--rehearsal", action="store_true"); g.add_argument("--report", action="store_true")
    g.add_argument("--write-sample", action="store_true", help="draw the 48 instances and write reference/ablation_sample_48.json")
    a = ap.parse_args(argv)
    if a.write_sample:
        SAMPLE.write_text(json.dumps(dict(
            rule=f"{PER_SIZE} instances per job count, at regular steps of the development sample "
                 "(calibration_instances/ipmtc/manifest_ipmtc.csv) ordered by (l, C, delta, stem)",
            instances=draw_sample()), indent=1) + "\n", encoding="utf-8", newline="\n")
        print(f"written {SAMPLE}")
        return 0
    if a.plan:
        meta = CF.inventory()
        for p in check_inputs(meta):
            print("  !! " + p)
        show_plan(meta)
        return 0
    if a.status:
        status(); return 0
    if a.report:
        return report()
    if a.rehearsal:
        return rehearsal(a.workers)
    return campaign(a.workers, use_lock=not a.no_lock)


if __name__ == "__main__":
    raise SystemExit(main())
