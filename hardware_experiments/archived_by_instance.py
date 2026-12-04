#!/usr/bin/env python3
"""Comparison with the archived reference runs by instance, inside and outside our development subsets.

The reference studies released their run records: the PT logs of repository FMS (ten runs per instance, summarized per
instance in opus5x_fable5x/{rcpms,ipmtc}/reference/pt_reference_*_ii.csv) and the BRKGA+VND workbook (ten runs per
instance and objective, summarized in opus5x_fable5x/npm/reference/brkga_por_instancia.csv). This script pairs them with
our campaign records (results/published_groups/ours_<problem>_<solver>.csv) on the instance name and reports:

* paired_summary.csv: per solver and instance subset, the mean relative difference 100 (ours - reference) / reference of
  the per-instance best and of the per-instance mean of ten runs, and the counts of instances with a lower, equal and
  higher best value. Subsets: all instances with complete reference series, our development subset, the instances
  outside it, the instances outside it and outside the PT authors' calibration subset, and all instances with the
  available reference runs.
* groups.csv: per solver and benchmark group, S* (mean of the per-instance best values) of our solver and of the
  reference on all instances and on the instances outside development, with the relative differences; and, over the
  instances with complete reference series, the mean paired difference of the per-instance best values (all and
  outside development) with the counts of instances lower, equal and higher.
* group_means.csv: per solver, the mean of the group differences with and without the development instances.
* development_redraws.csv: per solver, the contrast between the mean paired difference inside and outside development,
  and its distribution over 10,000 redraws of the development subset under the rule that drew it (the stratified draw of
  calibration_instances/make_training_split.py for RCPMS-II and IPMTC-II, two instances per cell of the factorial design
  for SSP-NPM-II), with a two-sided randomization probability.
* printed_vs_archived.csv: per benchmark group, the reference S* printed in the published tables
  (results/published_groups) next to the mean of the archived per-instance best values, rounded half up to the printed
  precision (two decimals for PT, integers for BRKGA+VND), and whether the two agree.
* run_variation.csv: variation across the ten runs of each instance, for our solvers (all instances and the instances
  with ten archived reference runs) and for the archived reference runs: mean coefficient of variation (sample
  standard deviation over the instance mean), mean-to-best and worst-to-best relative differences, instances with a
  constant value, the mean standard deviation and its ratio to the mean value over instances (the statistic printed
  in the BRKGA+VND article). Run-level reference values: results/archived_by_instance/rcpms_pt_schedules.csv
  (written by archived_pt_schedules.py), results/ipmtc/opus5/full_44w_xeon/pt_published_runs_index.csv and
  results/npm/brkga_published_runs.csv.
* rcpms_certificates.csv and rcpms_certificate_counts.csv: per RCPMS-II instance, the workload-and-setup bound L_base and
  the structural bound L_struct (results/rcpms/fable5/full_16w_minipc/structural_certificates_180.csv) against the best
  archived PT makespan and the best campaign makespan, and the number of instances each bound certifies with each
  source of schedules.

    python hardware_experiments/archived_by_instance.py            # writes results/archived_by_instance/
    python hardware_experiments/archived_by_instance.py --check    # recomputes and compares with the stored files
"""
from __future__ import annotations

import argparse, csv, io, random, re, statistics, sys, tempfile
from decimal import ROUND_HALF_UP, Decimal
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "calibration_instances"))
import make_training_split as mts  # noqa: E402

mts.IPMTC_CACHE = Path(tempfile.gettempdir()) / "inventory_ipmtc_ii.csv"   # keep the inventory cache out of the repository

OUT = ROOT / "results" / "archived_by_instance"
PUB = ROOT / "results" / "published_groups"
CAL = ROOT / "calibration_instances"
REDRAWS = 10000
REDRAW_SEED = 20261202
RUNS = 10

GROUP = {"rcpms": re.compile(r"_m=(\d+)_n=(\d+)_t=(\d+)"), "ipmtc": re.compile(r"_m=(\d+)_n=(\d+)_l=(\d+)"),
         "npm": re.compile(r"_m=(\d+)_j=(\d+)_t=(\d+)")}
CELL_NPM = re.compile(r"_(m=\d+_j=\d+_t=\d+_sw=\w+_dens=\w+)_var=")
SOLVERS = [  # label, problem, objective, cache of our runs
    ("BS-EO", "rcpms", "makespan", "ours_rcpms_BS-EO.csv"),
    ("BS-EO+CEM", "rcpms", "makespan", "ours_rcpms_BS-EOpCEM.csv"),
    ("PR-EO v2", "ipmtc", "makespan", "ours_ipmtc_PR-EOv2.csv"),
    ("PX-EO", "npm", "makespan", "ours_npm_fmax_PX-EO.csv"),
    ("PX-EO", "npm", "tft", "ours_npm_tft_PX-EO.csv"),
]
MANIFEST = {"rcpms": ("rcpms/manifest_rcpms.csv", "rcpms/pt/manifest_rcpms.csv"),
            "ipmtc": ("ipmtc/manifest_ipmtc.csv", "ipmtc/pt/manifest_ipmtc.csv"),
            "npm": ("npm/ssp-npm-set-ii/ours/manifest_npm_setII.csv", "npm/ssp-npm-set-ii/pt/manifest_npm_setII.csv")}


def stem(name):
    """Return an instance name without its file extension."""
    return re.sub(r"\.(csv|PMTC)$", "", name)


def rows(path, delimiter=","):
    """Read a CSV file as a list of dictionaries."""
    with Path(path).open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh, delimiter=delimiter))


def our_runs(cache):
    """Read the run values of one of our solvers per instance."""
    return {stem(r["stem"]): [float(x) for x in r["runs"].split()] for r in rows(PUB / cache)}


def reference(problem, objective):
    """Read the archived reference per instance: (best, mean, number of runs)."""
    if problem == "npm":
        tag = {"makespan": "fmax", "tft": "tft"}[objective]
        return {stem(r["instancia"]): (float(r["brkga_best"]), float(r["brkga_media"]), int(r["brkga_runs"]))
                for r in rows(ROOT / "opus5x_fable5x" / "npm" / "reference" / "brkga_por_instancia.csv", ";")
                if r["conjunto"] == "II" and r["objetivo"] == tag}
    path = ROOT / "opus5x_fable5x" / problem / "reference" / f"pt_reference_{problem}_ii.csv"
    return {stem(r["instance"]): (float(r["pt_best"]), float(r["pt_mean"]), int(r["runs"])) for r in rows(path)}


def subsets(problem):
    """Return our development subset and the PT authors' calibration subset of a problem."""
    return tuple({stem(r["stem"]) for r in rows(CAL / rel)} for rel in MANIFEST[problem])


def group_of(problem, name):
    """Return the benchmark group (m, n, l) of an instance."""
    return tuple(int(x) for x in GROUP[problem].search(name).groups())


def pct(ours, ref):
    """Relative difference 100 (ours - reference) / reference."""
    return 100.0 * (ours - ref) / ref


def paired(runs, ref, names):
    """Summarize the paired differences of best and mean over a set of instances."""
    best = [pct(min(runs[s]), ref[s][0]) for s in names]
    mean = [pct(statistics.fmean(runs[s]), ref[s][1]) for s in names]
    lower = sum(min(runs[s]) < ref[s][0] for s in names)
    equal = sum(min(runs[s]) == ref[s][0] for s in names)
    return dict(instances=len(names), best_pct=statistics.fmean(best), mean_pct=statistics.fmean(mean),
                lower=lower, equal=equal, higher=len(names) - lower - equal)


def group_rows(problem, runs, ref, dev):
    """Per benchmark group, S* of our solver and of the reference with and without the development instances."""
    groups = defaultdict(list)
    for s in sorted(runs):
        groups[group_of(problem, s)].append(s)
    out = []
    for g in sorted(groups):
        everything = groups[g]
        outside = [s for s in everything if s not in dev]
        s_all = statistics.fmean(min(runs[s]) for s in everything), statistics.fmean(ref[s][0] for s in everything)
        s_out = statistics.fmean(min(runs[s]) for s in outside), statistics.fmean(ref[s][0] for s in outside)
        full = [s for s in everything if ref[s][2] == RUNS]
        by_instance = paired(runs, ref, full)
        out.append(dict(m=g[0], n=g[1], l=g[2], instances=len(everything), development=len(everything) - len(outside),
                        ours_all=s_all[0], ref_all=s_all[1], diff_all_pct=pct(*s_all),
                        ours_outside=s_out[0], ref_outside=s_out[1], diff_outside_pct=pct(*s_out),
                        complete=len(full), paired_best_all_pct=by_instance["best_pct"],
                        paired_best_outside_pct=paired(runs, ref, [s for s in full if s not in dev])["best_pct"],
                        lower=by_instance["lower"], equal=by_instance["equal"], higher=by_instance["higher"]))
    return out


def redraw_sets(problem, dev):
    """Yield development subsets redrawn under the rule that drew ours, after checking that the rule returns ours."""
    if problem in ("rcpms", "ipmtc"):
        records = mts.rcpms_inventory() if problem == "rcpms" else mts.ipmtc_inventory()
        picked, _ = mts.draw(records, mts.FRACTION, mts.SAMPLE_SEED)
        if {stem(r["stem"]) for r in picked} != dev:
            raise SystemExit(f"{problem}: the stored development subset differs from the draw of make_training_split.py")
        for i in range(1, REDRAWS + 1):
            picked, _ = mts.draw(records, mts.FRACTION, REDRAW_SEED + i)
            yield {stem(r["stem"]) for r in picked}
        return
    cells = defaultdict(list)
    for r in rows(ROOT / "opus5x_fable5x" / "npm" / "reference" / "brkga_por_instancia.csv", ";"):
        if r["conjunto"] == "II" and r["objetivo"] == "fmax":
            cells[CELL_NPM.search(r["instancia"]).group(1)].append(stem(r["instancia"]))
    if len(cells) != 24 or any(sum(s in dev for s in cells[c]) != 2 for c in cells):
        raise SystemExit("npm: the development subset does not hold two instances per cell")
    rng = random.Random(REDRAW_SEED)
    for _ in range(REDRAWS):
        yield {s for c in sorted(cells) for s in rng.sample(sorted(cells[c]), 2)}


def contrast(diff, dev):
    """Mean paired difference inside development minus the mean outside it."""
    inside = [v for s, v in diff.items() if s in dev]
    outside = [v for s, v in diff.items() if s not in dev]
    return statistics.fmean(inside) - statistics.fmean(outside)


def redraw_row(diff, dev, draws):
    """Place the observed contrast in the distribution of the contrasts of the redrawn subsets."""
    observed = contrast(diff, dev)
    values = sorted(contrast(diff, d) for d in draws)
    center = statistics.fmean(values)
    extreme = sum(abs(v - center) >= abs(observed - center) - 1e-12 for v in values)
    return dict(observed_pp=observed, redraw_mean_pp=center, redraw_q025_pp=values[int(0.025 * len(values))],
                redraw_q975_pp=values[int(0.975 * len(values)) - 1], redraws=len(values),
                p_two_sided=(extreme + 1) / (len(values) + 1))


def printed_rows():
    """Compare the reference S* printed in the published tables with the archived per-instance best values."""
    out = []
    for problem, objective, table, column, digits in (("rcpms", "makespan", "pt_rcpms_ii.csv", "pt_best", "0.01"),
                                                      ("ipmtc", "makespan", "pt_ipmtc_ii.csv", "pt_best", "0.01"),
                                                      ("npm", "makespan", "brkga_npm.csv", "brkgacmax_cmax", "1"),
                                                      ("npm", "tft", "brkga_npm.csv", "brkgatft_tft", "1")):
        ref = reference(problem, objective)
        groups = defaultdict(list)
        for s, (best, _, _) in ref.items():
            groups[group_of(problem, s)].append(best)
        for r in rows(PUB / table):
            if r.get("set", "II") != "II":
                continue
            g = (int(r["m"]), int(r["n"]), int(r["l"]))
            archived = statistics.fmean(groups[g])
            rounded = Decimal(f"{archived:.6f}").quantize(Decimal(digits), rounding=ROUND_HALF_UP)
            out.append(dict(problem=problem, objective=objective, m=g[0], n=g[1], l=g[2], instances=len(groups[g]),
                            printed=r[column], archived=archived, archived_rounded=str(rounded),
                            agrees=int(rounded == Decimal(r[column]))))
    return out


def reference_runs(problem, objective):
    """Read the archived reference values run by run: {instance: [values]}."""
    out = defaultdict(list)
    if problem == "rcpms":
        path = OUT / "rcpms_pt_schedules.csv"
        if not path.exists():
            raise SystemExit("run hardware_experiments/archived_pt_schedules.py first: it writes rcpms_pt_schedules.csv")
        for r in rows(path):
            out[r["instance"]].append(float(r["logged"]))
    elif problem == "ipmtc":
        for r in rows(ROOT / "results" / "ipmtc" / "opus5" / "full_44w_xeon" / "pt_published_runs_index.csv"):
            if r["value"] not in ("", "nan"):
                out[r["stem"]].append(float(r["value"]))
    else:
        tag = {"makespan": "fmax", "tft": "tft"}[objective]
        for r in rows(ROOT / "results" / "npm" / "brkga_published_runs.csv"):
            if r["set"] == "II" and r["objective"] == tag:
                out[stem(r["instance"])].append(float(r["value"]))
    return out


def variation(series):
    """Summarize the variation across runs of a set of instances given as lists of run values."""
    cv = [100.0 * statistics.stdev(v) / statistics.fmean(v) for v in series]
    sd = statistics.fmean(statistics.stdev(v) for v in series)
    return dict(instances=len(series), cv_pct=statistics.fmean(cv),
                mean_to_best_pct=statistics.fmean(pct(statistics.fmean(v), min(v)) for v in series),
                worst_to_best_pct=statistics.fmean(pct(max(v), min(v)) for v in series),
                constant=sum(len(set(v)) == 1 for v in series), mean_sd=sd,
                mean_sd_over_mean_value_pct=100.0 * sd / statistics.fmean(statistics.fmean(v) for v in series))


def variation_rows():
    """Variation across runs of our solvers and of the archived reference runs."""
    out = []
    for label, problem, objective, cache in SOLVERS:
        runs, ref = our_runs(cache), reference_runs(problem, objective)
        matched = [s for s in sorted(runs) if len(ref.get(s, [])) == RUNS]
        tag = dict(problem=problem, objective=objective)
        out.append({**tag, "method": label, "runs_from": "campaign, all instances", **variation(list(runs.values()))})
        out.append({**tag, "method": label, "runs_from": "campaign, instances with ten reference runs",
                    **variation([runs[s] for s in matched])})
        if label != "BS-EO+CEM":
            name = "BRKGA+VND" if problem == "npm" else "PT"
            out.append({**tag, "method": name, "runs_from": "reference archive, instances with ten runs",
                        **variation([ref[s] for s in matched])})
    return out


def certificate_rows():
    """Per RCPMS-II instance, compare the two lower bounds with the best archived PT and campaign makespans."""
    bounds = rows(ROOT / "results" / "rcpms" / "fable5" / "full_16w_minipc" / "structural_certificates_180.csv")
    ref = reference("rcpms", "makespan")
    out = []
    for r in sorted(bounds, key=lambda r: int(r["num"])):
        base, struct, pt, ours = int(r["lbase"]), int(r["lstruct"]), int(ref[r["stem"]][0]), int(r["best"])
        if min(pt, ours) < struct:
            raise SystemExit(f"{r['stem']}: a recorded makespan lies below the structural bound")
        out.append(dict(instance=r["stem"], num=int(r["num"]), l_base=base, l_struct=struct, pt_best=pt, campaign_best=ours,
                        pt_certified_base=int(pt == base), pt_certified_struct=int(pt == struct),
                        campaign_certified_base=int(ours == base), campaign_certified_struct=int(ours == struct)))
    return out


def build():
    """Compute the tables; return {file name: rows}."""
    summary, groups, means, redraws = [], [], [], []
    drawn = {}
    for label, problem, objective, cache in SOLVERS:
        runs, ref = our_runs(cache), reference(problem, objective)
        dev, pt_cal = subsets(problem)
        if set(runs) != set(ref) or any(len(v) != RUNS for v in runs.values()):
            raise SystemExit(f"{label} {objective}: instances or run counts do not match the reference")
        complete = [s for s in sorted(runs) if ref[s][2] == RUNS]
        tag = dict(solver=label, problem=problem, objective=objective)
        for name, sel in (("all complete", complete),
                          ("development", [s for s in complete if s in dev]),
                          ("outside development", [s for s in complete if s not in dev]),
                          ("outside development and PT calibration", [s for s in complete if s not in dev | pt_cal]),
                          ("all available", sorted(runs))):
            summary.append({**tag, "subset": name, **paired(runs, ref, sel)})
        per_group = group_rows(problem, runs, ref, dev)
        groups += [{**tag, **g} for g in per_group]
        shift = [g["diff_outside_pct"] - g["diff_all_pct"] for g in per_group]
        means.append({**tag, "groups": len(per_group),
                      "mean_diff_all_pct": statistics.fmean(g["diff_all_pct"] for g in per_group),
                      "mean_diff_outside_pct": statistics.fmean(g["diff_outside_pct"] for g in per_group),
                      "largest_group_shift_down_pp": min(shift), "largest_group_shift_up_pp": max(shift),
                      "lower_all": sum(g["diff_all_pct"] < 0 for g in per_group),
                      "lower_outside": sum(g["diff_outside_pct"] < 0 for g in per_group)})
        if problem not in drawn:
            drawn[problem] = list(redraw_sets(problem, dev))
        diff = {s: pct(min(runs[s]), ref[s][0]) for s in complete}
        redraws.append({**tag, "instances": len(diff), **redraw_row(diff, dev, drawn[problem])})
    certificates = certificate_rows()
    counts = [dict(schedules=name, instances=len(certificates),
                   certified_base=sum(c[f"{key}_certified_base"] for c in certificates),
                   certified_struct=sum(c[f"{key}_certified_struct"] for c in certificates))
              for name, key in (("archived PT", "pt"), ("campaign", "campaign"))]
    return {"paired_summary.csv": summary, "groups.csv": groups, "group_means.csv": means,
            "development_redraws.csv": redraws, "printed_vs_archived.csv": printed_rows(),
            "run_variation.csv": variation_rows(),
            "rcpms_certificates.csv": certificates,
            "rcpms_certificate_counts.csv": counts}


def render(table):
    """Format a table as CSV text, floats with six significant decimals."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(table[0]), lineterminator="\n")
    writer.writeheader()
    for row in table:
        writer.writerow({k: (f"{v:.6f}" if isinstance(v, float) else v) for k, v in row.items()})
    return buffer.getvalue()


def main(argv=None):
    """Write the tables, or compare a fresh computation with the stored files."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="recompute and compare with the stored files")
    parser.add_argument("--out", type=Path, default=OUT, help="output folder")
    args = parser.parse_args(argv)
    tables = {name: render(table) for name, table in build().items()}
    if args.check:
        bad = [n for n, text in tables.items() if not (args.out / n).exists() or (args.out / n).read_text(encoding="utf-8") != text]
        print("check:", "files differ: " + ", ".join(bad) if bad else f"{len(tables)} files reproduced")
        return 1 if bad else 0
    args.out.mkdir(parents=True, exist_ok=True)
    for name, text in tables.items():
        (args.out / name).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {args.out / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
