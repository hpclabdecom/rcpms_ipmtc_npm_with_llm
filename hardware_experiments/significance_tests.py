#!/usr/bin/env python3
"""Significance tests of our solvers against the reference method of each problem, per instance, over the full benchmarks.

Standard library only (no scipy). Data: the campaign JSONs of our solvers in results/ and the runs of the reference
method. RCPMS and IPMTC: the PT runs, either the published logs in calmels_pt_git/PT-FMS (default, --reference
published) or the PT re-run on our hardware over the evaluation sample (--reference here, folders
results/<problem>/pt/evaluation_instances_<machine>/). SSP-NPM-II: the published runs of BRKGA+VND
(results/npm/brkga_published_runs.csv; --reference published only).

    python hardware_experiments/significance_tests.py                      # all problems, published PT reference
    python hardware_experiments/significance_tests.py --problem ipmtc      # one problem
    python hardware_experiments/significance_tests.py --reference here     # PT re-run on our machines (evaluation sample)

For every comparison (solver vs reference method, objective) it computes, with instances as the unit of analysis:
  * per instance: best and mean over the available runs of each method, relative differences, and a two-sided
    Mann-Whitney U test between the two sets of runs (normal approximation with tie correction and continuity
    correction; exact enough for 10 vs 10), Holm-corrected within the comparison;
  * across instances: paired Wilcoxon signed-rank tests on the per-instance best and mean values (zeros handled by
    Pratt's method, tie-corrected normal approximation, two-sided and one-sided 'ours lower'), the exact sign test
    (ties dropped), a paired sign-flip permutation test on the mean relative difference (20,000 permutations,
    fixed seed) and a percentile bootstrap 95 % confidence interval of that mean (10,000 resamples of instances,
    fixed seed);
  * counts of instances with lower / equal / higher best and mean, and of instances individually significant.
Outputs: results/significance/<problem>_<objective>_<solver>_vs_<reference>.csv (one row per instance),
results/significance/summary.csv and results/significance/summary.md (one row per comparison, sentence-ready).
PT runs parsed from the logs are cached in results/significance/pt_<reference>_<problem>_<objective>.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "pt_reference"))
from pt_common import DEFAULT_MACHINE, PT_FMS, ROOT, RUN_RE, parse_log, published_log  # noqa: E402

R = ROOT / "results"
OUT_DEFAULT = R / "significance"

# our campaigns: (problem, objective) -> list of (solver label, folders, filename prefix, json key)
OURS = {
    ("rcpms", "makespan"): [
        ("BS-EO", [R / "rcpms/fable5/full_16w_minipc/rcpms_10runs"], "bseo_", "makespan"),
        ("BS-EO+CEM", [R / "rcpms/fable5/full_16w_minipc/rcpms_10runs_cem"], "cem_", "makespan"),
        ("CE-BCF", [R / "rcpms/gpt5_5/cebcf"], "", "makespan"),
        ("PA+VND", [R / "rcpms/gemini3_1/pavnd"], "", "makespan"),
        ("PT-AC", [R / "rcpms/opus4_6/grasppt"], "", "makespan"),
    ],
    ("ipmtc", "makespan"): [
        ("PR-EO v2", [R / "ipmtc/opus5/full_44w_xeon/ipmtc_10runs", R / "ipmtc/opus5/full_44w_xeon/ipmtc_10runs_200jobs"],
         "", "makespan"),
    ],
    ("npm", "makespan"): [("PX-EO", [R / "npm/ssp-npm-set-ii/full_16w_minipc/makespan"], "px-eo6_", "value")],
    ("npm", "tft"): [("PX-EO", [R / "npm/ssp-npm-set-ii/full_16w_minipc/tft"], "px-eo6_", "value")],
}
# extra paired comparisons between our own solvers (label A vs label B), same data
OURS_PAIRS = {("rcpms", "makespan"): [("BS-EO+CEM", "BS-EO")]}

PT_HERE = {
    "rcpms": R / "rcpms" / "pt",
    "ipmtc": R / "ipmtc" / "pt",
}
# SSP-NPM-II: the reference method is BRKGA+VND, through its published runs (set, objective, instance, run, value)
BRKGA_RUNS = R / "npm" / "brkga_published_runs.csv"
BRKGA_OBJECTIVE = {"makespan": "fmax", "tft": "tft"}
REFERENCE_LABEL = {"rcpms": "PT", "ipmtc": "PT", "npm": "BRKGA-VND"}
JSON_RE = re.compile(r"^(?P<stem>.+)_r(?P<run>\d+)\.json$")


# ----------------------------------------------------------------------------------------------- data loading
def load_ours(folders, prefix: str, key: str):
    """{stem: [values]} from the campaign JSONs; the run number comes from the file name."""
    runs = defaultdict(dict)
    for folder in folders:
        if not folder.is_dir():
            continue
        for path in folder.glob("*.json"):
            name = path.name
            if prefix and not name.startswith(prefix):
                continue
            m = JSON_RE.match(name[len(prefix):] if prefix else name)
            if not m:
                continue
            stem, run = m.group("stem"), int(m.group("run"))
            if run in runs[stem]:
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            value = data.get(key)
            if value is None:
                continue
            runs[stem][run] = float(value)
    return {stem: [v for _, v in sorted(d.items())] for stem, d in runs.items()}


def load_brkga(objective: str, stems):
    """{stem: [values]} of the published BRKGA+VND runs on SSP-NPM-II."""
    table, wanted = defaultdict(dict), set(stems)
    with BRKGA_RUNS.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["set"] == "II" and row["objective"] == BRKGA_OBJECTIVE[objective] and row["instance"] in wanted:
                table[row["instance"]][int(row["run"])] = float(row["value"])
    return {stem: [v for _, v in sorted(d.items())] for stem, d in table.items()}


def load_pt(problem: str, objective: str, stems, reference: str, cache_dir: Path, refresh: bool):
    """{stem: [values]} of the PT runs, parsed from the logs and cached as CSV."""
    cache = cache_dir / f"pt_{reference}_{problem}_{objective}.csv"
    table = defaultdict(dict)
    if cache.is_file() and not refresh:
        with cache.open(encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                table[row["stem"]][int(row["run"])] = float(row["value"])
    missing = [s for s in stems if s not in table]
    if missing:
        if reference == "published":
            for stem in missing:
                for k in range(1, 11):
                    log = parse_log(published_log(problem, objective, stem, k))
                    if log is not None:
                        table[stem][k] = float(log["value"])
        else:
            folder = PT_HERE[problem] / f"evaluation_instances_{DEFAULT_MACHINE[problem]}" / objective
            for path in folder.glob("PT_*_r*.txt") if folder.is_dir() else []:
                m = RUN_RE.match(path.name)
                if not m or m.group("stem") not in set(missing):
                    continue
                log = parse_log(path)
                if log is not None:
                    table[m.group("stem")][int(m.group("run"))] = float(log["value"])
        cache_dir.mkdir(parents=True, exist_ok=True)
        with cache.open("w", newline="", encoding="utf-8") as handle:
            w = csv.writer(handle)
            w.writerow(["stem", "run", "value"])
            for stem in sorted(table):
                for run in sorted(table[stem]):
                    w.writerow([stem, run, table[stem][run]])
    return {stem: [v for _, v in sorted(d.items())] for stem, d in table.items() if d}


# ----------------------------------------------------------------------------------------------- statistics
def _phi(z: float) -> float:
    return 0.5 * math.erfc(-z / math.sqrt(2.0))


def midranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    ties = []
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        r = (i + j + 2) / 2.0
        for k in range(i, j + 1):
            ranks[order[k]] = r
        if j > i:
            ties.append(j - i + 1)
        i = j + 1
    return ranks, ties


def mann_whitney(a, b):
    """Two-sided p-value (normal approximation, tie and continuity corrected) and the direction of a vs b."""
    n1, n2 = len(a), len(b)
    if n1 == 0 or n2 == 0:
        return float("nan"), ""
    ranks, ties = midranks(list(a) + list(b))
    r1 = sum(ranks[:n1])
    u1 = r1 - n1 * (n1 + 1) / 2.0
    mu = n1 * n2 / 2.0
    n = n1 + n2
    tie_term = sum(t ** 3 - t for t in ties) / (n * (n - 1)) if n > 1 else 0.0
    var = n1 * n2 / 12.0 * ((n + 1) - tie_term)
    if var <= 0:
        return 1.0, "equal"
    z = (u1 - mu - (0.5 if u1 > mu else -0.5 if u1 < mu else 0.0)) / math.sqrt(var)
    p = 2 * (1 - _phi(abs(z)))
    direction = "lower" if u1 < mu else "higher" if u1 > mu else "equal"
    return min(1.0, p), direction


def wilcoxon_signed_rank(diffs):
    """Pratt zeros, tie-corrected normal approximation. Returns (p two-sided, p one-sided 'negative', n_nonzero)."""
    d = [x for x in diffs if not math.isnan(x)]
    n = len(d)
    nz = [x for x in d if x != 0]
    if not nz:
        return 1.0, 1.0, 0
    ranks, _ = midranks([abs(x) for x in d])      # zeros included in the ranking (Pratt), then discarded
    _, ties = midranks([abs(x) for x in nz])      # tie groups among the non-zero differences only
    n0 = n - len(nz)
    w_plus = sum(r for x, r in zip(d, ranks) if x > 0)
    # Under H0 each non-zero difference carries its rank with probability 1/2:
    # E[W+] = (sum of non-zero ranks) / 2, Var[W+] = (sum of squared non-zero ranks) / 4 - tie correction.
    mean = (n * (n + 1) / 2.0 - n0 * (n0 + 1) / 2.0) / 2.0
    var = (n * (n + 1) * (2 * n + 1) - n0 * (n0 + 1) * (2 * n0 + 1)) / 24.0
    var -= sum(t ** 3 - t for t in ties if t) / 48.0
    if var <= 0:
        return 1.0, 1.0, len(nz)
    sd = math.sqrt(var)
    z_two = (abs(w_plus - mean) - 0.5) / sd
    p_two = min(1.0, 2 * (1 - _phi(max(0.0, z_two))))
    z_less = (w_plus - mean + 0.5) / sd            # alternative: differences tend to be negative (ours lower)
    p_less = min(1.0, _phi(z_less))
    return p_two, p_less, len(nz)


def sign_test(diffs):
    """Exact binomial sign test, ties dropped. Returns (p two-sided, p one-sided 'negative', n_pos, n_neg)."""
    pos = sum(1 for x in diffs if x > 0)
    neg = sum(1 for x in diffs if x < 0)
    n = pos + neg
    if n == 0:
        return 1.0, 1.0, 0, 0
    def cdf(k):                        # exact, integer arithmetic (2.0 ** n overflows a float for n > 1023)
        num = sum(math.comb(n, i) for i in range(0, k + 1))
        try:
            return num / (1 << n)
        except OverflowError:          # ratio below the smallest float
            return 0.0
    p_less = cdf(pos)                      # few positives = ours lower
    p_two = min(1.0, 2 * min(cdf(pos), cdf(neg)))
    return p_two, p_less, pos, neg


def bootstrap_ci(diffs, n_boot: int = 10000, seed: int = 20261023, level: float = 0.95):
    """Percentile bootstrap interval of the mean of diffs, resampling instances. Returns (lo, hi)."""
    d = [x for x in diffs if not math.isnan(x)]
    n = len(d)
    if n == 0:
        return float("nan"), float("nan")
    rng = random.Random(seed)
    means = sorted(sum(d[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    lo = means[int((1 - level) / 2 * n_boot)]
    hi = means[min(n_boot - 1, int((1 + level) / 2 * n_boot) - 1)]
    return lo, hi


def permutation_mean(diffs, n_perm: int, seed: int = 20261018):
    """Paired sign-flip permutation test on the mean of diffs. Returns (observed mean, p one-sided 'negative', p two-sided)."""
    d = [x for x in diffs if not math.isnan(x)]
    if not d:
        return float("nan"), 1.0, 1.0
    obs = statistics.mean(d)
    rng = random.Random(seed)
    le, ge_abs = 0, 0
    n = len(d)
    for _ in range(n_perm):
        s = sum(x if rng.random() < 0.5 else -x for x in d) / n
        le += s <= obs
        ge_abs += abs(s) >= abs(obs)
    return obs, (le + 1) / (n_perm + 1), (ge_abs + 1) / (n_perm + 1)


def holm(pvalues):
    """Holm step-down adjusted p-values (same order as the input; NaN stays NaN)."""
    idx = [i for i, p in enumerate(pvalues) if not math.isnan(p)]
    m = len(idx)
    order = sorted(idx, key=lambda i: pvalues[i])
    adjusted = [float("nan")] * len(pvalues)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, (m - rank) * pvalues[i])
        adjusted[i] = min(1.0, running)
    return adjusted


# ----------------------------------------------------------------------------------------------- comparison
def compare(label_a, runs_a, label_b, runs_b, problem, objective, out_dir: Path, alpha: float, n_perm: int):
    stems = sorted(set(runs_a) & set(runs_b))
    rows = []
    for stem in stems:
        a, b = runs_a[stem], runs_b[stem]
        ba, bb, ma, mb = min(a), min(b), statistics.mean(a), statistics.mean(b)
        p_mw, direction = mann_whitney(a, b)
        rows.append(dict(instance=stem, runs_a=len(a), runs_b=len(b), best_a=ba, best_b=bb, mean_a=round(ma, 4),
                         mean_b=round(mb, 4), rel_best=(ba - bb) / bb if bb else float("nan"),
                         rel_mean=(ma - mb) / mb if mb else float("nan"), mw_p=p_mw, mw_direction=direction))
    adj = holm([r["mw_p"] for r in rows])
    for r, p in zip(rows, adj):
        r["mw_p_holm"] = p
        r["mw_significant"] = (not math.isnan(p)) and p < alpha
    tag = f"{problem}_{objective}_{label_a}_vs_{label_b}".replace(" ", "").replace("/", "-").replace("+", "p")
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / f"{tag}.csv").open("w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=list(rows[0].keys()) if rows else ["instance"])
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})
    if not rows:
        return dict(problem=problem, objective=objective, a=label_a, b=label_b, n=0)

    d_best = [r["best_a"] - r["best_b"] for r in rows]
    d_mean = [r["mean_a"] - r["mean_b"] for r in rows]
    rel_best = [r["rel_best"] for r in rows]
    rel_mean = [r["rel_mean"] for r in rows]
    wb2, wb1, nzb = wilcoxon_signed_rank(d_best)
    wm2, wm1, nzm = wilcoxon_signed_rank(d_mean)
    sb2, sb1, pos_b, neg_b = sign_test(d_best)
    sm2, sm1, pos_m, neg_m = sign_test(d_mean)
    ob, pb1, pb2 = permutation_mean(rel_best, n_perm)
    om, pm1, pm2 = permutation_mean(rel_mean, n_perm)
    cb_lo, cb_hi = bootstrap_ci(rel_best)
    cm_lo, cm_hi = bootstrap_ci(rel_mean)
    sig_lower = sum(1 for r in rows if r["mw_significant"] and r["mw_direction"] == "lower")
    sig_higher = sum(1 for r in rows if r["mw_significant"] and r["mw_direction"] == "higher")
    return dict(
        problem=problem, objective=objective, a=label_a, b=label_b, n=len(rows),
        runs_a_full=sum(1 for r in rows if r["runs_a"] >= 10), runs_b_full=sum(1 for r in rows if r["runs_b"] >= 10),
        best_lower=neg_b, best_equal=len(rows) - pos_b - neg_b, best_higher=pos_b,
        mean_lower=neg_m, mean_equal=len(rows) - pos_m - neg_m, mean_higher=pos_m,
        rel_best_mean_pct=100 * ob, rel_best_median_pct=100 * statistics.median(rel_best),
        rel_mean_mean_pct=100 * om, rel_mean_median_pct=100 * statistics.median(rel_mean),
        boot_best_lo_pct=100 * cb_lo, boot_best_hi_pct=100 * cb_hi, boot_mean_lo_pct=100 * cm_lo, boot_mean_hi_pct=100 * cm_hi,
        wilcoxon_best_p2=wb2, wilcoxon_best_p_lower=wb1, wilcoxon_best_nonzero=nzb,
        wilcoxon_mean_p2=wm2, wilcoxon_mean_p_lower=wm1, wilcoxon_mean_nonzero=nzm,
        sign_best_p2=sb2, sign_best_p_lower=sb1, sign_mean_p2=sm2, sign_mean_p_lower=sm1,
        perm_best_p_lower=pb1, perm_best_p2=pb2, perm_mean_p_lower=pm1, perm_mean_p2=pm2,
        mw_sig_lower=sig_lower, mw_sig_higher=sig_higher, alpha=alpha, file=f"{tag}.csv")


def fmt_p(p):
    if p is None or (isinstance(p, float) and math.isnan(p)):
        return "n/a"
    return "< 0.001" if p < 0.001 else f"{p:.3f}"


def sentence(s: dict) -> str:
    if s["n"] == 0:
        return f"{s['problem']}/{s['objective']}: {s['a']} vs {s['b']}: no common instances yet."
    return (f"{s['problem']}/{s['objective']}, {s['a']} vs {s['b']} ({s['n']} instances; "
            f"{s['runs_a_full']}/{s['runs_b_full']} with ten runs of each method): "
            f"best values lower/equal/higher on {s['best_lower']}/{s['best_equal']}/{s['best_higher']} instances, "
            f"mean relative difference {s['rel_best_mean_pct']:+.3f} % (95 % bootstrap interval "
            f"[{s['boot_best_lo_pct']:+.3f}, {s['boot_best_hi_pct']:+.3f}] %; median {s['rel_best_median_pct']:+.3f} %), "
            f"Wilcoxon signed-rank p = {fmt_p(s['wilcoxon_best_p2'])} two-sided "
            f"({fmt_p(s['wilcoxon_best_p_lower'])} one-sided, {s['wilcoxon_best_nonzero']} non-zero differences), "
            f"sign test p = {fmt_p(s['sign_best_p2'])}, permutation p = {fmt_p(s['perm_best_p2'])}; "
            f"means over runs lower/equal/higher on {s['mean_lower']}/{s['mean_equal']}/{s['mean_higher']} instances, "
            f"mean relative difference {s['rel_mean_mean_pct']:+.3f} % (95 % bootstrap interval "
            f"[{s['boot_mean_lo_pct']:+.3f}, {s['boot_mean_hi_pct']:+.3f}] %; median {s['rel_mean_median_pct']:+.3f} %), "
            f"Wilcoxon p = {fmt_p(s['wilcoxon_mean_p2'])} ({fmt_p(s['wilcoxon_mean_p_lower'])} one-sided), "
            f"sign test p = {fmt_p(s['sign_mean_p2'])}, permutation p = {fmt_p(s['perm_mean_p2'])}; "
            f"per-instance Mann-Whitney on the runs (Holm, alpha = {s['alpha']}): {s['mw_sig_lower']} instances "
            f"significantly lower, {s['mw_sig_higher']} significantly higher.")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--problem", choices=["rcpms", "ipmtc", "npm"], default="")
    ap.add_argument("--reference", choices=["published", "here"], default="published",
                    help="PT runs: published logs (full benchmark) or the PT re-run on our hardware (evaluation sample)")
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--permutations", type=int, default=20000)
    ap.add_argument("--out", type=Path, default=OUT_DEFAULT)
    ap.add_argument("--refresh", action="store_true", help="re-parse the PT logs instead of using the cache")
    args = ap.parse_args(argv)

    out_dir = args.out / args.reference
    summaries = []
    for (problem, objective), solvers in OURS.items():
        if args.problem and problem != args.problem:
            continue
        ours = {}
        for label, folders, prefix, key in solvers:
            ours[label] = load_ours(folders, prefix, key)
            print(f"{problem}/{objective} {label}: {len(ours[label])} instances with runs", flush=True)
        stems = sorted(set().union(*[set(v) for v in ours.values()])) if ours else []
        if problem == "npm":
            if args.reference != "published":
                print(f"{problem}/{objective}: the reference method was not re-run on our hardware; skipped", flush=True)
                continue
            pt = load_brkga(objective, stems)
        else:
            pt = load_pt(problem, objective, stems, args.reference, args.out, args.refresh)
        ref = f"{REFERENCE_LABEL[problem]}-{args.reference}"
        print(f"{problem}/{objective} {ref}: {len(pt)} instances with runs", flush=True)
        for label in ours:
            summaries.append(compare(label, ours[label], ref, pt, problem, objective, out_dir,
                                     args.alpha, args.permutations))
        for a, b in OURS_PAIRS.get((problem, objective), []):
            if a in ours and b in ours:
                summaries.append(compare(a, ours[a], b, ours[b], problem, objective, out_dir, args.alpha,
                                         args.permutations))

    if not summaries:
        print("nothing compared")
        return 1
    fields = sorted({k for s in summaries for k in s}, key=lambda k: (k not in ("problem", "objective", "a", "b", "n"), k))
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=fields)
        w.writeheader()
        for s in summaries:
            w.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in s.items()})
    lines = ["# Significance tests, instances as the unit of analysis",
             f"Reference runs: {args.reference} (PT for RCPMS and IPMTC, BRKGA+VND for SSP-NPM-II); alpha = {args.alpha}; "
             f"permutations = {args.permutations}. "
             "Negative differences favour the first method. Wilcoxon: Pratt zeros, tie-corrected normal "
             "approximation; sign test exact; permutation: paired sign flips of the per-instance relative "
             "differences; Mann-Whitney per instance on the two sets of runs, Holm-corrected within each comparison.", ""]
    for s in summaries:
        lines.append("* " + sentence(s))
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print()
    print("\n".join(lines))
    print(f"\n-> {out_dir / 'summary.md'}, {out_dir / 'summary.csv'} and one CSV per comparison")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
