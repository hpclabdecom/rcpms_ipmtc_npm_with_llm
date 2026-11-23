#!/usr/bin/env python3
"""Tables of the hardware experiment from results/hardware_summary.csv (analyze_hardware.py).

    python hardware_experiments/hardware_tables.py                 # prints Markdown, writes results/hardware_tables.md

Per problem and objective: instances, PT published and PT-here elapsed time (mean per run, total hours, geometric
mean of the per-instance ratio), S* (mean of per-instance best values) and mu (mean of per-instance means) of PT
published, PT here and our campaign solver, and lower/equal/higher counts of best values. Per instance (RCPMS-II) and
per cell of the evaluation sample (IPMTC-II): the same quantities. Standard library only.
"""
from __future__ import annotations

import csv
import math
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "results" / "hardware_summary.csv"
OUT_MD = ROOT / "results" / "hardware_tables.md"
OURS = {"rcpms": "BS-EO", "ipmtc": "PR-EO v2"}
BENCH = {"rcpms": "RCPMS-II", "ipmtc": "IPMTC-II"}
RCPMS_GROUP = re.compile(r"m=(\d+)_n=(\d+)_t=(\d+)")
IPMTC_GROUP = re.compile(r"_n=(\d+)_l=(\d+)_c=(\d+)_")


def f(x):
    return float(x) if x not in ("", None) else math.nan


def wtl(rows, a, b):
    lo = sum(1 for r in rows if f(r[a]) < f(r[b]))
    hi = sum(1 for r in rows if f(r[a]) > f(r[b]))
    return lo, len(rows) - lo - hi, hi


def pct(rows, a, b):
    """Mean of per-instance relative differences 100 (a - b) / b."""
    return 100 * statistics.mean((f(r[a]) - f(r[b])) / f(r[b]) for r in rows)


def gmean(xs):
    return math.exp(statistics.mean(math.log(x) for x in xs))


def block(rows):
    """Aggregate statistics of a list of instance rows (same problem/objective)."""
    n = len(rows)
    return dict(
        n=n,
        t_pub=statistics.mean(f(r["pt_pub_time_s"]) for r in rows),
        t_here=statistics.mean(f(r["pt_here_time_s"]) for r in rows),
        h_pub=sum(10 * f(r["pt_pub_time_s"]) for r in rows) / 3600,
        h_here=sum(f(r["pt_here_runs"]) * f(r["pt_here_time_s"]) for r in rows) / 3600,
        ratio=gmean([f(r["pt_time_ratio"]) for r in rows]),
        s_pub=statistics.mean(f(r["pt_pub_best"]) for r in rows),
        s_here=statistics.mean(f(r["pt_here_best"]) for r in rows),
        s_ours=statistics.mean(f(r["ours_campaign_best"]) for r in rows),
        m_pub=statistics.mean(f(r["pt_pub_mean"]) for r in rows),
        m_here=statistics.mean(f(r["pt_here_mean"]) for r in rows),
        m_ours=statistics.mean(f(r["ours_campaign_mean"]) for r in rows),
        d_here_pub=pct(rows, "pt_here_best", "pt_pub_best"),
        d_ours_here=pct(rows, "ours_campaign_best", "pt_here_best"),
        d_ours_pub=pct(rows, "ours_campaign_best", "pt_pub_best"),
        dm_here_pub=pct(rows, "pt_here_mean", "pt_pub_mean"),
        dm_ours_here=pct(rows, "ours_campaign_mean", "pt_here_mean"),
        w_here_pub=wtl(rows, "pt_here_best", "pt_pub_best"),
        w_ours_here=wtl(rows, "ours_campaign_best", "pt_here_best"),
        w_ours_pub=wtl(rows, "ours_campaign_best", "pt_pub_best"))


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.parse_args(argv)
    rows = [r for r in csv.DictReader(SUMMARY.open(encoding="utf-8"))
            if r["pt_here_runs"] not in ("", "0") and r["pt_pub_runs"] not in ("", "0") and r["objective"] != "makespan_xlsx"]
    if not rows:
        print("no complete rows in", SUMMARY); return 1
    series = defaultdict(list)
    for r in rows:
        series[(r["problem"], r["objective"], r["pt_here_source"])].append(r)

    md = []
    md.append("# Hardware experiment: the PT of the authors on the campaign machine\n")
    md.append("Evaluation samples (`evaluation_instances/`), ten PT runs per instance with the published configuration "
              "(count-based stopping), compared with the published PT runs on the same instances and with our campaign "
              "solver (same machine, PT-matched nominal allowances). Time = mean elapsed seconds per run; hours = total "
              "over the sample; ratio = geometric mean over instances of (here / published). S* = mean of per-instance "
              "best values, mu = mean of per-instance means. L/E/H = lower/equal/higher best values of the first method.\n")
    md.append("| Benchmark | Obj. | n | PT pub. s | PT here s | hours pub./here | ratio | S* pub. | S* here | S* ours | "
              "PT here vs pub. (L/E/H) | ours vs PT here (L/E/H) | ours vs PT pub. (L/E/H) |")
    md.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|---|")
    for (p, o, src), rs in sorted(series.items()):
        b = block(rs)
        arm = " (trigger)" if src.endswith("_trigger") else ""
        md.append(f"| {BENCH[p]}{arm} | {o} | {b['n']} | {b['t_pub']:.1f} | {b['t_here']:.1f} | {b['h_pub']:.1f} / {b['h_here']:.1f} | "
                  f"{b['ratio']:.3f} | {b['s_pub']:.2f} | {b['s_here']:.2f} | {b['s_ours']:.2f} ({OURS[p]}) | "
                  f"{b['d_here_pub']:+.3f} % ({'/'.join(map(str, b['w_here_pub']))}) | "
                  f"{b['d_ours_here']:+.3f} % ({'/'.join(map(str, b['w_ours_here']))}) | "
                  f"{b['d_ours_pub']:+.3f} % ({'/'.join(map(str, b['w_ours_pub']))}) |")
        md.append(f"|  | mu | | | | | | {b['m_pub']:.2f} | {b['m_here']:.2f} | {b['m_ours']:.2f} | {b['dm_here_pub']:+.3f} % | {b['dm_ours_here']:+.3f} % | |")
        # our solver re-run with the allowance of this PT series (the early-stop one): same machine, same time as the PT used
        es = [r for r in rs if r.get("ours_early_stop_time_best") not in ("", None)]
        if src.endswith("_trigger") and len(es) == len(rs):
            s_es = statistics.mean(f(r["ours_early_stop_time_best"]) for r in es)
            m_es = statistics.mean(f(r["ours_early_stop_time_mean"]) for r in es)
            t_es = statistics.mean(f(r["ours_early_stop_time_time_s"]) for r in es)
            d_b, d_m = pct(es, "ours_early_stop_time_best", "pt_here_best"), pct(es, "ours_early_stop_time_mean", "pt_here_mean")
            w = wtl(es, "ours_early_stop_time_best", "pt_here_best")
            md.append(f"|  | {OURS[p]} at the PT early-stop time | {len(es)} | | {t_es:.1f} (ours) | | | | | {s_es:.2f} / mu {m_es:.2f} | | "
                      f"{d_b:+.3f} % ({'/'.join(map(str, w))}); mu {d_m:+.3f} % | |")

    # RCPMS per instance, one table per PT series
    for key in sorted(k for k in series if k[:2] == ("rcpms", "makespan")):
        arm = " (trigger: early stop of the repository sources)" if key[2].endswith("_trigger") else ""
        rs = sorted(series[key], key=lambda r: tuple(int(x) for x in RCPMS_GROUP.search(r["instance"]).groups()[1::-1]))
        md.append(f"\n## RCPMS-II{arm}, per evaluation instance (PT published / PT here / BS-EO; best and mean; PT time)\n")
        md.append("| Instance | m | n | PT pub. best | PT here best | BS-EO best | PT pub. mean | PT here mean | BS-EO mean | PT pub. s | PT here s | ratio |")
        md.append("|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|")
        for r in rs:
            m, n, t = RCPMS_GROUP.search(r["instance"]).groups()
            ident = r["instance"].split("_")[2]
            vals = (f(r["pt_pub_best"]), f(r["pt_here_best"]), f(r["ours_campaign_best"]), f(r["pt_pub_mean"]), f(r["pt_here_mean"]), f(r["ours_campaign_mean"]))
            md.append(f"| {ident} ($t$={t}) | {m} | {n} | {vals[0]:.0f} | {vals[1]:.0f} | {vals[2]:.0f} | {vals[3]:.1f} | {vals[4]:.1f} | {vals[5]:.1f} | "
                      f"{f(r['pt_pub_time_s']):.1f} | {f(r['pt_here_time_s']):.1f} | {f(r['pt_time_ratio']):.3f} |")

    # IPMTC per (jobs, tools, capacity) cell of the evaluation sample
    for key in [k for k in series if k[:2] == ("ipmtc", "makespan")]:
        tag = "" if key[2] == "evaluation_instances_xeon" else f" ({key[2]})"
        groups = defaultdict(list)
        for r in series[key]:
            groups[tuple(int(x) for x in IPMTC_GROUP.search(r["instance"]).groups())].append(r)
        runs = sorted({int(f(r["pt_here_runs"])) for r in series[key]})
        md.append(f"\n## IPMTC-II{tag}, per (jobs, tools, capacity) cell of the evaluation sample "
                  f"(PT here: {'/'.join(map(str, runs))} run(s) per instance)\n")
        md.append("| n | l | C | inst. | PT pub. S* | PT here S* | PR-EO v2 S* | PT pub. mu | PT here mu | PR-EO v2 mu | PT pub. s | PT here s | ratio | here vs pub. mu | ours vs here mu | here vs pub. L/E/H | ours vs here L/E/H |")
        md.append("|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|---|---|")
        for g in sorted(groups):
            b = block(groups[g])
            md.append(f"| {g[0]} | {g[1]} | {g[2]} | {b['n']} | {b['s_pub']:.2f} | {b['s_here']:.2f} | {b['s_ours']:.2f} | {b['m_pub']:.2f} | {b['m_here']:.2f} | {b['m_ours']:.2f} | "
                      f"{b['t_pub']:.1f} | {b['t_here']:.1f} | {b['ratio']:.3f} | {b['dm_here_pub']:+.3f} % | {b['dm_ours_here']:+.3f} % | {'/'.join(map(str, b['w_here_pub']))} | {'/'.join(map(str, b['w_ours_here']))} |")

    text = "\n".join(md) + "\n"
    OUT_MD.write_text(text, encoding="utf-8")
    print(text)
    print(f"written: {OUT_MD}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
