"""Campaign driver of PR-EO v2 on IPMTC-II.

Each (instance, run) receives as nominal wall-clock budget the mean PT time of its
(n, m, l, C) class, computed from the PT execution logs
(reference/pt_budgets_ipmtc_ii.csv); it is solved by ipmtc_pool.solve_pool with a seed
derived from the master seed and the run number, re-evaluated by the reference port
of the PT evaluator, and written as one JSON record. A protocol manifest records the
parameters and the SHA-256 of the sources; re-running resumes. Selections: full
(1,440 instances), calibration (our development subset), evaluation (the held-out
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

from ipmtc_core import load_instance, gpca_switches
from ipmtc_preo2 import get_kernel
from ipmtc_pool import solve_pool

ROOT = Path(__file__).resolve().parent.parent.parent
_sys.path.insert(0, str(ROOT / "rcpms_panel"))
INSTANCE_ROOT = ROOT / "calmels_pt_brkga_git" / "PT-FMS" / "IPMTC" / "instance" / "ipmtc-ii"
BUDGETS = Path(__file__).resolve().parent / "reference" / "pt_budgets_ipmtc_ii.csv"
REFERENCE = Path(__file__).resolve().parent / "reference" / "pt_reference_ipmtc_ii.csv"
DEFAULT_OUT = ROOT / "results" / "ipmtc" / "opus5" / "full_44w_xeon" / "ipmtc_10runs"
SEED = 20260801
from campaign_common import (atomic_write_json, completed_runs,
                             protocol_manifest, bind_protocol,
                             overrun_pct)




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
    """Read solver constants from a parameters file in command-line form."""
    if not path:
        return None
    import shlex
    tokens = shlex.split(Path(path).read_text(encoding="utf-8").strip())
    config: Dict[str, float] = {}
    for flag, value in zip(tokens[::2], tokens[1::2]):
        name = flag.lstrip("-").replace("-", "_")
        config[name] = float(value) if "." in value else int(value)
    return config or None

INVENTORY_CACHE = Path(__file__).resolve().parent / "reference" / ".inventory_ipmtc_ii.csv"
_DELTA: Dict[str, int] = {}


def inventory() -> Dict[str, Tuple[Path, int, int, int, int]]:
    """Index the IPMTC-II instances by stem with (path, n, m, l, C), using a CSV cache."""
    out: Dict[str, Tuple[Path, int, int, int, int]] = {}
    if INVENTORY_CACHE.exists():
        with INVENTORY_CACHE.open(encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                out[row["stem"]] = (ROOT / row["source"], int(row["n"]),
                                    int(row["m"]), int(row["l"]), int(row["C"]))
                _DELTA[row["stem"]] = int(row["delta"])
        if len(out) == 1440:
            return out
        _DELTA.clear()
        out = {}
    for path in sorted(INSTANCE_ROOT.glob("*/*.PMTC")):
        with path.open(encoding="utf-8") as handle:
            head = handle.readline().split()
            delta = int(handle.readline().strip())
        out[path.stem] = (path, int(head[1]), int(head[0]),
                          int(head[2]), int(head[3]))
        _DELTA[path.stem] = delta
    INVENTORY_CACHE.parent.mkdir(parents=True, exist_ok=True)
    with INVENTORY_CACHE.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["stem", "n", "m", "l", "C", "delta", "source"])
        for stem, (path, n, m, l, C) in out.items():
            writer.writerow([stem, n, m, l, C, _DELTA[stem],
                             str(path.relative_to(ROOT))])
    return out


SMOKE_BANDS = [(1, 5, "low"), (6, 30, "mid"), (31, 68, "high")]


def delta_of(path: Path) -> int:
    """Return the tool-change time of an instance."""
    stem = Path(path).stem
    if stem in _DELTA:
        return _DELTA[stem]
    with Path(path).open(encoding="utf-8") as handle:
        handle.readline()
        _DELTA[stem] = int(handle.readline().strip())
    return _DELTA[stem]


def smoke_selection(meta: Dict[str, Tuple[Path, int, int, int, int]],
                    sizes: Sequence[int] = (50, 100, 200),
                    per_cell: int = 3) -> List[str]:
    """Choose a small stratified set of instances per job count for the smoke test."""
    families: Dict[Tuple[int, str], Dict[Tuple[int, int], List[Tuple[int, str]]]] = \
        defaultdict(lambda: defaultdict(list))
    for stem, (path, n, _m, l, C) in meta.items():
        if n not in sizes:
            continue
        band = next((name for lo, hi, name in SMOKE_BANDS
                     if lo <= delta_of(path) <= hi), None)
        if band is None:
            continue
        digits = "".join(c for c in stem.split("_")[0] if c.isdigit())
        families[(n, band)][(l, C)].append((int(digits or 0), stem))

    order = {"low": 0, "mid": 1, "high": 2}
    out: List[str] = []
    for n, band in sorted(families, key=lambda k: (k[0], order[k[1]])):
        pools = {key: sorted(v) for key, v in families[(n, band)].items()}
        picked: List[str] = []
        tight = pools.get((30, 10), [])
        if tight:
            picked.append(tight[0][1])
        others = sorted(key for key in pools if key != (30, 10))
        taken = {(30, 10): 1} if tight else {}
        index = 0
        while len(picked) < per_cell and others:
            progressed = False
            for key in others:
                if len(picked) >= per_cell:
                    break
                used = taken.get(key, 0)
                if used < len(pools[key]):
                    picked.append(pools[key][used][1])
                    taken[key] = used + 1
                    progressed = True
            if not progressed:
                break
            index += 1
        while len(picked) < per_cell and len(picked) < sum(len(v) for v in pools.values()):
            used = taken.get((30, 10), 0)
            if used >= len(tight):
                break
            picked.append(tight[used][1])
            taken[(30, 10)] = used + 1
        out.extend(picked)
    return out


def series_budgets(series: str, stems: Sequence[str]) -> Dict[str, float]:
    """Per-instance allowance = mean elapsed seconds of the PT runs of `series` (a source column of
    results/pt_summary.csv, e.g. evaluation_instances_xeon_trigger) on each selected instance."""
    table = ROOT / "results" / "pt_summary.csv"
    out: Dict[str, float] = {}
    with table.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["problem"] == "ipmtc" and row["objective"] == "makespan" and row["source"] == series:
                out[row["instance"]] = float(row["mean_elapsed_s"])
    missing = [x for x in stems if x not in out]
    if missing:
        raise SystemExit(f"--budget-series {series}: no PT runs in {table} for {len(missing)} selected "
                         f"instance(s), e.g. {missing[:3]}; run parse_pt_logs.py after the PT series is complete")
    return out


def budgets() -> Dict[Tuple[int, int, int, int], float]:
    """Read the nominal budget of every (n, m, l, C) class from the PT budget table."""
    if not BUDGETS.exists():
        raise SystemExit(f"missing {BUDGETS}; run ipmtc_pt_reference_ii.py first")
    table: Dict[Tuple[int, int, int, int], float] = {}
    with BUDGETS.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            table[(int(row["n"]), int(row["m"]), int(row["l"]), int(row["C"]))] = \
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
            out_dir: Path, config: Optional[Dict[str, float]] = None,
            prior: Optional[dict] = None, budget_series: str = "") -> Dict[str, object]:
    """Solve one (instance, run) with the cooperative solver, re-evaluate it and write its JSON record.
    """
    started = time.time()
    result = solve_pool(path, budget=budget, run_seed=SEED % 100000 + run,
                        workers=workers, config=config, prior=prior)
    inst = load_instance(path)
    schedules = [entry["jobs"] for entry in result["machine_schedules"]]
    jobs = [j for s in schedules for j in s]
    if sorted(jobs) != list(range(inst.jobs)):
        raise RuntimeError(f"{stem} run {run}: schedule is not a partition")
    verified = max(sum(inst.processing[j] for j in s)
                   + inst.change_cost * gpca_switches(s, inst) for s in schedules)
    if verified != int(result["makespan"]):
        raise RuntimeError(f"{stem} run {run}: reported {result['makespan']}, "
                           f"reference port says {verified}")
    result["run"] = run
    result["verified_makespan"] = verified
    result["pt_budget_seconds"] = budget
    result["budget_source"] = budget_series or "PT-matched group budget"
    result["wall_seconds"] = time.time() - started
    result["overrun_pct"] = round(overrun_pct(budget, result["wall_seconds"]), 2)
    atomic_write_json(out_dir / f"{stem}_r{run}.json", result)
    return result


def aggregate(out_dir: Path, runs: int) -> None:
    """Summarize the JSON records of a campaign per instance and group."""
    meta = inventory()
    ref = reference()
    values: Dict[str, Dict[int, int]] = defaultdict(dict)
    for path in out_dir.glob("*_r*.json"):
        stem, _, run = path.stem.rpartition("_r")
        if stem in meta:
            values[stem][int(run)] = int(
                json.loads(path.read_text(encoding="utf-8"))["makespan"])
    if not values:
        print("no results yet")
        return

    rows = []
    for stem, series in sorted(values.items()):
        _, n, m, l, C = meta[stem]
        got = sorted(series.values())
        best, mean = ref.get(stem, (None, None))
        rows.append({"instance": stem, "n": n, "m": m, "l": l, "C": C,
                     "runs": len(got), "best": min(got),
                     "mean": round(statistics.mean(got), 4),
                     "sd": round(statistics.pstdev(got), 4),
                     "pt_best": best if best is not None else "",
                     "pt_mean": mean if mean is not None else "",
                     "gap_best_pct": round(100 * (min(got) - best) / best, 4)
                     if best else ""})
    with (out_dir / "instance_summary.csv").open("w", newline="",
                                                 encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    strata: Dict[Tuple[int, int, int, int], List[Dict[str, object]]] = defaultdict(list)
    for row in rows:
        strata[(row["n"], row["m"], row["l"], row["C"])].append(row)
    group_rows = []
    for key in sorted(strata):
        block = strata[key]
        complete = [r for r in block if r["runs"] == runs]
        pooled = [v for r in block for v in values[r["instance"]].values()]
        gaps = [float(r["gap_best_pct"]) for r in block if r["gap_best_pct"] != ""]
        group_rows.append({
            "n": key[0], "m": key[1], "l": key[2], "C": key[3],
            "instances": len(block), "complete_instances": len(complete),
            "S_star": round(statistics.mean(r["best"] for r in block), 4),
            "mu": round(statistics.mean(pooled), 4),
            "pt_S_star": round(statistics.mean(float(r["pt_best"]) for r in block), 4)
            if all(r["pt_best"] != "" for r in block) else "",
            "mean_gap_pct": round(statistics.mean(gaps), 4) if gaps else "",
            "wins": sum(1 for g in gaps if g < 0),
            "ties": sum(1 for g in gaps if g == 0),
            "losses": sum(1 for g in gaps if g > 0)})
    with (out_dir / "group_summary.csv").open("w", newline="",
                                              encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(group_rows[0].keys()))
        writer.writeheader()
        writer.writerows(group_rows)

    total_gaps = [float(r["gap_best_pct"]) for r in rows if r["gap_best_pct"] != ""]
    print(f"\n{len(rows)} instances with results "
          f"({sum(1 for r in rows if r['runs'] == runs)} complete at {runs} runs)")
    if total_gaps:
        print("=== RESULT (per instance, our best of all runs vs PT best of ten)")
        print("W-T-L against the PT per-instance best: %d-%d-%d, mean gap %+.3f%%"
              % (sum(1 for g in total_gaps if g < 0),
                 sum(1 for g in total_gaps if g == 0),
                 sum(1 for g in total_gaps if g > 0),
                 statistics.mean(total_gaps)))
    for size in (50, 100, 200):
        block = [float(r["gap_best_pct"]) for r in rows
                 if r["n"] == size and r["gap_best_pct"] != ""]
        if block:
            print("  n=%3d : %4d instances, W-T-L %d-%d-%d, mean gap %+.3f%%"
                  % (size, len(block), sum(1 for g in block if g < 0),
                     sum(1 for g in block if g == 0),
                     sum(1 for g in block if g > 0), statistics.mean(block)))
    print(f"written to {out_dir}/instance_summary.csv and group_summary.csv")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command-line entry point: select instances, plan runs in run-major order, execute and aggregate.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--workers", type=int, default=0,
                        help="cooperating walkers per run; 0 = every core")
    parser.add_argument("--sizes", default="50,100,200",
                        help="comma-separated job counts to include")
    parser.add_argument("--select", choices=("all", "smoke", "calibration", "evaluation"), default="all",
                        help="smoke = balanced sample over the 50- and "
                             "100-job sizes, every (l,C) family and three "
                             "delta bands; calibration / evaluation = the "
                             "instances of calibration_instances/ipmtc or "
                             "evaluation_instances/ipmtc")
    parser.add_argument("--per-cell", type=int, default=3,
                    help="instances per (job size, delta band) cell "
                         "in the smoke selection")
    parser.add_argument("--order", choices=("run-major", "instance-major"),
                        default="run-major")
    parser.add_argument("--scale", type=float, default=1.0,
                        help="multiplier on the PT budget (1.0 = PT-matched)")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--report", action="store_true",
                        help="aggregate existing results and exit")
    parser.add_argument("--use-prior", action="store_true",
                        help="seed the UCB1 restart selector from the prior "
                             "learned on treino/ipmtc "
                             "(source/ipmtc/ipmtc_prime_bandit.py). Off by "
                             "default so that a run is comparable with the "
                             "smoke that preceded it.")
    parser.add_argument("--dry-run", action="store_true",
                        help="print selection, pending runs and remaining wall clock; execute nothing, freeze no protocol")
    parser.add_argument("--budget-series", default="",
                        help="take the per-instance allowance from the PT runs of this series in "
                             "results/pt_summary.csv (e.g. evaluation_instances_xeon_trigger) instead of the "
                             "PT-matched group budgets; requires --out outside the campaign folders")
    parser.add_argument("--params-file",
                        help="constants selected on the 10%% sample "
                             "(source/select_constants.py); omit for "
                             "the published configuration")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    if args.params_file and not Path(args.params_file).is_file():
        raise SystemExit(f"--params-file {args.params_file} not found: run stage 1 first "
                         f"(hardware_experiments/calibration_sensitivity/select_constants.py)")
    args.out.mkdir(parents=True, exist_ok=True)

    if args.report:
        aggregate(args.out, args.runs)
        return 0

    meta = inventory()
    budget_table = budgets()
    ref = reference()
    sizes = {int(x) for x in args.sizes.split(",")}
    if args.select == "smoke":
        stems = smoke_selection(meta, sorted(sizes) or (50, 100, 200),
                                args.per_cell)
    elif args.select in ("calibration", "evaluation"):
        manifest = (ROOT / "calibration_instances" / "ipmtc" / "manifest_ipmtc.csv" if args.select == "calibration"
                    else ROOT / "evaluation_instances" / "ipmtc" / "manifest_ipmtc.csv")
        with manifest.open(encoding="utf-8") as handle:
            wanted = {row["stem"] for row in csv.DictReader(handle)}
        stems = [s for s, (_, n, *_rest) in meta.items() if s in wanted and n in sizes]
    else:
        stems = [s for s, (_, n, *_rest) in meta.items() if n in sizes]
    stems.sort(key=lambda s: (meta[s][1], meta[s][2], meta[s][3], meta[s][4], s))

    probe = load_instance(meta[stems[0]][0])
    if get_kernel(probe):
        print("compiled kernel: ACTIVE (verified against the reference decoder)")
    elif not args.force:
        import ipmtc_ckernel
        print(ipmtc_ckernel.diagnose())
        print("\nRefusing to start on the pure-Python fallback (~50x slower). "
              "Run  pip install ziglang  or pass --force.")
        return 2

    tasks: List[Tuple[str, int]] = []
    if args.order == "run-major":
        for run in range(1, args.runs + 1):
            tasks.extend((s, run) for s in stems)
    else:
        for s in stems:
            tasks.extend((s, run) for run in range(1, args.runs + 1))
    _valid = completed_runs(args.out) if args.out.exists() else {}
    pending = [(s, r) for s, r in tasks
               if f"{s}_r{r}.json" not in _valid]
    if args.limit:
        pending = pending[:args.limit]

    if args.dry_run:
        per_instance = series_budgets(args.budget_series, stems) if args.budget_series else None
        rem = sum((per_instance[s] if per_instance else budget_table[meta[s][1:]]) * args.scale for s, _ in pending)
        import statistics as _st
        if per_instance:
            print(f"allowances from the PT series {args.budget_series}: mean {_st.mean(per_instance[s] for s in stems):.1f} s "
                  f"against {_st.mean(budget_table[meta[s][1:]] for s in stems):.1f} s PT-matched")
        print(f"dry run: selection '{args.select}', {len(stems)} instances, {args.runs} runs, pending {len(pending)} runs, "
              f"remaining wall clock {rem / 3600:.1f} h; nothing executed, no protocol frozen")
        return 0

    guard_output(args.out, DEFAULT_OUT, args.select, args.scale,
                 ", ".join(x for x in ["--use-prior" if args.use_prior else "",
                                       f"--budget-series {args.budget_series}" if args.budget_series else ""] if x))
    config = load_config(getattr(args, "params_file", None))
    per_instance = series_budgets(args.budget_series, stems) if args.budget_series else None

    def allowance(stem: str) -> float:
        """Return the nominal budget of an instance after scaling."""
        base = per_instance[stem] if per_instance else budget_table[meta[stem][1:]]
        return base * args.scale

    if per_instance:
        import statistics as _st
        print(f"allowances from the PT series {args.budget_series} (results/pt_summary.csv), per instance; "
              f"mean {_st.mean(per_instance[s] for s in stems):.1f} s against "
              f"{_st.mean(budget_table[meta[s][1:]] for s in stems):.1f} s PT-matched")
    bind_protocol(args.out, protocol_manifest(
        ROOT, "preo2",
        [Path(__file__), Path(__file__).parent / "ipmtc_preo2.py",
         Path(__file__).parent / "ipmtc_pool.py",
         Path(__file__).parent / "ipmtc_fast.py",
         Path(__file__).parent / "ipmtc_kernel.c"],
        runs=args.runs, scale=args.scale, select=args.select,
        workers=args.workers, seed=SEED, use_prior=args.use_prior,
        params_file=Path(args.params_file).name if args.params_file else "a-priori",
        budget_series=args.budget_series or "PT-matched group budgets"))

    if config:
        print(f"tuned constants from {args.params_file}: {config}")
    workers = args.workers or mp.cpu_count()
    remaining = sum(allowance(s) for s, _ in pending)
    if args.select == "smoke":
        bands = defaultdict(int)
        for stem in stems:
            path, n, *_ = meta[stem]
            band = next((name for lo, hi, name in SMOKE_BANDS
                         if lo <= delta_of(path) <= hi), "?")
            bands[(n, band)] += 1
        print("smoke selection:", dict(sorted(bands.items())))
    print(f"instances {len(stems)}, runs {args.runs}, order {args.order}")
    print(f"  tasks done {len(tasks) - len([1 for s, r in tasks if not (args.out / f'{s}_r{r}.json').exists()])}"
          f" / {len(tasks)};  pending now {len(pending)}")
    print(f"  walkers per run {workers};  remaining wall clock "
          f"{remaining / 3600:.1f} h ({remaining / 86400:.1f} days)\n")

    done, ahead, level, behind = 0, 0, 0, 0
    for stem, run in pending:
        path, n, m, l, C = meta[stem]
        prior = None
        if args.use_prior:
            from ipmtc_prime_bandit import load_prior
            band = next(nm for lo, hi, nm in SMOKE_BANDS
                        if lo <= delta_of(path) <= hi)
            prior = load_prior(band, l, C)
        result = execute(stem, path, allowance(stem),
                         run, workers, args.out, config, prior, budget_series=args.budget_series)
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
        print("[%5d/%5d] %-44s r%-2d n=%3d  ours=%7d%s   single runs under "
              "PT best: %d/%d"
              % (done, len(pending), stem[:44], run, n,
                 int(result["makespan"]), mark, ahead, ahead + level + behind),
              flush=True)
        if done % 25 == 0:
            aggregate(args.out, args.runs)

    aggregate(args.out, args.runs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
