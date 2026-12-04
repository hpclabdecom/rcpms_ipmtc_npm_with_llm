#!/usr/bin/env python3
"""Summary table of the hardware control (the hardware table of the paper).

For every series of a reference method re-run on our machines (PT on RCPMS-II and IPMTC-II, BRKGA+VND on
SSP-NPM-II) and the evaluation sample of that problem, computes:

  * pub.: the published mean time per run of each instance's group, averaged over the sample (PT study, Tables 5
    and 8; BRKGA+VND study, Tables 5 and 6; results/published_groups);
  * here: the mean elapsed seconds per run of the reference on our machine, averaged over the sample;
  * ratio: the geometric mean over instances of here / pub.;
  * runs: the number of runs per instance of the reference here and of our solver that enter the row;
  * S*: the mean over instances of the best value of the reference here and of our campaign solver over those runs
    (with one run per side, the single value);
  * Delta: the mean per-instance relative difference of best values (ours over the reference, in percent) and the
    number of instances on which our solver is lower, equal or higher;
  * Delta of means: the same relative difference between the per-instance means of our runs and of the reference
    runs.

The two sides of a row use the same number of runs, except the two RCPMS-II rows at the PT early-stop time, where the
row states both counts. The full-length IPMTC-II PT series has one run per instance, so its row pairs that run with
the first PR-EO campaign run; the difference of the mean of the ten PR-EO runs from the single PT run is given
as the Delta of means.

Inputs: results/pt_runs.csv (PT logs parsed by pt_reference/parse_pt_logs.py), results/published_groups,
the campaign records of our solvers, and the BRKGA+VND report of results/npm/brkga/evaluation_instances_minipc
(report_brkga.py).
Writes results/hardware_control.csv and prints the table, and writes the per-instance RCPMS-II table
(results/hardware_control_rcpms_instances.csv) and the per-class IPMTC-II tables
(results/hardware_control_ipmtc_classes_{early_stop,full}.csv) of the supplement. Standard library only.

    python hardware_experiments/hardware_control.py
"""
from __future__ import annotations

import csv
import json
import math
import re
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "results"
PG = R / "published_groups"


def read_csv(path: Path):
    """Read a CSV file into a list of dictionaries."""
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def stems(manifest: Path):
    """Return the instance stems of an evaluation manifest."""
    return [row["stem"] for row in read_csv(manifest)]


def group_times(problem: str):
    """Published PT mean seconds per run by (m, n, l) group."""
    name = "pt_rcpms_ii.csv" if problem == "rcpms" else "pt_ipmtc_ii.csv"
    return {(int(r["m"]), int(r["n"]), int(r["l"])): float(r["pt_seconds"]) for r in read_csv(PG / name)}


def key_of(problem: str, stem: str):
    """Return the (m, n, l) group of an RCPMS or IPMTC instance stem."""
    if problem == "rcpms":
        m, n, t = map(int, re.search(r"m=(\d+)_n=(\d+)_t=(\d+)", stem).groups())
        return m, n, t
    m, n, l = map(int, re.search(r"m=(\d+)_n=(\d+)_l=(\d+)", stem).groups())
    return m, n, l


def pt_here(source: str):
    """PT runs on our machine from results/pt_runs.csv: values and elapsed seconds per instance."""
    values, times = defaultdict(list), defaultdict(list)
    for r in read_csv(R / "pt_runs.csv"):
        if r["source"] == source and r["valid"] == "1":
            values[r["instance"]].append(float(r["value"]))
            times[r["instance"]].append(float(r["elapsed_ms"]) / 1000.0)
    return values, times


def pt_here_ipmtc_trigger():
    """Early-stopped PT runs on the Xeon (results/published_groups/pt_here_ipmtc_xeon_trigger_runs.csv)."""
    values, times = defaultdict(list), defaultdict(list)
    for r in read_csv(PG / "pt_here_ipmtc_xeon_trigger_runs.csv"):
        values[r["instance"]].append(float(r["value"]))
        times[r["instance"]].append(float(r["elapsed_ms"]) / 1000.0)
    return values, times


def ours_cache(name: str):
    """Run values of one of our solvers per instance, from the caches in results/published_groups."""
    return {r["stem"]: [float(x) for x in r["runs"].split()] for r in read_csv(PG / name)}


def ours_json(folder: Path, prefix: str, key: str = "makespan"):
    """Run values per instance from a folder of campaign JSON records named <prefix><stem>_r<run>.json."""
    out = defaultdict(dict)
    for path in folder.glob(f"{prefix}*_r*.json"):
        m = re.match(rf"{re.escape(prefix)}(.+)_r(\d+)\.json$", path.name)
        if m:
            out[m.group(1)][int(m.group(2))] = float(json.loads(path.read_text(encoding="utf-8"))[key])
    return out


def runs_by_index(path: Path, column: str = "verified"):
    """Run values per instance and run number from a run index (stem, run, value)."""
    out = defaultdict(dict)
    for r in read_csv(path):
        out[r["stem"]][int(r["run"])] = float(r[column])
    return out


def count_range(values, sample):
    """Number of runs per instance over a sample, as 'k' or 'lo-hi'."""
    counts = sorted({len(values[s]) for s in sample})
    return str(counts[0]) if len(counts) == 1 else f"{counts[0]}-{counts[-1]}"


def row(label, sample, ref_values, ref_times, pub_time, ours_values, ref_means=None):
    """Build one table row from per-instance reference runs, published times and the runs of our solver."""
    here = [statistics.mean(ref_times[s]) for s in sample] if ref_times else []
    pub = [pub_time[s] for s in sample] if pub_time else []
    ref_best = [min(ref_values[s]) for s in sample]
    our = [min(ours_values[s]) for s in sample]
    ref_mu = [ref_means[s] if ref_means else statistics.mean(ref_values[s]) for s in sample]
    our_mu = [statistics.mean(ours_values[s]) for s in sample]
    diffs = [100.0 * (o - r) / r for o, r in zip(our, ref_best)]
    lower = sum(o < r for o, r in zip(our, ref_best))
    equal = sum(o == r for o, r in zip(our, ref_best))
    higher = sum(o > r for o, r in zip(our, ref_best))
    ratio = math.exp(statistics.mean(math.log(h / p) for h, p in zip(here, pub))) if here and pub else float("nan")
    return dict(series=label, n=len(sample), pub_seconds=statistics.mean(pub) if pub else float("nan"),
                here_seconds=statistics.mean(here) if here else float("nan"), ratio=ratio,
                ref_s_star=statistics.mean(ref_best), ours_s_star=statistics.mean(our),
                delta_pct=statistics.mean(diffs), lower=lower, equal=equal, higher=higher,
                ref_runs=count_range(ref_values, sample), ours_runs=count_range(ours_values, sample),
                delta_mean_pct=statistics.mean(100.0 * (o - r) / r for o, r in zip(our_mu, ref_mu)))


def detail_tables():
    """Per-instance RCPMS-II and per-class IPMTC-II tables of the supplement (hardware control)."""
    out = []
    sample = stems(ROOT / "evaluation_instances" / "rcpms" / "manifest_rcpms.csv")
    gt = group_times("rcpms")
    full_v, full_t = pt_here("evaluation_instances_minipc")
    es_v, es_t = pt_here("evaluation_instances_minipc_trigger")
    bseo = ours_cache("ours_rcpms_BS-EO.csv")
    early = ours_json(R / "rcpms" / "fable5" / "pt_early_stop_time_16w_minipc" / "bseo", "bseo_")
    for s in sample:
        m, n, t = key_of("rcpms", s)
        e = list(early[s].values())
        out.append(dict(instance=s, m=m, n=n, pt_best=min(full_v[s]), pt_es_best=min(es_v[s]), bseo_best=min(bseo[s]),
                        bseo_es_best=min(e), pt_mean=round(statistics.mean(full_v[s]), 2),
                        pt_es_mean=round(statistics.mean(es_v[s]), 2), bseo_mean=round(statistics.mean(bseo[s]), 2),
                        bseo_es_mean=round(statistics.mean(e), 2), pub_seconds=gt[(m, n, t)],
                        pt_seconds=round(statistics.mean(full_t[s]), 1), pt_es_seconds=round(statistics.mean(es_t[s]), 1)))
    with (R / "hardware_control_rcpms_instances.csv").open("w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    sample = stems(ROOT / "evaluation_instances" / "ipmtc" / "manifest_ipmtc.csv")
    gt = group_times("ipmtc")
    preo = ours_cache("ours_ipmtc_PR-EOv2.csv")
    by_run = runs_by_index(R / "ipmtc" / "opus5" / "full_44w_xeon" / "runs_index.csv")
    for tag, (v, t) in (("early_stop", pt_here_ipmtc_trigger()), ("full", pt_here("evaluation_instances_xeon"))):
        classes = defaultdict(list)
        for s in sample:
            n, l, c = map(int, re.search(r"n=(\d+)_l=(\d+)_c=(\d+)", s).groups())
            classes[(n, l, c)].append(s)
        rows = []
        for (n, l, c), members in sorted(classes.items()):
            here_best = [min(v[s]) for s in members]
            ours_best = [min(preo[s]) for s in members]
            here_mu = [statistics.mean(v[s]) for s in members]
            ours_mu = [statistics.mean(preo[s]) for s in members]
            pub = [gt[key_of("ipmtc", s)] for s in members]
            here = [statistics.mean(t[s]) for s in members]
            if tag == "full":   # one PT run per instance: pair it with PR-EO run 1 and with the mean of ten runs
                single = [v[s][0] for s in members]
                run1 = [by_run[s][1] for s in members]
                rows.append(dict(n=n, l=l, C=c, instances=len(members),
                                 pt_here=round(statistics.mean(single), 2), preo_run1=round(statistics.mean(run1), 2),
                                 preo_mean=round(statistics.mean(ours_mu), 2),
                                 pub_seconds=round(statistics.mean(pub), 1), here_seconds=round(statistics.mean(here), 1),
                                 ratio=round(math.exp(statistics.mean(math.log(h / p) for h, p in zip(here, pub))), 2),
                                 delta_run1_pct=round(statistics.mean(100.0 * (o / h - 1) for o, h in zip(run1, single)), 3),
                                 delta_mean_pct=round(statistics.mean(100.0 * (o / h - 1) for o, h in zip(ours_mu, single)), 3),
                                 lower=sum(o < h for o, h in zip(run1, single)),
                                 equal=sum(o == h for o, h in zip(run1, single)),
                                 higher=sum(o > h for o, h in zip(run1, single))))
                continue
            rows.append(dict(n=n, l=l, C=c, instances=len(members),
                             s_star_here=round(statistics.mean(here_best), 2), s_star_ours=round(statistics.mean(ours_best), 2),
                             mu_here=round(statistics.mean(here_mu), 2), mu_ours=round(statistics.mean(ours_mu), 2),
                             pub_seconds=round(statistics.mean(pub), 1), here_seconds=round(statistics.mean(here), 1),
                             ratio=round(math.exp(statistics.mean(math.log(h / p) for h, p in zip(here, pub))), 2),
                             delta_mu_pct=round(statistics.mean(100.0 * (o / h - 1) for o, h in zip(ours_mu, here_mu)), 3),
                             lower=sum(o < h for o, h in zip(ours_best, here_best)),
                             equal=sum(o == h for o, h in zip(ours_best, here_best)),
                             higher=sum(o > h for o, h in zip(ours_best, here_best))))
        with (R / f"hardware_control_ipmtc_classes_{tag}.csv").open("w", newline="", encoding="utf-8") as handle:
            w = csv.DictWriter(handle, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


def main() -> int:
    """Compute the rows of the hardware table and write results/hardware_control.csv."""
    rows = []
    # RCPMS-II, mini-PC
    sample = stems(ROOT / "evaluation_instances" / "rcpms" / "manifest_rcpms.csv")
    gt = group_times("rcpms")
    pub = {s: gt[key_of("rcpms", s)] for s in sample}
    bseo = ours_cache("ours_rcpms_BS-EO.csv")
    for label, source in (("RCPMS-II, PT full, BS-EO", "evaluation_instances_minipc"),
                          ("RCPMS-II, PT early stop, BS-EO", "evaluation_instances_minipc_trigger")):
        v, t = pt_here(source)
        rows.append(row(label, sample, v, t, pub, bseo))
    early = ours_json(R / "rcpms" / "fable5" / "pt_early_stop_time_16w_minipc" / "bseo", "bseo_")
    v, t = pt_here("evaluation_instances_minipc_trigger")
    rows.append(row("RCPMS-II, PT early stop, BS-EO at the PT time", sample, v, t, pub,
                    {s: list(early[s].values()) for s in sample}))
    # IPMTC-II, Xeon
    sample = stems(ROOT / "evaluation_instances" / "ipmtc" / "manifest_ipmtc.csv")
    gt = group_times("ipmtc")
    pub = {s: gt[key_of("ipmtc", s)] for s in sample}
    preo = ours_cache("ours_ipmtc_PR-EOv2.csv")
    v, t = pt_here_ipmtc_trigger()
    rows.append(row("IPMTC-II, PT early stop, PR-EO v2", sample, v, t, pub, preo))
    v, t = pt_here("evaluation_instances_xeon")
    by_run = runs_by_index(R / "ipmtc" / "opus5" / "full_44w_xeon" / "runs_index.csv")
    full = row("IPMTC-II, PT full (one run), PR-EO v2 run 1", sample, v, t, pub, {s: [by_run[s][1]] for s in sample})
    full["delta_mean_pct"] = statistics.mean(100.0 * (statistics.mean(by_run[s].values()) - v[s][0]) / v[s][0]
                                             for s in sample)   # mean of the ten PR-EO runs against the single PT run
    rows.append(full)
    # SSP-NPM-II, mini-PC: BRKGA+VND against the first three (makespan) or ten (TFT) PX-EO campaign runs
    sample = stems(ROOT / "evaluation_instances" / "npm" / "ssp-npm-set-ii" / "manifest_npm_setII.csv")
    brkga = {(r["m"], r["n"], r["l"]): r for r in read_csv(PG / "brkga_npm.csv") if r["set"] == "II"}
    for obj, folder, column, runs in (("fmax", "makespan", "brkgacmax_seconds", 3), ("tft", "tft", "brkgatft_seconds", 10)):
        rep = {r["instance"]: r for r in read_csv(R / "npm" / "brkga" / "evaluation_instances_minipc" / "report_per_instance.csv")
               if r["set"] == "II" and r["objective"] == obj}
        v = {s: [float(rep[s]["here_best"])] * int(rep[s]["runs"]) for s in sample}   # best value, repeated to carry the run count
        mu = {s: float(rep[s]["here_mean"]) for s in sample}
        t = {s: [float(rep[s]["here_seconds"])] for s in sample}
        pub = {}
        for s in sample:
            m, j, tt = re.search(r"m=(\d+)_j=(\d+)_t=(\d+)", s).groups()
            pub[s] = float(brkga[(m, j, tt)][column])
        px = ours_json(R / "npm" / "ssp-npm-set-ii" / "full_16w_minipc" / folder, "px-eo6_", "value")
        first = {s: [px[s][u] for u in range(1, runs + 1)] for s in sample}
        rows.append(row(f"SSP-NPM-II ({obj}), BRKGA+VND, PX-EO", sample, v, t, pub, first, ref_means=mu))

    out = R / "hardware_control.csv"
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{'series':48s} {'n':>4s} {'runs':>7s} {'pub. s':>8s} {'here s':>8s} {'ratio':>6s} {'S* ref':>10s} {'S* ours':>10s} "
          f"{'Delta %':>8s}  {'L/E/H':>10s} {'means %':>8s}")
    for r in rows:
        print(f"{r['series']:48s} {r['n']:4d} {r['ref_runs'] + '/' + r['ours_runs']:>7s} {r['pub_seconds']:8.1f} "
              f"{r['here_seconds']:8.1f} {r['ratio']:6.2f} {r['ref_s_star']:10.2f} {r['ours_s_star']:10.2f} "
              f"{r['delta_pct']:+8.3f}  {str(r['lower']) + '/' + str(r['equal']) + '/' + str(r['higher']):>10s} "
              f"{r['delta_mean_pct']:+8.3f}")
    detail_tables()
    print(f"\n-> {out}, hardware_control_rcpms_instances.csv, hardware_control_ipmtc_classes_{{early_stop,full}}.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
