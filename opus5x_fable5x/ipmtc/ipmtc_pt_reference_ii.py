"""Nominal budgets of IPMTC-II from the PT execution logs.

Scans the published PT executions (calmels_pt_brkga_git/PT-FMS/IPMTC/result/exec_*_N),
reads the elapsed time and makespan of every run and writes
reference/pt_budgets_ipmtc_ii.csv: per instance, the mean of its recorded times
rounded to three decimals; per (n, m, l, C) class, the mean of those values rounded
again. This is the campaign budget.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent.parent
RESULT_DIR = ROOT / "calmels_pt_brkga_git" / "PT-FMS" / "IPMTC" / "result"
INSTANCE_ROOT = ROOT / "calmels_pt_brkga_git" / "PT-FMS" / "IPMTC" / "instance" / "ipmtc-ii"
OUT_DIR = Path(__file__).resolve().parent / "reference"

STEM = re.compile(r"PT_(instanceLarge\d+_m=(\d+)_n=(\d+)_l=(\d+)_c=(\d+)_s=\d+)\.txt")
BEST = re.compile(r"Melhor Solu.{1,3}o\s*:\s*(\d+)")
ELAPSED = re.compile(r"Elapsed time was:\s*([\d.]+)")


def instance_index() -> Dict[str, Tuple[int, int, int, int]]:
    """Map each instance stem to its (n, m, l, C)."""
    index: Dict[str, Tuple[int, int, int, int]] = {}
    for path in INSTANCE_ROOT.glob("*/*.PMTC"):
        with path.open(encoding="utf-8") as handle:
            head = handle.readline().split()
        index[path.stem] = (int(head[1]), int(head[0]), int(head[2]), int(head[3]))
    return index


CACHE = OUT_DIR / ".pt_cache_ipmtc_ii"


def scan_directory(directory: Path) -> Dict[str, List[float]]:
    """Read the makespans and elapsed times of one PT execution directory, with a JSON cache."""
    CACHE.mkdir(parents=True, exist_ok=True)
    cached = CACHE / f"{directory.name}.json"
    if cached.exists():
        return json.loads(cached.read_text(encoding="utf-8"))
    found: Dict[str, List[float]] = {}
    for path in directory.glob("PT_instanceLarge*.txt"):
        match = STEM.match(path.name)
        if not match:
            continue
        best = elapsed = None
        with path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if best is None:
                    hit = BEST.search(line)
                    if hit:
                        best = int(hit.group(1))
                        continue
                if elapsed is None:
                    hit = ELAPSED.search(line)
                    if hit:
                        elapsed = float(hit.group(1))
                if best is not None and elapsed is not None:
                    break
        if best is not None:
            found[match.group(1)] = [best, elapsed if elapsed is not None else -1.0]
    cached.write_text(json.dumps(found), encoding="utf-8")
    return found


def collect(limit: int = 0) -> Tuple[Dict[str, List[int]], Dict[str, List[float]], int]:
    """Collect the values and times of all PT executions per instance."""
    values: Dict[str, List[int]] = defaultdict(list)
    times: Dict[str, List[float]] = defaultdict(list)
    directories = sorted(RESULT_DIR.glob("exec_*_N"))
    pending = [d for d in directories if not (CACHE / f"{d.name}.json").exists()]
    if limit:
        for d in pending[:limit]:
            scan_directory(d)
        pending = [d for d in directories if not (CACHE / f"{d.name}.json").exists()]
    for directory in directories:
        cached = CACHE / f"{directory.name}.json"
        if not cached.exists():
            continue
        for stem, (best, elapsed) in json.loads(
                cached.read_text(encoding="utf-8")).items():
            values[stem].append(int(best))
            if elapsed >= 0:
                times[stem].append(float(elapsed))
    return values, times, len(pending)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command-line entry point: write the budget and reference tables."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan", type=int, default=2,
                        help="directories to scan per invocation (cached)")
    parser.add_argument("--time-unit", choices=("auto", "ms", "s"), default="auto",
                        help="unit of the 'Elapsed time was' field")
    args = parser.parse_args(argv)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    index = instance_index()
    values, times, pending = collect(args.scan)
    if pending:
        print(f"{pending} result directories still unscanned; "
              f"rerun to continue (results are cached)")
        return 1
    covered = [s for s in index if s in values]
    print(f"instances on disk: {len(index)}   with PT results: {len(covered)}")
    missing = sorted(set(index) - set(values))
    if missing:
        print(f"  without PT results: {len(missing)} (e.g. {missing[:3]})")

    sample = [t for s in covered if index[s][0] == 200 for t in times.get(s, [])]
    unit = args.time_unit
    if unit == "auto":
        unit = "ms" if sample and statistics.mean(sample) > 5000 else "s"
    scale = 1e-3 if unit == "ms" else 1.0
    if sample:
        print(f"  elapsed-time field read as {unit}; 200-job mean = "
              f"{statistics.mean(sample) * scale:.1f} s")

    rows = []
    for stem in sorted(covered):
        n, m, l, C = index[stem]
        series = values[stem]
        elapsed = [t * scale for t in times.get(stem, [])]
        rows.append({"instance": stem, "n": n, "m": m, "l": l, "C": C,
                     "runs": len(series), "pt_best": min(series),
                     "pt_mean": round(statistics.mean(series), 4),
                     "pt_worst": max(series),
                     "pt_time_mean": round(statistics.mean(elapsed), 3)
                     if elapsed else ""})
    out = OUT_DIR / "pt_reference_ipmtc_ii.csv"
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {out} ({len(rows)} instances)")

    strata: Dict[Tuple[int, int, int, int], List[float]] = defaultdict(list)
    counts: Dict[Tuple[int, int, int, int], int] = defaultdict(int)
    for row in rows:
        key = (row["n"], row["m"], row["l"], row["C"])
        counts[key] += 1
        if row["pt_time_mean"] != "":
            strata[key].append(float(row["pt_time_mean"]))
    budget_rows = []
    total = 0.0
    print("\n    n    m    l    C | instances | PT mean time (s) | 10 runs (h)")
    for key in sorted(counts):
        seconds = statistics.mean(strata[key]) if strata.get(key) else float("nan")
        hours = counts[key] * 10 * seconds / 3600
        total += hours
        budget_rows.append({"n": key[0], "m": key[1], "l": key[2], "C": key[3],
                            "instances": counts[key],
                            "budget_seconds": round(seconds, 3)})
        print("  %4d %4d %4d %4d | %9d | %16.2f | %10.1f"
              % (*key, counts[key], seconds, hours))
    out = OUT_DIR / "pt_budgets_ipmtc_ii.csv"
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(budget_rows[0].keys()))
        writer.writeheader()
        writer.writerows(budget_rows)
    print(f"\nwrote {out} ({len(budget_rows)} strata)")
    print(f"FULL CAMPAIGN at 10 runs per instance: {total:.0f} h "
          f"= {total / 24:.1f} days of wall clock")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
