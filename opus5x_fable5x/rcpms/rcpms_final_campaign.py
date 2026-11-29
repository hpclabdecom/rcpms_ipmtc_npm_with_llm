"""Campaign driver of BS-EO and BS-EO+CEM on RCPMS-II.

Each (instance, run) receives the PT group time as nominal wall-clock budget
(reference/pt_budgets_rcpms_ii.csv), is solved by bseo_par.solve_parallel with a
seed derived from the master seed and the run number, and is written as one JSON
record with the schedule and its re-evaluated makespan. A protocol manifest records
the parameters and the SHA-256 of the sources; re-running resumes. Selections:
full (180 instances), calibration (our development subset), evaluation (the held-out
sample of the hardware control) and smoke.
"""

from __future__ import annotations

import argparse
import csv
import json
import multiprocessing as mp
import statistics
import time
from collections import defaultdict
from pathlib import Path
import sys as _sys
from typing import Dict, List, Optional, Sequence, Tuple

from rcpms_core import load_instance, evaluate, flatten
from rcpms_aggregate import structural_values

ROOT = Path(__file__).resolve().parent.parent.parent
_sys.path.insert(0, str(ROOT / "rcpms_panel"))
INSTANCE_DIR = ROOT / "calmels_pt_brkga_git" / "PT-FMS" / "RCPMS" / "instance" / "RCPMSII"
BUDGETS = Path(__file__).resolve().parent / "reference" / "pt_budgets_rcpms_ii.csv"
REFERENCE = Path(__file__).resolve().parent / "reference" / "pt_reference_rcpms_ii.csv"
DEFAULT_OUT = ROOT / "results" / "rcpms" / "fable5" / "full_16w_minipc" / "rcpms_10runs"
SEED = 20260801
from campaign_common import (atomic_write_json, completed_runs,
                             protocol_manifest, bind_protocol,
                             overrun_pct)


DELTA_BANDS = [(1, 5, "low"), (6, 56, "mid"), (57, 68, "high")]


def band_of(delta: int) -> str:
    """Return the setup-time band (low, mid, high) of a setup time."""
    return next(name for lo, hi, name in DELTA_BANDS if lo <= delta <= hi)



def guard_output(out_dir: Path, default_out: Path, select: str,
                 scale: float, extra: str = "") -> None:
    """Refuse to write a reduced or rescaled run into a full_* campaign folder."""
    in_full = any(part.startswith("full_") for part in Path(out_dir).resolve().parts)
    if Path(out_dir).resolve() != Path(default_out).resolve() and not in_full:
        return
    reasons = []
    if select != "all":
        reasons.append(f"--select {select}")
    if scale != 1.0:
        reasons.append(f"--scale {scale}")
    if extra:
        reasons.append(extra)
    if reasons:
        raise SystemExit(
            f"refusing to write {', '.join(reasons)} into the campaign "
            f"directory {out_dir} (the default or a full_* campaign folder).\nUse --out with a directory of its own, "
            f"e.g. results/smoke/<name>.")

def load_config(path: Optional[str]) -> Optional[Dict[str, float]]:
    """Read solver constants from a parameters file in command-line form (key value pairs)."""
    if not path:
        return None
    import shlex
    tokens = shlex.split(Path(path).read_text(encoding="utf-8").strip())
    config: Dict[str, float] = {}
    for flag, value in zip(tokens[::2], tokens[1::2]):
        name = flag.lstrip("-").replace("-", "_")
        config[name] = float(value) if "." in value else int(value)
    return config or None

def inventory() -> Dict[str, Tuple[Path, int, int, int, int]]:
    """Index the RCPMS-II instances by file stem with (path, n, m, molds, setup time)."""
    out: Dict[str, Tuple[Path, int, int, int, int]] = {}
    for path in sorted(INSTANCE_DIR.iterdir()):
        if not path.is_file():
            continue
        with path.open(encoding="utf-8") as handle:
            n, m, l = (int(x) for x in handle.readline().split())
            delta = int(handle.readline().strip())
        out[path.name] = (path, n, m, l, delta)
    return out


def smoke_selection(meta: Dict[str, Tuple[Path, int, int, int, int]],
                    per_size: int = 7) -> List[str]:
    """Choose a small stratified set of instances per size for the smoke test."""
    by_size: Dict[int, Dict[Tuple[str, int], List[Tuple[int, str]]]] = defaultdict(
        lambda: defaultdict(list))
    for stem, (_path, n, m, _l, delta) in meta.items():
        digits = "".join(c for c in stem.split("_")[2] if c.isdigit())
        by_size[n][(band_of(delta), m)].append((int(digits or 0), stem))
    out: List[str] = []
    for n in sorted(by_size):
        cells = by_size[n]
        picked: List[str] = []
        round_index = 0
        while len(picked) < per_size:
            added = False
            for key in sorted(cells):
                pool = sorted(cells[key])
                if round_index < len(pool) and len(picked) < per_size:
                    picked.append(pool[round_index][1])
                    added = True
            if not added:
                break
            round_index += 1
        out.extend(picked)
    return out


def series_budgets(series: str, stems: Sequence[str]) -> Dict[str, float]:
    """Per-instance allowance = mean elapsed seconds of the PT runs of `series` (a source column of
    results/pt_summary.csv, e.g. evaluation_instances_minipc_trigger) on each selected instance."""
    table = ROOT / "results" / "pt_summary.csv"
    out: Dict[str, float] = {}
    with table.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["problem"] == "rcpms" and row["objective"] == "makespan" and row["source"] == series:
                out[row["instance"]] = float(row["mean_elapsed_s"])
    missing = [x for x in stems if x not in out]
    if missing:
        raise SystemExit(f"--budget-series {series}: no PT runs in {table} for {len(missing)} selected "
                         f"instance(s), e.g. {missing[:3]}; run parse_pt_logs.py after the PT series is complete")
    return out


def budgets() -> Dict[Tuple[int, int, int], float]:
    """Read the nominal budget of every (m, n, molds) group from the PT budget table."""
    if not BUDGETS.exists():
        raise SystemExit(f"missing {BUDGETS}; run rcpms_pt_reference_ii.py first")
    table: Dict[Tuple[int, int, int], float] = {}
    with BUDGETS.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            table[(int(row["n"]), int(row["m"]), int(row["l"]))] = \
                float(row["budget_seconds"])
    return table


def reference() -> Dict[str, Tuple[int, float]]:
    """Read the published PT reference value and time per instance stem, if the table exists."""
    table: Dict[str, Tuple[int, float]] = {}
    if not REFERENCE.exists():
        return table
    with REFERENCE.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            table[row["instance"]] = (int(row["pt_best"]), float(row["pt_mean"]))
    return table


def execute(stem: str, path: Path, budget: float, run: int, workers: int,
            method: str, out_dir: Path,
            config: Optional[Dict[str, float]] = None,
            budget_series: str = "") -> Dict[str, object]:
    """Solve one (instance, run) with the cooperative solver and write its JSON record."""
    from bseo_par import solve_parallel

    started = time.time()
    state, makespan = solve_parallel(str(path), budget, SEED % 100000 + run,
                                     workers, method, verbose=False,
                                     config=config)
    inst = load_instance(str(path))
    machines_jobs = [[job for block in state.mseq[machine]
                      for job in state.jobs[block]]
                     for machine in range(inst["m"])]
    perm, starts, ends = flatten(machines_jobs, inst["n"])
    verified = evaluate(perm, starts, ends, inst)
    if verified != makespan:
        raise RuntimeError(f"{stem} run {run}: solver says {makespan}, "
                           f"reference replica says {verified}")
    result = {"format": "rcpms-solution-v1", "instance": stem, "method": method,
              "run": run, "makespan": int(makespan), "verified_makespan": verified,
              "n": inst["n"], "m": inst["m"], "l": inst["t"],
              "delta": inst["change"], "workers": workers,
              "pt_budget_seconds": budget,
              "budget_source": budget_series or "published group mean",
              "wall_seconds": time.time() - started,
              "overrun_pct": round(overrun_pct(budget, time.time() - started), 2),
              "permutation": perm, "cut_start": starts, "cut_end": ends}
    atomic_write_json(out_dir / f"{method}_{stem}_r{run}.json", result)
    return result


def aggregate(out_dir: Path, runs: int, method: str) -> None:
    """Summarize the JSON records of a campaign per instance and group."""
    meta = inventory()
    ref = reference()
    values: Dict[str, Dict[int, int]] = defaultdict(dict)
    for path in out_dir.glob(f"{method}_*_r*.json"):
        name = path.stem[len(method) + 1:]
        stem, _, run = name.rpartition("_r")
        if stem in meta:
            values[stem][int(run)] = int(
                json.loads(path.read_text(encoding="utf-8"))["makespan"])
    if not values:
        print("no results yet")
        return

    floors: Dict[str, int] = {}
    rows = []
    for stem, series in sorted(values.items()):
        path, n, m, l, delta = meta[stem]
        got = sorted(series.values())
        if stem not in floors:
            floors[stem] = structural_values(load_instance(str(path)))[2]
        floor = floors[stem]
        best, mean = ref.get(stem, (None, None))
        rows.append({"instance": stem, "n": n, "m": m, "l": l, "delta": delta,
                     "runs": len(got), "best": min(got),
                     "mean": round(statistics.mean(got), 4),
                     "sd": round(statistics.pstdev(got), 4),
                     "pt_best": best if best is not None else "",
                     "pt_mean": mean if mean is not None else "",
                     "gap_best_pct": round(100 * (min(got) - best) / best, 4)
                     if best else "",
                     "L_struct": floor,
                     "gap_to_floor_pct": round(100 * (min(got) - floor) / floor, 4),
                     "certified_optimal": min(got) == floor})
    with (out_dir / f"{method}_instance_summary.csv").open(
            "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    strata: Dict[Tuple[int, int, int], List[Dict[str, object]]] = defaultdict(list)
    for row in rows:
        strata[(row["n"], row["m"], row["l"])].append(row)
    group_rows = []
    for key in sorted(strata):
        block = strata[key]
        pooled = [v for r in block for v in values[r["instance"]].values()]
        gaps = [float(r["gap_best_pct"]) for r in block if r["gap_best_pct"] != ""]
        group_rows.append({
            "n": key[0], "m": key[1], "l": key[2], "instances": len(block),
            "complete_instances": sum(1 for r in block if r["runs"] == runs),
            "S_star": round(statistics.mean(r["best"] for r in block), 4),
            "mu": round(statistics.mean(pooled), 4),
            "sigma": round(statistics.mean(r["sd"] for r in block), 4),
            "pt_S_star": round(statistics.mean(float(r["pt_best"]) for r in block), 4)
            if all(r["pt_best"] != "" for r in block) else "",
            "mean_gap_pct": round(statistics.mean(gaps), 4) if gaps else "",
            "certified": sum(1 for r in block if r["certified_optimal"]),
            "wins": sum(1 for g in gaps if g < 0),
            "ties": sum(1 for g in gaps if g == 0),
            "losses": sum(1 for g in gaps if g > 0)})
    with (out_dir / f"{method}_group_summary.csv").open(
            "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(group_rows[0].keys()))
        writer.writeheader()
        writer.writerows(group_rows)

    gaps = [float(r["gap_best_pct"]) for r in rows if r["gap_best_pct"] != ""]
    print(f"\n{method}: {len(rows)} instances with results "
          f"({sum(1 for r in rows if r['runs'] == runs)} complete at {runs} runs)")
    if gaps:
        print("=== RESULT (per instance, our best of all runs vs PT best of ten)")
        print("W-T-L against the PT per-instance best: %d-%d-%d, mean gap %+.3f%%"
              % (sum(1 for g in gaps if g < 0), sum(1 for g in gaps if g == 0),
                 sum(1 for g in gaps if g > 0), statistics.mean(gaps)))
    print("certified globally optimal: %d of %d"
          % (sum(1 for r in rows if r["certified_optimal"]), len(rows)))
    for size in (50, 100, 200):
        block = [r for r in rows if r["n"] == size]
        if not block:
            continue
        sub = [float(r["gap_best_pct"]) for r in block if r["gap_best_pct"] != ""]
        print("  n=%3d : %3d instances, certified %2d, W-T-L %d-%d-%d, "
              "mean gap %+.3f%%"
              % (size, len(block), sum(1 for r in block if r["certified_optimal"]),
                 sum(1 for g in sub if g < 0), sum(1 for g in sub if g == 0),
                 sum(1 for g in sub if g > 0),
                 statistics.mean(sub) if sub else float("nan")))
    print(f"written to {out_dir}/{method}_instance_summary.csv "
          f"and {method}_group_summary.csv")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command-line entry point: select instances, plan runs in run-major order, execute and aggregate.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--method", choices=("bseo", "cem"), default="bseo")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--workers", type=int, default=0,
                        help="walkers per run; 0 = every core")
    parser.add_argument("--sizes", default="50,100,200")
    parser.add_argument("--select", choices=("all", "smoke", "calibration", "evaluation"), default="all")
    parser.add_argument("--per-size", type=int, default=7)
    parser.add_argument("--order", choices=("run-major", "instance-major"),
                        default="run-major")
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--budget-series", default="",
                        help="take the per-instance allowance from the PT runs of this series in "
                             "results/pt_summary.csv (e.g. evaluation_instances_minipc_trigger) instead of the "
                             "published group means; requires --out outside the campaign folders")
    parser.add_argument("--params-file",
                        help="constants selected on the 10%% sample "
                             "(source/select_constants.py); omit for the "
                             "published configuration")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the plan (selection, resumption state, "
                             "wall clock) and exit without running or "
                             "freezing a protocol")
    args = parser.parse_args(argv)
    if args.params_file and not Path(args.params_file).is_file():
        raise SystemExit(f"--params-file {args.params_file} not found: run stage 1 first "
                         f"(hardware_experiments/calibration_sensitivity/select_constants.py)")
    args.out.mkdir(parents=True, exist_ok=True)

    if args.report:
        aggregate(args.out, args.runs, args.method)
        return 0

    meta = inventory()
    budget_table = budgets()
    ref = reference()
    sizes = {int(x) for x in args.sizes.split(",")}
    if args.select == "smoke":
        stems = [s for s in smoke_selection(meta, args.per_size)
                 if meta[s][1] in sizes]
    elif args.select in ("calibration", "evaluation"):
        manifest = (ROOT / "calibration_instances" / "rcpms" / "manifest_rcpms.csv" if args.select == "calibration"
                    else ROOT / "evaluation_instances" / "rcpms" / "manifest_rcpms.csv")
        with manifest.open(encoding="utf-8") as handle:
            wanted = {row["stem"] for row in csv.DictReader(handle)}
        stems = [s for s, (_p, n, *_r) in meta.items() if s in wanted and n in sizes]
    else:
        stems = [s for s, (_p, n, *_r) in meta.items() if n in sizes]
    stems.sort(key=lambda s: (meta[s][1], meta[s][2], meta[s][3], s))

    tasks: List[Tuple[str, int]] = []
    if args.order == "run-major":
        for run in range(1, args.runs + 1):
            tasks.extend((s, run) for s in stems)
    else:
        for s in stems:
            tasks.extend((s, run) for run in range(1, args.runs + 1))
    valid = completed_runs(args.out) if args.out.exists() else {}
    pending = [(s, r) for s, r in tasks
               if f"{args.method}_{s}_r{r}.json" not in valid]
    if args.limit:
        pending = pending[:args.limit]

    config = load_config(getattr(args, "params_file", None))
    if config:
        print(f"tuned constants from {args.params_file}: {config}")
    per_instance = series_budgets(args.budget_series, stems) if args.budget_series else None

    def allowance(stem: str) -> float:
        """Return the nominal budget of an instance after scaling."""
        base = per_instance[stem] if per_instance else budget_table[meta[stem][1:4]]
        return base * args.scale

    if per_instance:
        print(f"allowances from the PT series {args.budget_series} (results/pt_summary.csv), per instance; "
              f"mean {statistics.mean(per_instance[s] for s in stems):.1f} s against "
              f"{statistics.mean(budget_table[meta[s][1:4]] for s in stems):.1f} s published")
    workers = args.workers or mp.cpu_count()
    remaining = sum(allowance(s) for s, _ in pending)
    composition = defaultdict(int)
    for s in stems:
        composition[(meta[s][1], band_of(meta[s][4]))] += 1
    print(f"selection '{args.select}', method {args.method.upper()}: "
          f"{len(stems)} instances, {args.runs} runs, order {args.order}")
    print(f"  by (n, band) : {dict(sorted(composition.items()))}")
    print(f"  walkers per run {workers};  pending {len(pending)} runs;  "
          f"remaining wall clock {remaining / 3600:.1f} h\n")

    if args.dry_run:
        print("dry run: nothing executed, no protocol frozen")
        return 0

    guard_output(args.out, DEFAULT_OUT, args.select, args.scale,
                 extra=f"--budget-series {args.budget_series}" if args.budget_series else "")
    bind_protocol(args.out, protocol_manifest(
        ROOT, args.method,
        [Path(__file__), Path(__file__).parent / "bseo.py",
         Path(__file__).parent / "bseo_cem.py",
         Path(__file__).parent / "bseo_par.py",
         Path(__file__).parent / "solver_v2.py"],
        runs=args.runs, scale=args.scale, select=args.select,
        workers=args.workers, seed=SEED,
        params_file=Path(args.params_file).name if args.params_file else "a-priori",
        budget_series=args.budget_series or "published group means"),
        filename=f"protocol_{args.method}.json")

    done = ahead = level = behind = 0
    for stem, run in pending:
        path, n, m, l, _delta = meta[stem]
        result = execute(stem, path, allowance(stem),
                         run, workers, args.method, args.out, config,
                         budget_series=args.budget_series)
        done += 1
        best = ref.get(stem, (None, None))[0]
        mark = ""
        if best:
            value = int(result["makespan"])
            ahead += value < best
            level += value == best
            behind += value > best
            mark = ("  PT*=%6d  %+7.3f%%  %s" %
                    (best, 100 * (value - best) / best,
                     "WIN " if value < best else "TIE " if value == best else "loss"))
        print("[%5d/%5d] %-34s r%-2d n=%3d  ours=%7d%s   single runs at or "
              "under PT best: %d/%d"
              % (done, len(pending), stem[:34], run, n,
                 int(result["makespan"]), mark, ahead + level,
                 ahead + level + behind), flush=True)
        if done % 25 == 0:
            aggregate(args.out, args.runs, args.method)

    aggregate(args.out, args.runs, args.method)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
