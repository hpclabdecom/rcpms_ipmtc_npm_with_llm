"""Tables of the BRKGA+VND hardware control (run_brkga.py).

For every set, objective and group, over the instances whose runs are complete:
  * BRKGA+VND here against the published runs of the same instances (values and elapsed time);
  * on SSP-NPM-II, PX-EO (runs 1..n of its campaign on the same machine, n = runs of BRKGA+VND here) against
    BRKGA+VND here: relative difference of the per-instance mean and best, percentile bootstrap interval over
    instances (significance_tests.bootstrap_ci), and the count of instances with lower, equal and higher best;
  * on SSP-NPM-I, the runs of BRKGA+VND here against the optima proved by our exact search.
A negative difference means the first method named has the lower value.

    python3 report_brkga.py [--machine minipc] [--dir <folder with runs.jsonl>]
"""
from __future__ import annotations

import argparse, csv, json, statistics as st, sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
from significance_tests import bootstrap_ci          # noqa: E402
from run_brkga import RUNS, PUBLISHED                # noqa: E402

PXEO = ROOT / "results" / "npm" / "ssp-npm-set-ii" / "full_16w_minipc"
EXACT = ROOT / "results" / "npm" / "ssp-npm-set-i" / "full_16w_minipc" / "w16_3600"
FOLDER = {"fmax": "makespan", "tft": "tft"}
LIMIT = 3600.0


def group(stem: str) -> str:
    """Return the m/j/t group of an instance stem."""
    return "/".join(p.split("=")[1] for p in stem.split("_")[1:4])


def number(stem: str) -> int:
    """Return the instance number of a stem."""
    return int(stem.split("_")[0][3:])


def pct(diffs) -> str:
    """Summarize relative differences: mean and counts."""
    if not diffs:
        return "n/a"
    lo, hi = bootstrap_ci(diffs)
    return f"{100 * st.mean(diffs):+.3f} % [{100 * lo:+.3f}, {100 * hi:+.3f}]"


def main():
    """Command-line entry point: write report_by_group.csv and report_per_instance.csv."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--machine", default="minipc")
    ap.add_argument("--dir", default="")
    a = ap.parse_args()
    out = Path(a.dir) if a.dir else ROOT / "results" / "npm" / "brkga" / f"evaluation_instances_{a.machine}"
    here, invalid, disagree = defaultdict(dict), 0, 0
    for line in (out / "runs.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if not r["valid"]:
            invalid += 1
            continue
        disagree += not r.get("agrees")
        here[(r["set"], r["objective"], r["instance"])][r["run"]] = r      # a later valid record of a run replaces an earlier one
    pub = defaultdict(list)
    with PUBLISHED.open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            pub[(r["set"], r["objective"], r["instance"])].append((float(r["value"]), float(r["seconds"])))
    optimum = {}
    for obj in ("fmax", "tft"):
        f = EXACT / f"setI_{obj}_final.jsonl"
        if f.exists():
            for r in map(json.loads, f.read_text(encoding="utf-8").splitlines()):
                if r["status"] == "OPT":
                    optimum[(obj, r["instance"])] = r["best"]

    rows, per_instance, incomplete = [], [], 0
    cells = defaultdict(list)
    for key, runs in sorted(here.items()):
        s, o, stem = key
        if set(runs) != set(range(1, RUNS[o] + 1)):
            incomplete += 1
            continue
        v = [runs[k]["value"] for k in sorted(runs)]
        t = [runs[k]["seconds_program"] or runs[k]["seconds_wall"] for k in sorted(runs)]
        p = pub[key]
        rec = dict(set=s, objective=o, group=group(stem), instance=stem, runs=len(v), here_best=min(v), here_mean=st.mean(v),
                   here_seconds=st.mean(t), here_at_limit=sum(x >= LIMIT for x in t),
                   here_generations=st.mean(runs[k]["generations"] or 0 for k in runs),
                   pub_best=min(x[0] for x in p), pub_mean=st.mean(x[0] for x in p), pub_seconds=st.mean(x[1] for x in p),
                   pub_at_limit=sum(x[1] >= LIMIT for x in p), pub_runs=len(p), pxeo_best="", pxeo_mean="", pxeo_seconds="", optimum="")
        if s == "II":
            px = []
            for k in range(1, RUNS[o] + 1):
                f = PXEO / FOLDER[o] / f"px-eo6_{stem}_r{k}.json"
                if f.exists():
                    d = json.loads(f.read_text(encoding="utf-8"))
                    px.append((d["value"], d["wall_seconds"]))
            if len(px) == RUNS[o]:
                rec.update(pxeo_best=min(x[0] for x in px), pxeo_mean=st.mean(x[0] for x in px), pxeo_seconds=st.mean(x[1] for x in px))
        else:
            rec["optimum"] = optimum.get((o, number(stem)), "")
            rec["runs_at_optimum"] = sum(x == rec["optimum"] for x in v) if rec["optimum"] != "" else ""
        per_instance.append(rec)
        cells[(s, o, rec["group"])].append(rec)
        cells[(s, o, "all")].append(rec)

    print(f"folder: {out}")
    print(f"instances with all runs: {len(per_instance)}; incomplete (left out): {incomplete}; "
          f"runs without a feasible schedule: {invalid}; runs whose value differs from the program's: {disagree}\n")
    for s in ("I", "II"):
        for o in ("tft", "fmax"):
            keys = [k for k in cells if k[0] == s and k[1] == o]
            keys.sort(key=lambda k: (k[2] == "all", [int(x) for x in k[2].split("/")] if k[2] != "all" else []))
            if not keys:
                continue
            print(f"SSP-NPM-{s} {o}: BRKGA+VND here ({RUNS[o]} runs) and published (10 runs), means over instances")
            print(f"  {'group':>9s} {'n':>3s} {'here best':>10s} {'here mean':>10s} {'pub best':>10s} {'pub mean':>10s} "
                  f"{'here s':>7s} {'pub s':>7s} {'runs at 3600 s here':>20s} {'published':>10s}")
            for k in keys:
                c = cells[k]
                m = lambda f: st.mean(r[f] for r in c)
                row = dict(set=s, objective=o, group=k[2], instances=len(c), here_best=round(m("here_best"), 2), here_mean=round(m("here_mean"), 2),
                           pub_best=round(m("pub_best"), 2), pub_mean=round(m("pub_mean"), 2), here_seconds=round(m("here_seconds"), 1),
                           pub_seconds=round(m("pub_seconds"), 1), here_generations=round(m("here_generations"), 1),
                           here_runs_at_limit=f"{sum(r['here_at_limit'] for r in c)}/{sum(r['runs'] for r in c)}",
                           pub_runs_at_limit=f"{sum(r['pub_at_limit'] for r in c)}/{sum(r['pub_runs'] for r in c)}",
                           here_vs_pub_mean=pct([(r["here_mean"] - r["pub_mean"]) / r["pub_mean"] for r in c]))
                print(f"  {k[2]:>9s} {len(c):3d} {row['here_best']:10.2f} {row['here_mean']:10.2f} {row['pub_best']:10.2f} {row['pub_mean']:10.2f} "
                      f"{row['here_seconds']:7.0f} {row['pub_seconds']:7.0f} {row['here_runs_at_limit']:>20s} {row['pub_runs_at_limit']:>10s}")
                px = [r for r in c if r["pxeo_mean"] != ""]
                if px:
                    row.update(pxeo_instances=len(px), pxeo_best=round(st.mean(r["pxeo_best"] for r in px), 2),
                               pxeo_mean=round(st.mean(r["pxeo_mean"] for r in px), 2), pxeo_seconds=round(st.mean(r["pxeo_seconds"] for r in px), 1),
                               pxeo_vs_here_mean=pct([(r["pxeo_mean"] - r["here_mean"]) / r["here_mean"] for r in px]),
                               pxeo_vs_here_best=pct([(r["pxeo_best"] - r["here_best"]) / r["here_best"] for r in px]),
                               pxeo_lower_equal_higher_best="/".join(str(sum(f(r) for r in px)) for f in (
                                   lambda r: r["pxeo_best"] < r["here_best"], lambda r: r["pxeo_best"] == r["here_best"], lambda r: r["pxeo_best"] > r["here_best"])))
                opt = [r for r in c if r.get("optimum", "") != ""]
                if opt:
                    row.update(optimum_instances=len(opt), best_equals_optimum=sum(r["here_best"] == r["optimum"] for r in opt),
                               runs_at_optimum=f"{sum(r['runs_at_optimum'] for r in opt)}/{sum(r['runs'] for r in opt)}",
                               best_below_optimum=sum(r["here_best"] < r["optimum"] for r in opt))
                rows.append(row)
            print(f"  BRKGA+VND here vs published, per-instance mean, all groups: {rows[-1]['here_vs_pub_mean']}")
            if s == "II":
                print(f"\n  PX-EO (runs 1..{RUNS[o]} of the campaign, same machine) vs BRKGA+VND here")
                for row in [r for r in rows if r["set"] == s and r["objective"] == o and "pxeo_instances" in r]:
                    print(f"  {row['group']:>9s} {row['pxeo_instances']:3d}  PX-EO mean {row['pxeo_mean']:10.2f} in {row['pxeo_seconds']:6.0f} s   "
                          f"mean {row['pxeo_vs_here_mean']}   best {row['pxeo_vs_here_best']}   lower/equal/higher best {row['pxeo_lower_equal_higher_best']}")
            else:
                for row in [r for r in rows if r["set"] == s and r["objective"] == o and r["group"] == "all" and "optimum_instances" in r]:
                    print(f"  against the optima proved by our exact search: best equals the optimum on {row['best_equals_optimum']} of "
                          f"{row['optimum_instances']} instances, {row['runs_at_optimum']} runs at the optimum"
                          + (f"   !! {row['best_below_optimum']} below a proved optimum" if row["best_below_optimum"] else ""))
            print()
    for name, data in (("report_by_group.csv", rows), ("report_per_instance.csv", per_instance)):
        fields = list(dict.fromkeys(k for r in data for k in r))
        with (out / name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields, restval="")
            w.writeheader(); w.writerows(data)
        print("wrote", out / name)


if __name__ == "__main__":
    main()
