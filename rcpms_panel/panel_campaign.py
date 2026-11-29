"""Campaign driver of the RCPMS panel: the five solvers under the same protocol.

Runs BS-EO, BS-EO+CEM (Fable 5), CE-BCF (GPT-5.5), PA+VND (Gemini 3.1) and GRASP-PT/AC
(Opus 4.6) on RCPMS-II through each project's panel_adapter.py: the PT group time as
nominal wall-clock budget, 16 workers, ten runs per instance with seeds derived from
the master seed, every schedule re-evaluated with the port of the PT evaluator
(rcpms_core.evaluate), one JSON record per run and a protocol manifest. Re-running
resumes.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "opus5x_fable5x" / "rcpms"))

INSTANCE_DIR = ROOT / "calmels_pt_brkga_git" / "PT-FMS" / "RCPMS" / "instance" / "RCPMSII"
BUDGETS = ROOT / "opus5x_fable5x" / "rcpms" / "reference" / "pt_budgets_rcpms_ii.csv"
REFERENCE = ROOT / "opus5x_fable5x" / "rcpms" / "reference" / "pt_reference_rcpms_ii.csv"
OUT_ROOT = ROOT / "results" / "rcpms"
from campaign_common import (atomic_write_json, completed_runs,
                             protocol_manifest, bind_protocol,
                             overrun_pct)

SEED = 20260801
DELTA_BANDS = [(1, 5, "low"), (6, 56, "mid"), (57, 68, "high")]

METHODS: Dict[str, Tuple[Path, str, List[str]]] = {
    "bseo":    (ROOT, "opus5x_fable5x/rcpms/panel_adapter.py", ["--method", "bseo"]),
    "cem":     (ROOT, "opus5x_fable5x/rcpms/panel_adapter.py", ["--method", "cem"]),
    "cebcf":   (ROOT / "gpt5_5_rcpms", "code/panel_adapter.py", []),
    "pavnd":   (ROOT / "gemini3_1_rcpms", "code/panel_adapter.py", []),
    "grasppt": (ROOT / "opus4_6_rcpms", "code/panel_adapter.py", []),
}

OUT_DIRS: Dict[str, Path] = {
    "bseo":    OUT_ROOT / "fable5" / "panel_bseo",
    "cem":     OUT_ROOT / "fable5" / "panel_cem",
    "cebcf":   OUT_ROOT / "gpt5_5" / "cebcf",
    "pavnd":   OUT_ROOT / "gemini3_1" / "pavnd",
    "grasppt": OUT_ROOT / "opus4_6" / "grasppt",
}


def out_dir_of(method: str, suffix: str = "") -> Path:
    """Return the output folder of a method (results/rcpms/<llm>/<method>, or results/smoke with a
    suffix).
    """
    if suffix:
        return ROOT / "results" / "smoke" / f"panel_{method}{suffix}"
    return OUT_DIRS[method]


def band_of(delta: int) -> str:
    """Return the setup-time band of a setup time."""
    return next(name for lo, hi, name in DELTA_BANDS if lo <= delta <= hi)


def inventory() -> Dict[str, Tuple[Path, int, int, int, int]]:
    """Index the RCPMS-II instances by stem with (path, n, m, molds, setup time)."""
    out: Dict[str, Tuple[Path, int, int, int, int]] = {}
    for path in sorted(INSTANCE_DIR.iterdir()):
        if not path.is_file():
            continue
        with path.open(encoding="utf-8") as handle:
            n, m, l = (int(x) for x in handle.readline().split())
            delta = int(handle.readline().strip())
        out[path.name] = (path, n, m, l, delta)
    return out


def smoke_selection(meta, per_size: int = 7) -> List[str]:
    """Choose a small stratified set of instances for the smoke test."""
    cells = defaultdict(list)
    for stem, (_p, n, m, _l, delta) in meta.items():
        cells[(n, band_of(delta), m)].append(stem)
    out: List[str] = []
    for n in sorted({key[0] for key in cells}):
        picked, index = [], 0
        keys = sorted(key for key in cells if key[0] == n)
        while len(picked) < per_size:
            added = False
            for key in keys:
                pool = sorted(cells[key])
                if index < len(pool) and len(picked) < per_size:
                    picked.append(pool[index])
                    added = True
            if not added:
                break
            index += 1
        out.extend(picked)
    return out


def budgets() -> Dict[Tuple[int, int, int], float]:
    """Read the nominal budget of every group from the PT budget table."""
    if not BUDGETS.exists():
        raise SystemExit(f"missing {BUDGETS}; run rcpms_pt_reference_ii.py first")
    with BUDGETS.open(encoding="utf-8") as handle:
        return {(int(r["n"]), int(r["m"]), int(r["l"])): float(r["budget_seconds"])
                for r in csv.DictReader(handle)}


def reference() -> Dict[str, Tuple[int, float]]:
    """Read the published PT reference value and time per instance, if the table exists."""
    if not REFERENCE.exists():
        return {}
    with REFERENCE.open(encoding="utf-8") as handle:
        return {r["instance"]: (int(r["pt_best"]), float(r["pt_mean"]))
                for r in csv.DictReader(handle)}


def execute(method: str, stem: str, path: Path, budget: float, run: int,
            workers: int, params_file: Optional[str], out_dir: Path,
            budget_scale: float = 1.0) -> dict:
    """Run one method on one (instance, run) through its adapter, re-evaluate the schedule and write
    its JSON record.
    """
    from rcpms_core import load_instance, evaluate, flatten

    budget = budget * budget_scale
    cwd, adapter, extra = METHODS[method]
    command = [sys.executable, adapter, "--instance", str(path.resolve()),
               "--seed", str(SEED % 100000 + run),
               "--time-limit", f"{budget:.4f}", "--workers", str(workers)] + extra
    if params_file:
        command += ["--params-file", str(Path(params_file).resolve())]

    started = time.time()
    proc = subprocess.run(command, cwd=str(cwd), capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"{method} failed on {stem} run {run}:\n{proc.stderr[-2000:]}")
    payload = json.loads([line for line in proc.stdout.splitlines()
                          if line.strip().startswith("{")][-1])

    inst = load_instance(str(path))
    if "machines" in payload:
        perm, starts, ends = flatten(payload["machines"], inst["n"])
    else:
        perm = list(payload["permutation"])
        starts, ends = list(payload["cut_start"]), list(payload["cut_end"])
    if sorted(perm) != list(range(inst["n"])):
        raise RuntimeError(f"{method} {stem} run {run}: schedule is not a permutation")
    verified = evaluate(perm, starts, ends, inst)
    if verified != int(payload["makespan"]):
        raise RuntimeError(f"{method} {stem} run {run}: solver reported "
                           f"{payload['makespan']}, reference replica says {verified}")

    result = {"format": "rcpms-panel-v1", "method": method, "instance": stem,
              "run": run, "seed": SEED % 100000 + run,
              "makespan": verified, "n": inst["n"], "m": inst["m"],
              "l": inst["t"], "delta": inst["change"], "workers": workers,
              "pt_budget_seconds": budget, "budget_scale": budget_scale,
              "wall_seconds": time.time() - started,
              "overrun_pct": round(overrun_pct(budget, time.time() - started), 2),
              "params_file": params_file or "a-priori",
              "permutation": perm, "cut_start": starts, "cut_end": ends}
    out_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_json(out_dir / f"{stem}_r{run}.json", result)
    return result


def aggregate(methods: Sequence[str], suffix: str = "") -> None:
    """Summarize the records of the methods per instance and group."""
    meta = inventory()
    ref = reference()
    per_instance = defaultdict(dict)
    for method in methods:
        directory = out_dir_of(method, suffix)
        for path in sorted(directory.glob("*_r*.json")):
            row = json.loads(path.read_text(encoding="utf-8"))
            per_instance[(method, row["instance"])][row["run"]] = row["makespan"]

    inst_rows, group = [], defaultdict(lambda: defaultdict(list))
    for (method, stem), runs in sorted(per_instance.items()):
        values = [runs[k] for k in sorted(runs)]
        _p, n, m, l, delta = meta[stem]
        best, mean = min(values), statistics.mean(values)
        pt_best = ref.get(stem, (0, 0.0))[0]
        inst_rows.append({"method": method, "instance": stem, "n": n, "m": m,
                          "l": l, "delta": delta, "band": band_of(delta),
                          "runs": len(values), "best": best,
                          "mean": round(mean, 2),
                          "sigma": round(statistics.pstdev(values), 3)
                          if len(values) > 1 else 0.0,
                          "pt_best": pt_best,
                          "gap_pct": round(100 * (best - pt_best) / pt_best, 3)
                          if pt_best else ""})
        group[(method, n, m, l)]["best"].append(best)
        group[(method, n, m, l)]["all"].extend(values)

    if not inst_rows:
        looked = ", ".join(f"{m}{suffix}" for m in methods)
        print(f"no results found in: {looked}\n"
              f"  (a run at --budget-scale != 1.0 writes to <method>_scaled)")
        return

    target = OUT_ROOT if not suffix else ROOT / "results" / "smoke"
    target.mkdir(parents=True, exist_ok=True)
    name = f"instance_panel{suffix}.csv"
    with (target / name).open("w", newline="",
                              encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(inst_rows[0]))
        writer.writeheader()
        writer.writerows(inst_rows)

    group_rows = []
    for (method, n, m, l), data in sorted(group.items()):
        group_rows.append({"method": method, "n": n, "m": m, "l": l,
                           "instances": len(data["best"]),
                           "runs": len(data["all"]),
                           "S_star": round(statistics.mean(data["best"]), 2),
                           "mu": round(statistics.mean(data["all"]), 2),
                           "sigma": round(statistics.pstdev(data["all"]), 3)
                           if len(data["all"]) > 1 else 0.0})
    with (target / f"group_panel{suffix}.csv").open("w", newline="",
                                                    encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(group_rows[0]))
        writer.writeheader()
        writer.writerows(group_rows)
    print(f"{len(inst_rows)} instance rows, {len(group_rows)} group rows -> {target}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", choices=sorted(METHODS), default="bseo")
    parser.add_argument("--select", choices=("all", "smoke"), default="all")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--workers", type=int, default=0)
    parser.add_argument("--params-file", help="tuned configuration; omit for "
                                              "the a-priori one")
    parser.add_argument("--report", action="store_true",
                        help="aggregate whatever is on disk and exit")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the plan without running anything")
    parser.add_argument("--budget-scale", type=float, default=1.0,
                        help="multiplies the PT-matched budget. FOR PIPELINE "
                             "TESTING ONLY: anything other than 1.0 makes the "
                             "results incomparable with PT and is recorded in "
                             "every output file.")
    args = parser.parse_args(argv)

    if args.report:
        suffix = "" if args.budget_scale == 1.0 else "_scaled"
        aggregate([m for m in METHODS
                   if out_dir_of(m, suffix).exists()], suffix)
        return 0

    import os
    workers = args.workers or os.cpu_count() or 1
    meta = inventory()
    budget_of = budgets()
    stems = (smoke_selection(meta) if args.select == "smoke" else sorted(meta))
    out_dir = out_dir_of(args.method,
                         ("_smoke" if args.select == "smoke" else "")
                         + ("_scaled" if args.budget_scale != 1.0 else ""))

    total = sum(budget_of[(meta[s][1], meta[s][2], meta[s][3])]
                for s in stems) * args.runs * args.budget_scale
    if args.budget_scale != 1.0:
        print(f"WARNING: budget scaled by {args.budget_scale}; results are NOT "
              f"comparable with PT and are written to {out_dir.name}/")
    print(f"method {args.method} | {len(stems)} instances x {args.runs} runs | "
          f"{workers} workers per run | {total / 3600:.1f} h of budget")
    if args.dry_run:
        return 0

    valid = completed_runs(out_dir) if out_dir.exists() else {}
    done = {(name.rsplit("_r", 1)[0], int(name.rsplit("_r", 1)[1][:-5]))
            for name in valid}
    bind_protocol(out_dir, protocol_manifest(
        ROOT, args.method, [Path(__file__)],
        runs=args.runs, scale=args.budget_scale, select=args.select,
        workers=workers, seed=SEED,
        params_file=Path(args.params_file).name if args.params_file else "a-priori"))
    for run in range(1, args.runs + 1):
        for stem in stems:
            if (stem, run) in done:
                continue
            path, n, m, l, _delta = meta[stem]
            result = execute(args.method, stem, path, budget_of[(n, m, l)],
                             run, workers, args.params_file, out_dir,
                             args.budget_scale)
            print(f"[{args.method} r{run}] {stem}: {result['makespan']} "
                  f"({result['wall_seconds']:.0f}s)", flush=True)
    aggregate([args.method], ("_smoke" if args.select == "smoke" else "")
              + ("_scaled" if args.budget_scale != 1.0 else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
