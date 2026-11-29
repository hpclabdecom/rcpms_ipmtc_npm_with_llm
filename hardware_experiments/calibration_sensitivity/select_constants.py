"""One-factor screen of the design constants of BS-EO, BS-EO+CEM and PR-EO v2.

Six constants per method, two alternative levels each; every level is evaluated on 18
instances of a calibration sample with two runs at 25% of the nominal allowance
(seed 20260805) and adopted only when the mean paired improvement over the incumbent
exceeds the standard deviation of the paired differences. --sample ours uses our
development subsets, --sample pt the PT authors' calibration subsets. Evaluations are
cached, so a sweep can be replayed from its cache without running the solvers.

        python select_constants.py --report                       # adopted levels of the stored
    sweeps
        python select_constants.py --method bseo --sample pt --dry-run
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

def _find_root() -> Path:
    """Return the repository root."""
    p = Path(__file__).resolve().parent
    while p != p.parent:
        if (p / "calmels_pt_brkga_git").is_dir():
            return p
        p = p.parent
    raise SystemExit("repository root (the folder that contains calmels_pt_brkga_git/) not found")


ROOT = _find_root()
sys.path.insert(0, str(ROOT / "opus5x_fable5x" / "rcpms"))
sys.path.insert(0, str(ROOT / "opus5x_fable5x" / "ipmtc"))

CALIB = ROOT / "calibration_instances"
SAMPLE_DIR = {("rcpms", "ours"): CALIB / "rcpms" / "ours", ("rcpms", "pt"): CALIB / "rcpms" / "pt",
              ("ipmtc", "ours"): CALIB / "ipmtc" / "ours", ("ipmtc", "pt"): CALIB / "ipmtc" / "pt"}
SAMPLE_MANIFEST = {("rcpms", "ours"): CALIB / "rcpms" / "manifest_rcpms.csv",
                   ("rcpms", "pt"): CALIB / "rcpms" / "pt" / "manifest_rcpms.csv",
                   ("ipmtc", "ours"): CALIB / "ipmtc" / "manifest_ipmtc.csv",
                   ("ipmtc", "pt"): CALIB / "ipmtc" / "pt" / "manifest_ipmtc.csv"}
PUBLISHED_OUT = {"rcpms": ROOT / "results" / "rcpms" / "fable5" / "full_16w_minipc" / "constant_selection",
                 "ipmtc": ROOT / "results" / "ipmtc" / "opus5" / "full_44w_xeon" / "constant_selection"}
PT_OUT = {"rcpms": ROOT / "results" / "rcpms" / "fable5" / "full_16w_minipc" / "constant_selection_pt",
          "ipmtc": ROOT / "results" / "ipmtc" / "opus5" / "full_44w_xeon" / "constant_selection_pt"}
SMOKE_OUT = ROOT / "results" / "smoke"
PROBLEM = {"bseo": "rcpms", "cem": "rcpms", "preo2": "ipmtc"}
SEED = 20260805

GRIDS: Dict[str, Dict[str, List[float]]] = {
    "bseo": {
        "tau": [1.15, 1.05, 1.35],
        "stall": [18, 10, 30],
        "lpt_noise": [0.25, 0.15, 0.40],
        "restart_incumbent": [0.20, 0.10, 0.32],
        "restart_pool": [0.30, 0.18, 0.42],
        "pool_cap": [24, 12, 40],
    },
    "cem": {
        "beta": [0.70, 0.50, 0.88],
        "rho": [0.01, 0.005, 0.025],
        "elite_cap": [60, 30, 100],
        "model_update_every": [25, 12, 45],
        "tau": [1.15, 1.05, 1.35],
        "stall": [18, 10, 30],
    },
    "preo2": {
        "stall_restart": [40, 22, 60],
        "tau": [1.4, 1.15, 1.7],
        "seed_box": [0.04, 0.02, 0.08],
        "round_box": [0.015, 0.008, 0.030],
        "resplit_period": [6, 3, 10],
        "regret_noise": [0.35, 0.20, 0.55],
    },
}
FLAG = {name: "--" + name.replace("_", "-") for grid in GRIDS.values()
        for name in grid}


def rcpms_sample(sample: str = "ours") -> List[Tuple[str, Path, Tuple[int, int, int]]]:
    """Return the RCPMS calibration sample with the group budgets."""
    from rcpms_final_campaign import budgets
    table = budgets()
    out = []
    with SAMPLE_MANIFEST[("rcpms", sample)].open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            key = (int(row["n"]), int(row["m"]), int(row["l"]))
            out.append((row["stem"], SAMPLE_DIR[("rcpms", sample)] / row["stem"], key))
    return [(s, p, table[k]) for s, p, k in out]


def ipmtc_sample(per_cell: int = 2, sample: str = "ours") -> List[Tuple[str, Path, float]]:
    """Return 18 instances of an IPMTC calibration sample: two per cell of job count and insertion-time
    band.
    """
    from ipmtc_final_campaign import budgets, SMOKE_BANDS
    table = budgets()
    cells: Dict[Tuple[int, str], Dict[Tuple[int, int], List]] = defaultdict(
        lambda: defaultdict(list))
    with SAMPLE_MANIFEST[("ipmtc", sample)].open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            n, m, l, C, d = (int(row[k]) for k in ("n", "m", "l", "C", "delta"))
            band = next(nm for lo, hi, nm in SMOKE_BANDS if lo <= d <= hi)
            digits = "".join(c for c in row["stem"].split("_")[0] if c.isdigit())
            cells[(n, band)][(l, C)].append(
                (int(digits or 0), row["stem"],
                 SAMPLE_DIR[("ipmtc", sample)] / f'{row["stem"]}.PMTC', (n, m, l, C)))
    order = {"low": 0, "mid": 1, "high": 2}
    out: List[Tuple[str, Path, float]] = []
    for key in sorted(cells, key=lambda k: (k[0], order[k[1]])):
        pools = {f: sorted(v) for f, v in cells[key].items()}
        picked = []
        if (30, 10) in pools:
            picked.append(pools[(30, 10)][0])
        for family in sorted(f for f in pools if f != (30, 10)):
            if len(picked) >= per_cell:
                break
            picked.append(pools[family][0])
        for _, stem, path, strat in picked[:per_cell]:
            out.append((stem, path, table[strat]))
    return out


_CACHE: Dict[str, float] = {}
_CACHE_PATH: Optional[Path] = None


def cache_open(method: str, out_dir: Path) -> None:
    """Open the evaluation cache of a method in an output folder."""
    global _CACHE_PATH
    out_dir.mkdir(parents=True, exist_ok=True)
    _CACHE_PATH = out_dir / f"{method}_cache.jsonl"
    _CACHE.clear()
    if _CACHE_PATH.exists():
        with _CACHE_PATH.open(encoding="utf-8") as handle:
            for line in handle:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                _CACHE[row["key"]] = row["value"]
        print(f"  cache: {len(_CACHE)} evaluations reused from "
              f"{_CACHE_PATH.name}", flush=True)


def cache_key(method: str, config: Dict[str, float], stem: str, run: int,
              scale: float) -> str:
    """Key of one evaluation in the cache."""
    payload = json.dumps({"m": method, "c": sorted(config.items()),
                          "i": stem, "r": run, "s": scale}, sort_keys=True)
    return payload


def evaluate(method: str, config: Dict[str, float], sample, runs: int,
             scale: float, workers: int) -> List[float]:
    """Evaluate a configuration on the sample (cached) and return the mean value per instance."""
    ratios: List[float] = []
    for stem, path, budget in sample:
        values = []
        for run in range(1, runs + 1):
            seed = SEED % 100000 + run
            key = cache_key(method, config, stem, run, scale)
            if key in _CACHE:
                values.append(_CACHE[key])
                continue
            if method in ("bseo", "cem"):
                from bseo_par import solve_parallel
                _state, makespan = solve_parallel(str(path), budget * scale,
                                                  seed, workers, method,
                                                  verbose=False,
                                                  config=config or None)
            else:
                from ipmtc_pool import solve_pool
                makespan = solve_pool(path, budget=budget * scale,
                                      run_seed=seed, workers=workers,
                                      config=config or None)["makespan"]
            values.append(float(makespan))
            _CACHE[key] = float(makespan)
            if _CACHE_PATH is not None:
                with _CACHE_PATH.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps({"key": key,
                                             "value": float(makespan)}) + "\n")
        ratios.append(statistics.mean(values))
    return ratios


def require_kernel() -> None:
    """Stop unless the compiled IPMTC kernel is active."""
    import ipmtc_ckernel
    if getattr(ipmtc_ckernel, "diagnose", None) is None:
        return
    status = ipmtc_ckernel.diagnose()
    if "active" not in str(status).lower():
        raise SystemExit(
            f"compiled kernel NOT active: {status}\n"
            "Run  pip install ziglang  then\n"
            '  cd opus5x_fable5x/ipmtc && python -c "import ipmtc_ckernel as k; '
            'print(k.diagnose())"\n'
            "Sweeping without it measures the wrong thing and takes weeks.")
    print(f"  kernel: {status}", flush=True)


def select_sample(method: str, sample: str, smoke: bool):
    """Return the sample of a method."""
    chosen = (rcpms_sample(sample=sample) if method in ("bseo", "cem")
              else ipmtc_sample(sample=sample))
    return chosen[:1] if smoke else chosen


def smoke_grid(method: str) -> Dict[str, List[float]]:
    """Reduced grid for the smoke test."""
    name, levels = next(iter(GRIDS[method].items()))
    return {name: levels[:2]}


def sweep(method: str, runs: int, scale: float, workers: int,
          out_dir: Path, sample_name: str = "ours", smoke: bool = False) -> None:
    """Run the one-factor screen and write the sweep CSV and the selected configuration."""
    grid = smoke_grid(method) if smoke else GRIDS[method]
    sample = select_sample(method, sample_name, smoke)
    if method == "preo2":
        require_kernel()
    incumbent = {name: levels[0] for name, levels in grid.items()}
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_open(method, out_dir)
    rows: List[dict] = []

    print(f"method {method} | {len(sample)} instances | {runs} runs | "
          f"budget x{scale} | incumbent {incumbent}", flush=True)
    base = evaluate(method, {}, sample, runs, scale, workers)
    base_mean = statistics.mean(base)
    print(f"  incumbent mean {base_mean:.2f}", flush=True)

    selected = dict(incumbent)
    for name, levels in grid.items():
        best_name, best_mean = levels[0], base_mean
        for level in levels[1:]:
            config = dict(selected)
            config[name] = level
            started = time.time()
            values = evaluate(method, config, sample, runs, scale, workers)
            mean = statistics.mean(values)
            rel = [100.0 * (v - b) / b for b, v in zip(base, values)]
            sigma = statistics.pstdev(rel) if len(rel) > 1 else 0.0
            improves = -statistics.mean(rel)
            decision = ("adopt" if improves > sigma and mean < best_mean
                        else "keep incumbent")
            rows.append({"method": method, "constant": name, "level": level,
                         "mean": round(mean, 3),
                         "incumbent_mean": round(base_mean, 3),
                         "improvement_pct": round(improves, 4),
                         "paired_sigma_pct": round(sigma, 4),
                         "decision": decision,
                         "seconds": round(time.time() - started, 1)})
            print(f"  {name:20s} {str(level):>8}  mean {mean:9.2f}  "
                  f"delta {improves:+7.3f}%  sigma {sigma:6.3f}%  {decision}",
                  flush=True)
            if decision == "adopt":
                best_name, best_mean = level, mean
        selected[name] = best_name
        if best_name != levels[0]:
            base = evaluate(method, dict(selected), sample, runs, scale, workers)
            base_mean = statistics.mean(base)
            print(f"  baseline updated after adopting {name}={best_name}: "
                  f"{base_mean:.2f}", flush=True)

    with (out_dir / f"{method}_sweep.csv").open("w", newline="",
                                                encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    changed = {k: v for k, v in selected.items() if v != incumbent[k]}
    args = " ".join(f"{FLAG[k]} {v}" for k, v in selected.items())
    (out_dir / f"{method}-selected.args").write_text(args + "\n",
                                                     encoding="utf-8")
    (out_dir / f"{method}-selected.json").write_text(
        json.dumps({"method": method, "sample": len(sample), "sample_set": sample_name,
                    "instances": [stem for stem, _p, _b in sample], "runs": runs,
                    "budget_scale": scale, "seed": SEED,
                    "incumbent": incumbent, "selected": selected,
                    "changed": changed}, indent=1), encoding="utf-8")
    print(f"\nselected: {selected}")
    print("changed from the incumbent:", changed or "nothing")
    if changed:
        print("NOTE: adopting these invalidates any archived campaign of this "
              "method; it has to be re-run.")


def report(out_dirs: Sequence[Path]) -> None:
    """Print the number of adopted levels of the stored sweeps."""
    for path in sorted(p for d in out_dirs for p in Path(d).glob("*_sweep.csv")):
        rows = list(csv.DictReader(path.open(encoding="utf-8")))
        adopted = [r for r in rows if r["decision"] == "adopt"]
        print(f"{path.stem}: {len(rows)} levels tested, {len(adopted)} adopted")
        for r in adopted:
            print(f"   {r['constant']} -> {r['level']} "
                  f"(delta {r['improvement_pct']}, sigma {r['paired_sigma_pct']})")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", choices=sorted(GRIDS), default="bseo")
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--scale", type=float, default=None,
                        help="fraction of the PT-matched budget")
    parser.add_argument("--workers", type=int, default=0)
    parser.add_argument("--sample", choices=("ours", "pt"), default="pt",
                        help="calibration sample: ours = calibration_instances/<problem> (the published "
                             "sweep), pt = calibration_instances/<problem>/pt (the PT authors' sample)")
    parser.add_argument("--smoke", action="store_true",
                        help="1 instance, 1 run, the incumbent and one alternative level of the first "
                             "constant, budget x0.02 unless --scale is given; output in results/smoke/")
    parser.add_argument("--out", type=Path, default=None,
                        help="default for --sample pt: results/<problem>/<llm>/full_*/constant_selection_pt (the "
                             "sweep on the PT authors' sample; its cache replays it without runs); required for --sample ours (the "
                             "published sweep in results/<problem>/<llm>/full_*/constant_selection is "
                             "a record and is not rewritten)")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    problem = PROBLEM[args.method]
    if args.report:
        report([args.out] if args.out else [PUBLISHED_OUT["rcpms"], PUBLISHED_OUT["ipmtc"],
                                            PT_OUT["rcpms"], PT_OUT["ipmtc"]])
        return 0
    if args.scale is None:
        args.scale = 0.02 if args.smoke else 0.25
    if args.smoke:
        args.runs = 1
    if args.out is None:
        if args.smoke:
            args.out = SMOKE_OUT / f"constant_selection_{args.sample}"
        elif args.sample == "pt":
            args.out = PT_OUT[problem]
        else:
            raise SystemExit(f"--sample ours needs --out: the published sweep in {PUBLISHED_OUT[problem]} is a "
                             f"record; copy its {args.method}_cache.jsonl to a new folder to re-derive it")
    import os
    workers = args.workers or os.cpu_count() or 1
    sample = select_sample(args.method, args.sample, args.smoke)
    grid = smoke_grid(args.method) if args.smoke else GRIDS[args.method]
    levels = sum(len(v) - 1 for v in grid.values())
    total = sum(b for _s, _p, b in sample) * args.scale * args.runs * (levels + 1)
    print(f"{args.method}: sample '{args.sample}', {len(sample)} instances, {levels + 1} configurations, "
          f"{args.runs} runs, budget x{args.scale} -> {total / 3600:.1f} h; output {args.out}")
    if args.dry_run:
        return 0
    sweep(args.method, args.runs, args.scale, workers, args.out, args.sample, args.smoke)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
