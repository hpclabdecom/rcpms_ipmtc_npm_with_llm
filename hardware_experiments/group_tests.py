#!/usr/bin/env python3
"""Comparison of our solvers with the values published in the reference studies, by benchmark group.

SSP-NPM-II: S* of PX-EO against Table 6 of Soares and Carvalho (2024), which publishes the mean of the per-instance
best values as integers (results/published_groups/brkga_npm.csv); our group values are rounded to integers before
the comparison, and the study publishes no mean over runs. The sign-flip test enumerates all assignments for the six
SSP-NPM-II groups.

The PT study (Almeida et al., 2025; Tables 5 and 8) publishes, for every group (m, n, l), the mean of the per-instance
best values S*, the mean of all runs mu and the mean time per run, for PT and for BRKGA. Those values, copied in
results/published_groups/pt_{rcpms,ipmtc}_ii.csv, are the reference here: nothing is read from the authors' run logs.
The group is the unit of analysis (36 RCPMS-II groups, 24 IPMTC-II groups).

For every solver and statistic (S*, mu) it reports: the group values; the relative difference 100 (ours - PT) / PT per
group, compared at the two decimals of the publication; its mean over groups with a percentile bootstrap 95 % interval
(10,000 resamples of groups); the counts of groups lower / equal / higher; the Wilcoxon signed-rank test on the relative
differences (Pratt zeros, normal approximation), the exact sign test and a sign-flip permutation test (20,000) of the
mean for RCPMS-II and IPMTC-II; and the same counts against BRKGA. Our group values come from the campaign JSONs,
cached per solver in results/published_groups/ours_<problem>_<solver>.csv.

    python hardware_experiments/group_tests.py                # all solvers (builds the caches on the first call)
    python hardware_experiments/group_tests.py --from-runs    # use raw campaign JSONs and leave the caches unchanged
    python hardware_experiments/group_tests.py --only BS-EO   # one solver
Outputs: results/published_groups/group_values.csv, group_tests.csv, group_tests.md.
"""
from __future__ import annotations

import argparse, csv, re, statistics, sys
from collections import defaultdict
from fractions import Fraction
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from significance_tests import OURS, bootstrap_ci, load_ours, permutation_mean, sign_test, wilcoxon_signed_rank  # noqa: E402

ROOT = HERE.parent
OUT = ROOT / "results" / "published_groups"
GROUP = {"rcpms": re.compile(r"m=(\d+)_n=(\d+)_t=(\d+)"), "ipmtc": re.compile(r"m=(\d+)_n=(\d+)_l=(\d+)")}


def published(problem):
    """Read the published group values of a problem from results/published_groups."""
    with (OUT / f"pt_{problem}_ii.csv").open(encoding="utf-8") as fh:
        return {(int(r["m"]), int(r["n"]), int(r["l"])): {k: float(v) for k, v in r.items() if k not in ("m", "n", "l")}
                for r in csv.DictReader(fh)}


def ours(problem, label, folders, prefix, key, *, cache_name=None, from_runs=False):
    """Collect the per-instance best and mean values of one of our solvers, with a CSV cache."""
    if from_runs:
        return load_ours(folders, prefix, key)
    cache = OUT / (cache_name or f"ours_{problem}_{label.replace(' ', '').replace('+', 'p')}.csv")
    if cache.exists():
        with cache.open(encoding="utf-8") as fh:
            return {r["stem"]: [float(x) for x in r["runs"].split()] for r in csv.DictReader(fh)}
    runs = load_ours(folders, prefix, key)
    with cache.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["stem", "runs"])
        for stem in sorted(runs):
            w.writerow([stem, " ".join(f"{v:g}" for v in runs[stem])])
    return runs


def groups(problem, runs):
    """Aggregate per-instance values into group S* and mu."""
    g = defaultdict(list)
    for stem, v in runs.items():
        g[tuple(map(int, GROUP[problem].search(stem).groups()))].append(v)
    out = {}
    for k, lists in g.items():
        out[k] = dict(instances=len(lists), runs=sum(len(v) for v in lists),
                      best=statistics.mean(min(v) for v in lists),
                      mean=statistics.mean(x for v in lists for x in v))
    return out


def rnd(x, digits=2):
    """Round half up, as tables are usually rounded (Python's round() rounds half to even)."""
    from decimal import Decimal, ROUND_HALF_UP
    return float(Decimal(repr(x)).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP))


def counts(a, b):
    """Count groups lower, equal and higher after rounding to the published precision."""
    a, b = rnd(a, 2), rnd(b, 2)
    return (a < b, a == b, a > b)


def exact_sign_flip_pvalue(differences):
    """Two-sided test on the mean relative difference for a small set of pairs."""
    magnitudes = [abs(difference) for difference in differences if difference]
    observed = abs(sum(differences))
    extreme = 0
    for signs in product((-1, 1), repeat=len(magnitudes)):
        signed_total = sum(sign * magnitude for sign, magnitude in zip(signs, magnitudes))
        extreme += abs(signed_total) >= observed
    return extreme / (2 ** len(magnitudes))


def main(argv=None):
    """Command-line entry point: write group_values.csv, group_tests.csv and group_tests.md."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--from-runs", action="store_true", help="Read campaign JSONs instead of the per-instance caches.")
    args = ap.parse_args(argv)
    values, tests = [], []
    for problem in ("rcpms", "ipmtc"):
        pub = published(problem)
        for label, folders, prefix, key in OURS[(problem, "makespan")]:
            if args.only and label != args.only:
                continue
            g = groups(problem, ours(problem, label, folders, prefix, key, from_runs=args.from_runs))
            if set(g) != set(pub):
                raise SystemExit(f"{problem} {label}: groups differ from the publication: {sorted(set(g) ^ set(pub))[:4]}")
            for k in sorted(pub):
                values.append(dict(problem=problem, solver=label, m=k[0], n=k[1], l=k[2], **{x: round(y, 4) if isinstance(y, float) else y for x, y in g[k].items()},
                                   pt_best=pub[k]["pt_best"], pt_mean=pub[k]["pt_mean"],
                                   brkga_best=pub[k]["brkga_best"], brkga_mean=pub[k]["brkga_mean"]))
            for stat, ref in (("best", "pt_best"), ("mean", "pt_mean")):
                keys = sorted(pub)
                rel = [100 * (g[k][stat] - pub[k][ref]) / pub[k][ref] for k in keys]
                rel2 = [100 * (rnd(g[k][stat], 2) - pub[k][ref]) / pub[k][ref] for k in keys]
                lo, hi = bootstrap_ci(rel2)
                p_w, p_wl, _ = wilcoxon_signed_rank(rel2)
                p_s, p_sl, pos, neg = sign_test(rel2)
                _, p_pl, p_p = permutation_mean(rel2, 20000)
                c = [counts(g[k][stat], pub[k][ref]) for k in keys]
                cb = [counts(g[k][stat], pub[k]["brkga_" + stat]) for k in keys]
                tests.append(dict(problem=problem, solver=label, statistic="S*" if stat == "best" else "mu", groups=len(keys),
                                  mean_rel_pct=round(statistics.mean(rel2), 4), ci_low=round(lo, 4), ci_high=round(hi, 4),
                                  median_rel_pct=round(statistics.median(rel2), 4), min_rel_pct=round(min(rel2), 3), max_rel_pct=round(max(rel2), 3),
                                  lower=sum(x[0] for x in c), equal=sum(x[1] for x in c), higher=sum(x[2] for x in c),
                                  p_wilcoxon=p_w, p_sign=p_s, p_permutation=p_p,
                                  vs_brkga_lower=sum(x[0] for x in cb), vs_brkga_equal=sum(x[1] for x in cb), vs_brkga_higher=sum(x[2] for x in cb)))
                t = tests[-1]
                print(f"{problem:5s} {label:10s} {t['statistic']:2s}: mean {t['mean_rel_pct']:+.3f} % [{t['ci_low']:+.3f}, {t['ci_high']:+.3f}] "
                      f"median {t['median_rel_pct']:+.3f}; groups lower/equal/higher {t['lower']}/{t['equal']}/{t['higher']}; "
                      f"p Wilcoxon {p_w:.2g}, sign {p_s:.2g}, perm {p_p:.2g}; vs BRKGA {t['vs_brkga_lower']}/{t['vs_brkga_equal']}/{t['vs_brkga_higher']}", flush=True)
    # SSP-NPM-II against BRKGA+VND (Soares and Carvalho, 2024, Table 6): S* only, published as integers
    with (OUT / "brkga_npm.csv").open(encoding="utf-8") as fh:
        brk = {(int(r["m"]), int(r["n"]), int(r["l"])): r for r in csv.DictReader(fh) if r["set"] == "II"}
    for obj, col in (("makespan", "brkgacmax_cmax"), ("tft", "brkgatft_tft")):
        if args.only and args.only != "PX-EO":
            break
        label, folders, prefix, key = OURS[("npm", obj)][0]
        cache_name = f"ours_npm_{'fmax' if obj == 'makespan' else 'tft'}_PX-EO.csv"
        runs = ours("npm", label, folders, prefix, key, cache_name=cache_name, from_runs=args.from_runs)
        g = defaultdict(list)
        for stem, v in runs.items():
            g[tuple(map(int, re.search(r"m=(\d+)_j=(\d+)_t=(\d+)", stem).groups()))].append(min(v))
        keys = sorted(brk)
        ours_g = {k: statistics.mean(g[k]) for k in keys}
        published_values = {k: int(brk[k][col]) for k in keys}
        exact_rel = [
            Fraction(100 * (int(rnd(ours_g[k], 0)) - published_values[k]), published_values[k])
            for k in keys
        ]
        rel = [float(difference) for difference in exact_rel]
        lo, hi = bootstrap_ci(rel)
        p_w, _, _ = wilcoxon_signed_rank(rel)
        p_s, _, _, _ = sign_test(rel)
        p_p = exact_sign_flip_pvalue(exact_rel)
        c = [counts(rnd(ours_g[k], 0), float(brk[k][col])) for k in keys]
        for k in keys:
            values.append(dict(problem="npm", solver="PX-EO " + obj, m=k[0], n=k[1], l=k[2], instances=len(g[k]), runs=10 * len(g[k]),
                               best=round(ours_g[k], 4), mean="", pt_best="", pt_mean="", brkga_best=brk[k][col], brkga_mean=""))
        tests.append(dict(problem="npm", solver="PX-EO", statistic="S* " + obj, groups=len(keys), mean_rel_pct=round(statistics.mean(rel), 4),
                          ci_low=round(lo, 4), ci_high=round(hi, 4), median_rel_pct=round(statistics.median(rel), 4),
                          min_rel_pct=round(min(rel), 3), max_rel_pct=round(max(rel), 3), lower=sum(x[0] for x in c), equal=sum(x[1] for x in c),
                          higher=sum(x[2] for x in c), p_wilcoxon=p_w, p_sign=p_s, p_permutation=p_p, vs_brkga_lower="", vs_brkga_equal="", vs_brkga_higher=""))
        t = tests[-1]
        print(f"npm   PX-EO {obj:8s} S*: groups {' '.join(f'{rnd(ours_g[k], 0):g}/{brk[k][col]}' for k in keys)}; mean {t['mean_rel_pct']:+.3f} % "
              f"[{lo:+.3f}, {hi:+.3f}]; lower/equal/higher {t['lower']}/{t['equal']}/{t['higher']}; p Wilcoxon {p_w:.3g}, sign {p_s:.3g}, perm {p_p:.3g}")
    if args.only:
        return 0
    for name, rows in (("group_values.csv", values), ("group_tests.csv", tests)):
        with (OUT / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    with (OUT / "group_tests.md").open("w", encoding="utf-8") as fh:
        fh.write("| problem | solver | stat | groups | mean rel. % [95 % CI] | lower/equal/higher | p Wilcoxon | p sign | vs BRKGA l/e/h |\n|---|---|---|---|---|---|---|---|---|\n")
        for t in tests:
            fh.write(f"| {t['problem']} | {t['solver']} | {t['statistic']} | {t['groups']} | {t['mean_rel_pct']:+.3f} [{t['ci_low']:+.3f}, {t['ci_high']:+.3f}] | "
                     f"{t['lower']}/{t['equal']}/{t['higher']} | {t['p_wilcoxon']:.2g} | {t['p_sign']:.2g} | {t['vs_brkga_lower']}/{t['vs_brkga_equal']}/{t['vs_brkga_higher']} |\n")
    print("wrote", OUT / "group_tests.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
