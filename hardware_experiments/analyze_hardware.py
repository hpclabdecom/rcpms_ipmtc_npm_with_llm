from __future__ import annotations

"""Hardware experiment: the PT of the authors re-run on the machine of each campaign, compared with the
published PT runs and with our campaign on the same evaluation instances.

Reads results/pt_summary.csv (parse_pt_logs.py) and the campaign JSONs of our solvers, writes
results/hardware_summary.csv with one row per (problem, objective, evaluation instance, PT folder here) and
prints: coverage, the PT elapsed-time ratio, PT here vs PT published, and our campaign vs PT here / PT published.
Standard library only.
"""

import argparse
import csv
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "pt_reference"))
from pt_common import DEFAULT_MACHINE, ROOT, read_manifest  # noqa: E402

R = ROOT / "results"
OBJECTIVES = {"rcpms": ["makespan"], "ipmtc": ["makespan"]}
# The campaign of each problem (complete over the benchmark, so it covers the evaluation sample) and its machine.
CAMPAIGN_LABEL = {"rcpms": "mini-PC, 16 walkers", "ipmtc": "Xeon, 44 walkers"}
PT_FOLDER = {p: f"evaluation_instances_{DEFAULT_MACHINE[p]}" for p in DEFAULT_MACHINE}
# <folder>_trigger: the same PT with the early stop of the repository sources (run_pt.py --stop trigger); kept in the
# table as a second PT series, compared with the published runs and with the full-PTL series, not with our solvers.


def our_dirs(problem: str, objective: str, smoke: bool):
    if problem == "rcpms":
        base = R / "rcpms" / "fable5"
        dirs = {"campaign": [base / "full_16w_minipc" / "rcpms_10runs"]}
        if (base / "pt_early_stop_time_16w_minipc" / "bseo").is_dir():
            dirs["early_stop_time"] = [base / "pt_early_stop_time_16w_minipc" / "bseo"]
        if smoke:
            dirs["smoke"] = [R / "smoke" / "rcpms_calibration_smoke"]
    else:
        base = R / "ipmtc" / "opus5"
        dirs = {"campaign": [base / "full_44w_xeon" / "ipmtc_10runs", base / "full_44w_xeon" / "ipmtc_10runs_200jobs"]}
        if (base / "pt_early_stop_time_44w_xeon" / "ipmtc_10runs").is_dir():
            dirs["early_stop_time"] = [base / "pt_early_stop_time_44w_xeon" / "ipmtc_10runs"]
        if smoke:
            dirs["smoke"] = [R / "smoke" / "ipmtc_calibration_smoke"]
    return dirs


def load_ours(problem: str, stem: str, folders):
    values, times = {}, []
    for folder in folders:
        for run in range(1, 11):
            name = {"rcpms": f"bseo_{stem}_r{run}.json", "ipmtc": f"{stem}_r{run}.json"}[problem]
            path = folder / name
            if run in values or not path.is_file():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            value = data.get("makespan")
            if value is None:
                continue
            values[run] = float(value)
            if data.get("wall_seconds") is not None:
                times.append(float(data["wall_seconds"]))
    return list(values.values()), times


def stats(values, times):
    if not values:
        return dict(runs=0, best="", mean="", cv="", time_s="")
    mean = statistics.mean(values)
    cv = statistics.stdev(values) / mean if len(values) > 1 and mean else ""
    return dict(runs=len(values), best=min(values), mean=round(mean, 3), cv=round(cv, 5) if cv != "" else "",
                time_s=round(statistics.mean(times), 2) if times else "")


def read_pt_summary(path: Path):
    table = defaultdict(dict)
    if not path.is_file():
        return None
    with path.open(encoding="utf-8") as handle:
        for r in csv.DictReader(handle):
            table[(r["problem"], r["objective"], r["instance"])][r["source"]] = r
    return table


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def pairwise(rows, a_best, a_mean, b_best, b_mean, label_a, label_b):
    """Mean relative difference (a - b) / b of per-instance best and mean values, and win/tie/loss by best,
    per problem, objective and PT series (pt_here_source)."""
    out = []
    for p in ("rcpms", "ipmtc"):
        for o in [x for x in OBJECTIVES[p] if x != "makespan_xlsx"]:
            sources = sorted({r.get("pt_here_source", "") for r in rows if r["problem"] == p and r["objective"] == o})
            if "pt_here" not in a_best + b_best:      # comparison independent of the PT series: once
                sources = sources[:1]
            for src in sources:
                db, dm, w, t, l = [], [], 0, 0, 0
                seen = set()
                for r in rows:
                    key = (r["problem"], r["objective"], r["instance"])
                    if r["problem"] != p or r["objective"] != o or r.get("pt_here_source", "") != src or key in seen:
                        continue
                    seen.add(key)
                    ab, am, bb, bm = _f(r[a_best]), _f(r[a_mean]), _f(r[b_best]), _f(r[b_mean])
                    if ab is not None and bb is not None and bb:
                        db.append((ab - bb) / bb)
                        w, t, l = w + (ab < bb), t + (ab == bb), l + (ab > bb)
                    if am is not None and bm is not None and bm:
                        dm.append((am - bm) / bm)
                if db or dm:
                    tag = " [trigger]" if src.endswith("_trigger") and "pt_here" in a_best + b_best else ""
                    la, lb = (label_a + tag, label_b) if "pt_here" in a_best else (label_a, label_b + tag)
                    out.append(f"  {p:6s} {o:9s} {la} vs {lb}: {len(db):4d} instances  "
                               f"best {100 * statistics.mean(db) if db else float('nan'):+7.3f} %  "
                               f"mean {100 * statistics.mean(dm) if dm else float('nan'):+7.3f} %  "
                               f"(lower/equal/higher best: {w}/{t}/{l})")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Hardware experiment: PT published vs PT on the campaign machine vs "
                                             "our campaign, on the evaluation instances -> results/hardware_summary.csv")
    ap.add_argument("--include-smoke", action="store_true",
                    help="also read the smoke folders (PT source 'smoke', our solver config 'smoke'); reads "
                         "results/smoke/pt_summary.csv and writes results/smoke/hardware_summary.csv")
    ap.add_argument("--sample", choices=("evaluation", "calibration"), default="evaluation",
                    help="which 10 %% sample the rows cover (default: evaluation_instances/)")
    ap.add_argument("--pt-summary", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    base = R / "smoke" if args.include_smoke else R
    pt_path = args.pt_summary or base / "pt_summary.csv"
    out_path = args.out or base / "hardware_summary.csv"
    configs = ("campaign", "early_stop_time") + (("smoke",) if args.include_smoke else ())
    # early_stop_time: our solver re-run on the evaluation sample with, as allowance, the mean elapsed time of the
    # PT early-stop series on the same machine (rcpms_final_campaign.py / ipmtc_final_campaign.py --budget-series);
    # columns left empty where that folder does not exist.

    pt = read_pt_summary(pt_path)
    if pt is None:
        print(f"missing {pt_path}: run  python hardware_experiments/pt_reference/parse_pt_logs.py"
              + (" --include-smoke --out-dir results/smoke" if args.include_smoke else "")
              + "  first (PT columns left empty)")
        pt = {}

    rows, missing = [], defaultdict(lambda: [0, 0, 0])
    for problem in ("rcpms", "ipmtc"):
        stems = [r["stem"] for r in read_manifest(problem, args.sample)]
        for objective in OBJECTIVES[problem]:
            dirs = our_dirs(problem, objective, args.include_smoke)
            for stem in stems:
                sources = pt.get((problem, objective, stem), {})
                pub = sources.get("published", {})
                here = [s for s in sources if s != "published" and (args.include_smoke or s != "smoke")]
                if not pub:
                    missing[(problem, objective, "PT published")][2] += 1
                else:
                    missing[(problem, objective, "PT published")][0 if int(pub["runs"]) >= 10 else 1] += 1
                base_row = dict(problem=problem, objective=objective, instance=stem,
                                pt_pub_runs=pub.get("runs", ""), pt_pub_best=pub.get("best", ""),
                                pt_pub_mean=pub.get("mean", ""), pt_pub_time_s=pub.get("mean_elapsed_s", ""))
                for cfg in configs:
                    values, times = load_ours(problem, stem, dirs.get(cfg, []))
                    st = stats(values, times)
                    if cfg in dirs:
                        missing[(problem, objective, f"ours {cfg}")][0 if st["runs"] >= 10 else 1 if st["runs"] else 2] += 1
                    for k, v in st.items():
                        base_row[f"ours_{cfg}_{k}"] = v if cfg in dirs else ""
                for src in here or [""]:
                    row = dict(base_row)
                    h = sources.get(src, {})
                    row.update(pt_here_source=src, pt_here_runs=h.get("runs", ""), pt_here_best=h.get("best", ""),
                               pt_here_mean=h.get("mean", ""), pt_here_time_s=h.get("mean_elapsed_s", ""),
                               pt_time_ratio=h.get("time_ratio", ""))
                    if src:
                        missing[(problem, objective, f"PT here {src}")][0 if int(h["runs"]) >= 10 else 1] += 1
                        if src not in (PT_FOLDER[problem], PT_FOLDER[problem] + "_trigger", "smoke"):
                            print(f"note: {problem}/{objective}/{stem}: PT folder {src!r} is not the campaign "
                                  f"machine of this problem ({PT_FOLDER[problem]!r}); kept in the table, "
                                  f"not part of the reported comparison")
                    else:
                        missing[(problem, objective, f"PT here {PT_FOLDER[problem]}")][2] += 1
                    rows.append(row)

    fields = ["problem", "objective", "instance", "pt_pub_runs", "pt_pub_best", "pt_pub_mean", "pt_pub_time_s",
              "pt_here_source", "pt_here_runs", "pt_here_best", "pt_here_mean", "pt_here_time_s", "pt_time_ratio"]
    for cfg in configs:
        fields += [f"ours_{cfg}_{k}" for k in ("runs", "best", "mean", "cv", "time_s")]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows -> {out_path}\n")

    print("campaign machine per problem (the PT is re-run there and only there; '<folder>_trigger' = the same PT with "
          "the early stop of the repository sources, shown for comparison):")
    for p in ("rcpms", "ipmtc"):
        print(f"  {p:6s} {CAMPAIGN_LABEL[p]:20s} PT folder results/.../pt/{PT_FOLDER[p]}")

    print("\ncoverage per series (instances with 10 runs / partial / none):")
    for (p, o, s), (full, part, none) in sorted(missing.items()):
        flag = "" if none == 0 and part == 0 else "   <- missing" if full == 0 else "   <- incomplete"
        print(f"  {p:6s} {o:14s} {s:34s} {full:4d} / {part:4d} / {none:4d}{flag}")

    print("\nPT elapsed time, ours / published, geometric mean over instances (full PTL exchanges in every run; "
          "see hardware_experiments/README.md):")
    found = False
    for p in ("rcpms", "ipmtc"):
        for o in OBJECTIVES[p]:
            by = defaultdict(list)
            for r in rows:
                if r["problem"] == p and r["objective"] == o and r["pt_time_ratio"] not in ("", None):
                    by[r["pt_here_source"]].append(float(r["pt_time_ratio"]))
            for src, v in by.items():
                found = True
                g = math.exp(statistics.mean(math.log(x) for x in v if x > 0))
                print(f"  {p:6s} {o:14s} {src:28s} {len(v):4d} instances  ratio {g:.3f}")
    if not found:
        print("  (no PT runs of ours yet)")

    print("\nPT on the campaign machine vs PT published (same instances; negative = lower here):")
    lines = pairwise(rows, "pt_here_best", "pt_here_mean", "pt_pub_best", "pt_pub_mean", "PT here", "PT published")
    print("\n".join(lines) if lines else "  (no PT runs of ours yet)")

    print("\nour campaign vs PT on the same machine (the comparison to report; negative favours our solver):")
    lines = pairwise(rows, "ours_campaign_best", "ours_campaign_mean", "pt_here_best", "pt_here_mean",
                     "ours", "PT here")
    print("\n".join(lines) if lines else "  (no PT runs of ours yet)")

    print("\nour solver at the PT early-stop time vs the PT early-stop series on the same machine (same allowance as the "
          "PT used; negative favours our solver):")
    lines = [x for x in pairwise(rows, "ours_early_stop_time_best", "ours_early_stop_time_mean", "pt_here_best",
                                 "pt_here_mean", "ours@early-stop time", "PT here") if "[trigger]" in x]
    print("\n".join(lines) if lines else "  (no re-run at the early-stop time yet)")

    print("\nour campaign vs PT published (the comparison of the main campaigns, restricted to these instances):")
    lines = pairwise(rows, "ours_campaign_best", "ours_campaign_mean", "pt_pub_best", "pt_pub_mean",
                     "ours", "PT published")
    print("\n".join(lines) if lines else "  (nothing to compare)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
