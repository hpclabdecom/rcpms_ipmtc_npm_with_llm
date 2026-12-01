#!/usr/bin/env python3
"""Out-of-sample test of the size guard of the PX-EO procedure selector, TFT, SSP-NPM-II.

For TFT, the selector (pxeo4.decide_mode, used by pxeo6) sends instances with n*l < JT_MIN to
direct search and decides the others by the construction ratio (prefix-guided search when the
ratio is at most SPARSE_MAX_RATIO). Two arms are compared:

* A: the campaign selector, JT_MIN = 6000;
* B: the selector without the size guard, JT_MIN = 0, same SPARSE_MAX_RATIO = 1.80.

Sample: the 24 instances with n*l < 6000 of the evaluation sample of SSP-NPM-II
(evaluation_instances/npm/ssp-npm-set-ii), which is disjoint from the development sample on which
the thresholds were set; 12 sparse and 12 dense. Protocol of the campaign: 16 cooperative workers,
the TFT group allowance, seeds of runs 1..3 (60911, 60912, 60913), paired by instance and seed.
The engine is called without a forced mode, so the selector runs inside pxeo6.run_parallel and its
time counts in the budget. Each run is re-evaluated; the record keeps the mode chosen, the TFT and
the elapsed time. Runs alternate the arm order between runs to spread any drift of the machine.

Output: results/npm/ssp-npm-set-ii/ablation_size_guard/{A_jtmin6000,B_jtmin0}/px-eo6_<stem>_r<u>.json,
and from --report: ablation_size_guard_runs.csv (one line per instance and seed) and
ablation_size_guard_summary.csv (all 24 instances, instances whose mode changed, the others).

    python ablation_size_guard.py --preflight
    python ablation_size_guard.py --run          # resumable; one run at a time, 16 workers
    python ablation_size_guard.py --report
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SAMPLE = ROOT / "evaluation_instances" / "npm" / "ssp-npm-set-ii"
OUT = ROOT / "results" / "npm" / "ssp-npm-set-ii" / "ablation_size_guard"
CAMPAIGN = ROOT / "results" / "npm" / "ssp-npm-set-ii" / "full_16w_minipc" / "tft"
ARMS = {"A_jtmin6000": 6000, "B_jtmin0": 0}
MASTER = 20260910
OBJ = "tft"
SIZE_LIMIT = 6000

CHILD = r'''
import json, os, sys, time
tree, path, seed, tl, workers, jt_min, out = sys.argv[1:8]
seed, tl, workers, jt_min = int(seed), float(tl), int(workers), int(jt_min)
sys.path.insert(0, tree)
import pxeo4, pxeo6
from fable_eval import parse, evaluate
if os.path.realpath(os.path.dirname(pxeo6.__file__)) != os.path.realpath(tree):
    raise SystemExit("wrong solver tree: %s" % pxeo6.__file__)
pxeo4.JT_MIN = jt_min
t0 = time.perf_counter()
val, seqs, evals = pxeo6.run_parallel(path, "tft", tl, workers, seed=seed, verbose=False)
wall = time.perf_counter() - t0
mode = pxeo6.decide_mode(path, "tft")
ev = evaluate(parse(path), seqs)
if ev["tft"] != val:
    raise SystemExit("re-evaluation differs: evaluate=%s solver=%s" % (ev, val))
rec = dict(conjunto="II", instance=os.path.basename(path), objective="tft", value=int(val), all=ev,
           sequence=seqs, requested_budget=tl, wall_seconds=round(wall, 2), workers=workers, seed=seed,
           master_seed=__MASTER__, walker_seed_rule="10^4*r+w", evals=evals, mode=mode, jt_min=jt_min,
           sparse_max_ratio=pxeo4.SPARSE_MAX_RATIO, selector_in_budget=True, motor="pxeo6",
           module=os.path.realpath(pxeo6.__file__), finished_at=time.strftime("%Y-%m-%d %H:%M:%S"))
tmp = out + ".tmp"
open(tmp, "w", encoding="utf-8").write(json.dumps(rec, indent=1))
os.replace(tmp, out)
print("RESULT %s %s %s" % (val, round(wall, 1), mode), flush=True)
'''.replace("__MASTER__", str(MASTER))


def _helpers():
    """Import the campaign budget and seed rules."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import campanha_final as CF
    from campanha_setII import semente_run
    return CF, semente_run


def sample():
    """Return the instance files of the evaluation sample with n*l below the size limit, by number."""
    out = []
    for p in SAMPLE.glob("ins*.csv"):
        m = re.match(r"ins(\d+)_m=(\d+)_j=(\d+)_t=(\d+)_", p.name)
        if int(m.group(3)) * int(m.group(4)) < SIZE_LIMIT:
            out.append((int(m.group(1)), p))
    return [p for _, p in sorted(out)]


def density(name: str) -> str:
    """Return 'sparse' or 'dense' from the instance name."""
    return "sparse" if "_dens=s_" in name else "dense"


def record_path(arm: str, name: str, u: int, out: Path) -> Path:
    """Return the record file of an (arm, instance, run)."""
    return out / arm / f"px-eo6_{name[:-4]}_r{u}.json"


def tasks(runs: int, insts):
    """List (run, instance, arm) in run-major order, alternating the arm order from one run to the next."""
    order = list(ARMS)
    return [(u, p, arm) for u in range(1, runs + 1) for p in insts
            for arm in (order if u % 2 else order[::-1])]


def _selection(insts):
    """Return the mode the selector chooses in each arm, per instance."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    import pxeo4
    import pxeo6
    saved = pxeo4.JT_MIN
    out = {}
    for p in insts:
        modes = {}
        for arm, jt in ARMS.items():
            pxeo4.JT_MIN = jt
            modes[arm] = pxeo6.decide_mode(str(p), OBJ)
        out[p.name] = modes
    pxeo4.JT_MIN = saved
    return out


def preflight(a) -> int:
    """Check the sample, the selector and the solver tree, and print the plan without running."""
    CF, semente_run = _helpers()
    insts = sample()[: a.limit or None]
    ok = len(insts) == 24 or bool(a.limit)
    dens = [density(p.name) for p in insts]
    print(f"1. sample: {len(insts)} instances with n*l < {SIZE_LIMIT} "
          f"({dens.count('sparse')} sparse, {dens.count('dense')} dense) from {SAMPLE.relative_to(ROOT)}")
    sel = _selection(insts)
    changed = [n for n, m in sel.items() if m["A_jtmin6000"] != m["B_jtmin0"]]
    print(f"2. selector: A {sorted({m['A_jtmin6000'] for m in sel.values()})}, "
          f"B {sorted({m['B_jtmin0'] for m in sel.values()})}; mode changes in {len(changed)} instances "
          f"({sum(density(n) == 'sparse' for n in changed)} sparse)")
    T = tasks(a.runs, insts)
    pend = [t for t in T if not record_path(t[2], t[1].name, t[0], a.out).exists()]
    secs = sum(CF.orcamento(OBJ, t[1].name, conj="II") * a.scale for t in pend)
    print(f"3. {len(T)} runs ({len(insts)} instances x {a.runs} seeds x 2 arms), {len(pend)} pending, "
          f"{secs / 3600:.2f} h of nominal budget; seeds {[semente_run(MASTER, u) for u in range(1, a.runs + 1)]}")
    r = subprocess.run([sys.executable, "-c", f"import sys;sys.path.insert(0,r'{HERE}');import pxeo6;print(pxeo6.__file__)"],
                       capture_output=True, text=True)
    print(f"4. solver tree in a clean process: {r.stdout.strip() or r.stderr.strip()[:80]}")
    ok &= str(HERE) in r.stdout
    print(f"5. output: {a.out}\n{'READY' if ok else 'DO NOT RUN: fix the items above'}")
    return 0 if ok else 1


def run(a) -> int:
    """Run the pending runs with the campaign protocol, one at a time."""
    CF, semente_run = _helpers()
    insts = sample()[: a.limit or None]
    for u, p, arm in tasks(a.runs, insts):
        f = record_path(arm, p.name, u, a.out)
        if f.exists():
            continue
        f.parent.mkdir(parents=True, exist_ok=True)
        tl = CF.orcamento(OBJ, p.name, conj="II") * a.scale
        t0 = time.time()
        r = subprocess.run([sys.executable, "-c", CHILD, str(HERE), str(p), str(semente_run(MASTER, u)),
                            str(tl), str(a.workers), str(ARMS[arm]), str(f)], capture_output=True, text=True)
        line = [x for x in r.stdout.splitlines() if x.startswith("RESULT ")]
        if r.returncode != 0 or not line:
            print(f"  {p.name} {arm} r{u}: FAILED\n{r.stdout[-800:]}{r.stderr[-800:]}")
            return 1
        _, val, wall, mode = line[-1].split()
        print(f"  {p.name.split('_sw')[0]:<22} {density(p.name):<6} r{u} {arm:<12} {mode:<9} "
              f"TFT {val:<7} {wall:>6}s (budget {tl:.1f}s, total {time.time() - t0:.0f}s)", flush=True)
    return report(a)


def _sign_p(pos: int, neg: int) -> float:
    """Exact two-sided sign test p-value."""
    n = pos + neg
    if n == 0:
        return 1.0
    k = min(pos, neg)
    return min(1.0, 2 * sum(math.comb(n, j) for j in range(k + 1)) / 2 ** n)


def _boot(xs, reps=10000, seed=MASTER):
    """Percentile bootstrap interval (95%) of the mean over instances."""
    if len(xs) < 2:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    ms = sorted(sum(rng.choice(xs) for _ in xs) / len(xs) for _ in range(reps))
    return ms[int(0.025 * reps)], ms[int(0.975 * reps) - 1]


def _summary(label, rows):
    """Paired summary of arm B against arm A over a set of per-run rows."""
    per_inst = {}
    for r in rows:
        per_inst.setdefault(r["instance"], []).append(r["diff_pct"])
    inst_means = [sum(v) / len(v) for v in per_inst.values()]
    run_d = [r["diff_pct"] for r in rows]
    lo, hi = _boot(inst_means)
    ipos, ineg = sum(d > 1e-12 for d in inst_means), sum(d < -1e-12 for d in inst_means)
    return {
        "set": label, "instances": len(per_inst), "runs": len(rows),
        "mean_diff_pct_B_vs_A": round(sum(inst_means) / len(inst_means), 3) if inst_means else "",
        "bootstrap95_low": round(lo, 3), "bootstrap95_high": round(hi, 3),
        "runs_B_better": sum(d < -1e-12 for d in run_d), "runs_equal": sum(abs(d) <= 1e-12 for d in run_d),
        "runs_B_worse": sum(d > 1e-12 for d in run_d),
        "instances_B_better": ineg, "instances_equal": len(inst_means) - ipos - ineg, "instances_B_worse": ipos,
        "sign_test_p_instances": round(_sign_p(ipos, ineg), 4),
        "mean_wall_A": round(sum(r["wall_A"] for r in rows) / len(rows), 2) if rows else "",
        "mean_wall_B": round(sum(r["wall_B"] for r in rows) / len(rows), 2) if rows else "",
    }


def report(a) -> int:
    """Pair the two arms by instance and seed, write the per-run and summary CSVs and print the summary."""
    insts = sample()[: a.limit or None]
    rows, missing = [], 0
    for u in range(1, a.runs + 1):
        for p in insts:
            recs = {}
            for arm in ARMS:
                f = record_path(arm, p.name, u, a.out)
                recs[arm] = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
            if None in recs.values():
                missing += 1
                continue
            A, B = recs["A_jtmin6000"], recs["B_jtmin0"]
            camp = CAMPAIGN / f"px-eo6_{p.name[:-4]}_r{u}.json"
            cv = json.loads(camp.read_text(encoding="utf-8"))["value"] if camp.exists() else ""
            rows.append({"instance": p.name, "density": density(p.name), "run": u, "seed": A["seed"],
                         "mode_A": A["mode"], "mode_B": B["mode"], "mode_changed": A["mode"] != B["mode"],
                         "tft_A": A["value"], "tft_B": B["value"],
                         "diff_pct": 100.0 * (B["value"] - A["value"]) / A["value"],
                         "wall_A": A["wall_seconds"], "wall_B": B["wall_seconds"],
                         "budget": A["requested_budget"], "campaign_tft_same_seed": cv})
    if not rows:
        print("no paired runs yet")
        return 1
    a.out.mkdir(parents=True, exist_ok=True)
    with (a.out / "ablation_size_guard_runs.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows({**r, "diff_pct": round(r["diff_pct"], 4)} for r in rows)
    summ = [_summary("all", rows),
            _summary("mode changed", [r for r in rows if r["mode_changed"]]),
            _summary("mode unchanged", [r for r in rows if not r["mode_changed"]])]
    summ = [s for s in summ if s["runs"]]
    with (a.out / "ablation_size_guard_summary.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(summ[0]))
        w.writeheader()
        w.writerows(summ)
    print(f"{len(rows)} paired runs ({missing} pairs incomplete); B - A in % of A, mean over instances:")
    for s in summ:
        print(f"  {s['set']:<15} {s['instances']:>2} inst  {s['mean_diff_pct_B_vs_A']:+.3f}% "
              f"[{s['bootstrap95_low']:+.3f}, {s['bootstrap95_high']:+.3f}]  runs B better/equal/worse "
              f"{s['runs_B_better']}/{s['runs_equal']}/{s['runs_B_worse']}  instances "
              f"{s['instances_B_better']}/{s['instances_equal']}/{s['instances_B_worse']}  "
              f"sign p {s['sign_test_p_instances']}  wall A {s['mean_wall_A']}s B {s['mean_wall_B']}s")
    return 0


def main(argv=None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preflight", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--runs", type=int, default=3, help="seeds per instance (runs 1..runs of the campaign rule)")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--scale", type=float, default=1.0, help="budget multiplier (1 for the experiment; smaller only for a smoke test)")
    ap.add_argument("--limit", type=int, default=0, help="first N instances only (smoke test)")
    ap.add_argument("--out", default=str(OUT), help="output folder")
    a = ap.parse_args(argv)
    a.out = Path(a.out)
    if a.preflight:
        return preflight(a)
    if a.run:
        return run(a)
    if a.report:
        return report(a)
    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
