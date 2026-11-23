#!/usr/bin/env python3
"""Did the 10 % development sample buy an advantage? Compare, for every method, its result against the published runs
of the reference method (PT for RCPMS and IPMTC, BRKGA+VND for SSP-NPM-II) on the instances of its own development
sample (calibration_instances/<problem>/ours, held out from nothing: they are part of the benchmark) with its result on
the other 90 % of the benchmark, which the method never saw during development. A method tuned to its sample would show
a larger advantage on it. Input: the per-instance tables of significance_tests.py
(results/significance/published/<problem>_<objective>_<method>_vs_<reference>-published.csv, columns rel_best and
rel_mean = relative difference method - reference, negative = method better). Output: one row per table with the
mean relative difference on the development instances and on the held-out ones, their difference with a 95 % bootstrap
confidence interval (10 000 resamples of each group), a two-sided Mann-Whitney p-value, and the counts better / equal
/ worse in best values. Writes results/sensitivity_development_vs_heldout.csv and prints the table as Markdown."""
from __future__ import annotations

import csv
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
from significance_tests import mann_whitney  # noqa: E402

SAMPLES = {"rcpms": ROOT / "calibration_instances" / "rcpms" / "ours",
           "ipmtc": ROOT / "calibration_instances" / "ipmtc" / "ours",
           "npm": ROOT / "calibration_instances" / "npm" / "ssp-npm-set-ii" / "ours"}
TABLES = ROOT / "results" / "significance" / "published"
OUT = ROOT / "results" / "sensitivity_development_vs_heldout.csv"
REPS, SEED = 10000, 20260805


def development(problem: str) -> set:
    folder = SAMPLES[problem]
    stems = {p.stem for p in folder.iterdir() if p.is_file() and p.suffix.lower() != ".csv" and p.suffix.lower() != ".md"}
    manifest = next(folder.glob("manifest*.csv"), None)
    if manifest is not None:
        with manifest.open(encoding="utf-8") as h:
            stems |= {r["stem"] for r in csv.DictReader(h)}
    return stems


def mean(xs):
    return sum(xs) / len(xs)


def boot_diff(a, b):
    rng = random.Random(SEED)
    ds = sorted(mean([rng.choice(a) for _ in a]) - mean([rng.choice(b) for _ in b]) for _ in range(REPS))
    return ds[int(0.025 * REPS)], ds[int(0.975 * REPS) - 1]


def main() -> int:
    rows = []
    for path in sorted(TABLES.glob("*_vs_*-published.csv")):
        problem, objective, method = path.name.split("_")[0], path.name.split("_")[1], path.name.split("_", 2)[2].split("_vs_")[0]
        dev = development(problem)
        with path.open(encoding="utf-8") as h:
            table = list(csv.DictReader(h))
        A = [r for r in table if r["instance"] in dev]
        B = [r for r in table if r["instance"] not in dev]
        if not A or not B:
            continue
        for col in ("rel_best", "rel_mean"):
            a = [100.0 * float(r[col]) for r in A]
            b = [100.0 * float(r[col]) for r in B]
            lo, hi = boot_diff(a, b)
            p, _ = mann_whitney(a, b)
            rows.append(dict(problem=problem, objective=objective, method=method, statistic=col,
                             n_dev=len(a), n_heldout=len(b), mean_dev_pct=round(mean(a), 3),
                             mean_heldout_pct=round(mean(b), 3), diff_pct=round(mean(a) - mean(b), 3),
                             ci95_low=round(lo, 3), ci95_high=round(hi, 3), mw_p=round(p, 4),
                             dev_better_equal_worse="/".join(str(sum(1 for r in A if f(float(r["rel_best"])))) for f in
                                                           (lambda x: x < 0, lambda x: x == 0, lambda x: x > 0)),
                             heldout_better_equal_worse="/".join(str(sum(1 for r in B if f(float(r["rel_best"])))) for f in
                                                               (lambda x: x < 0, lambda x: x == 0, lambda x: x > 0))))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print("| problem | objective | method | statistic | development (n) | held-out (n) | difference, 95 % CI | MW p | L/E/H dev | L/E/H held-out |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['problem']} | {r['objective']} | {r['method']} | {r['statistic']} | {r['mean_dev_pct']:+.3f} ({r['n_dev']}) | "
              f"{r['mean_heldout_pct']:+.3f} ({r['n_heldout']}) | {r['diff_pct']:+.3f} [{r['ci95_low']:+.3f}, {r['ci95_high']:+.3f}] | "
              f"{r['mw_p']:.3f} | {r['dev_better_equal_worse']} | {r['heldout_better_equal_worse']} |")
    print(f"\nwritten: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
