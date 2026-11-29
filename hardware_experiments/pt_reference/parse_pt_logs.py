"""Collect the PT logs (published and re-run here) into results/pt_runs.csv and results/pt_summary.csv.
"""
from __future__ import annotations

import argparse
import csv
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pt_common import (CONFIGS, PROBLEMS, PT_FMS, RESULTS, ROOT, RUN_RE, SMOKE, npm_eligibility, npm_instance_path,
                       objectives_of, parse_log, published_log, read_manifest)

FIELDS = ["problem", "objective", "instance", "run", "source", "value", "elapsed_ms", "replicas", "mcl", "ptl",
          "erro_sol", "violations", "valid", "log"]
# Validity of a PT run record. RCPMS and IPMTC schedules are checked separately with the authors' validator
# (validate_pt_log.py); for SSP-NPM the program's own capacity check (`Erro sol`) is recomputed here from the
# instance file (npm_eligibility): a record is valid when its schedule is a partition of the jobs and every job is
# on a machine whose magazine holds its tools. Invalid records are listed in pt_invalid_runs.csv and excluded from
# pt_summary.csv (best, mean, elapsed time); their elapsed times still appear in pt_runs.csv.


def row_of(problem, objective, instance, run, source, log_path: Path):
    """Build one CSV row from a PT log."""
    log = parse_log(log_path)
    if not log:
        return None
    try:
        rel = log_path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        rel = str(log_path)
    erro = log.get("erro_sol")
    violations, valid = 0, True
    if problem == "npm":
        inst = npm_instance_path(instance)
        if inst.is_file():
            chk = npm_eligibility(log, inst)
            violations = len(chk["violations"])
            valid = chk["partition_ok"] and violations == 0
        else:
            valid = not erro
        if erro and valid:
            valid = False          # flagged by the program and not cleared here: keep it out
    return dict(problem=problem, objective=objective, instance=instance, run=run, source=source,
                value=log["value"], elapsed_ms=log["elapsed_ms"], replicas=log.get("replicas"),
                mcl=log.get("mcl"), ptl=log.get("ptl"), erro_sol=erro if erro is not None else "",
                violations=violations, valid=int(valid), log=rel)


def published_rows(problem: str, objectives=None, sample: str = "evaluation"):
    """Rows of the published PT runs of the sample instances."""
    rows, missing = [], 0
    stems = [r["stem"] for r in read_manifest(problem, sample)]
    for objective in objectives or objectives_of(problem):
        for stem in stems:
            for k in range(1, 11):
                row = row_of(problem, objective, stem, k, "published", published_log(problem, objective, stem, k))
                if row:
                    rows.append(row)
                else:
                    missing += 1
    return rows, missing


def our_rows(problem: str, include_smoke: bool):
    """Rows of the PT runs made on our machines."""
    rows = []
    bases = [(RESULTS[problem], None)]
    if include_smoke:
        bases.append((SMOKE / f"pt_{problem}", "smoke"))
    for base, label in bases:
        if not base.is_dir():
            continue
        folders = [base] if label else [d for d in sorted(base.iterdir()) if d.is_dir()]
        for folder in folders:
            for objdir in sorted(d for d in folder.iterdir() if d.is_dir()):
                if (problem, objdir.name) not in CONFIGS:
                    continue
                for log in sorted(objdir.glob("PT_*_r*.txt")):
                    m = RUN_RE.match(log.name)
                    if m:
                        row = row_of(problem, objdir.name, m["stem"], int(m["run"]), label or folder.name, log)
                        if row:
                            rows.append(row)
    return rows


def infer(path: Path):
    """Infer problem, objective, machine and stopping rule from the path of a log."""
    parts = path.resolve().parts
    m = RUN_RE.match(path.name)
    if "PT-FMS" in parts:
        i = parts.index("PT-FMS")
        problem = parts[i + 1].lower()
        folder = "/".join(parts[i + 1:-1])
        run = int(re.search(r"exec_(\d+)", folder).group(1))
        objective = next(o for (p, o), c in CONFIGS.items()
                         if p == problem and re.fullmatch(c["published"].replace("{k}", r"\d+"), folder))
        return problem, objective, path.name[3:-4], run, "published"
    if not m:
        raise SystemExit(f"cannot interpret {path}: expected PT_<instance>_r<k>.txt")
    objective = path.parent.name
    parent = path.parent.parent.name
    problem = parent[3:] if parent.startswith("pt_") else next(p for p in PROBLEMS if p in parts)
    source = "smoke" if parent.startswith("pt_") else parent
    return problem, objective, m["stem"], int(m["run"]), source


def summarise(rows):
    """Per (problem, objective, instance, source): statistics over the VALID runs; runs_invalid counts the others."""
    groups = defaultdict(list)
    invalid = defaultdict(int)
    for r in rows:
        key = (r["problem"], r["objective"], r["instance"], r["source"])
        if r.get("valid", 1):
            groups[key].append(r)
        else:
            invalid[key] += 1
    pub = {k[:3]: v for k, v in groups.items() if k[3] == "published"}
    out = []
    for (p, o, i, s), v in sorted(groups.items()):
        values = [r["value"] for r in v]
        secs = [r["elapsed_ms"] / 1000 for r in v]
        rec = dict(problem=p, objective=o, instance=i, source=s, runs=len(v), runs_invalid=invalid.get((p, o, i, s), 0),
                   best=min(values), mean=round(statistics.mean(values), 3), mean_elapsed_s=round(statistics.mean(secs), 3))
        ref = pub.get((p, o, i))
        if ref:
            pv = [r["value"] for r in ref]
            ps = statistics.mean(r["elapsed_ms"] / 1000 for r in ref)
            rec.update(pub_runs=len(ref), pub_best=min(pv), pub_mean=round(statistics.mean(pv), 3),
                       pub_mean_elapsed_s=round(ps, 3), time_ratio=round(rec["mean_elapsed_s"] / ps, 4) if ps else "")
        out.append(rec)
    return out


def write(path: Path, rows, fields):
    """Write rows to CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main(argv=None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description="PT logs (ours and published) -> pt_runs.csv and pt_summary.csv")
    ap.add_argument("--problem", default="", help="comma-separated subset of rcpms,ipmtc,npm (default: all)")
    ap.add_argument("--files", nargs="*", type=Path, default=None,
                    help="parse only these logs (ours or published) instead of scanning the folders")
    ap.add_argument("--include-smoke", action="store_true", help="also read results/smoke/pt_<problem>")
    ap.add_argument("--sample", choices=("evaluation", "calibration"), default="evaluation",
                    help="which 10 %% sample the published rows cover (default: evaluation_instances/)")
    ap.add_argument("--out-dir", type=Path, default=None,
                    help="default: results/ (all logs) or results/smoke/pt_parse (with --files)")
    args = ap.parse_args(argv)
    if args.out_dir is None:
        args.out_dir = ROOT / "results" / "smoke" / "pt_parse" if args.files else ROOT / "results"

    rows = []
    if args.files:
        for f in args.files:
            p, o, i, k, s = infer(f)
            row = row_of(p, o, i, k, s, f)
            if row is None:
                print(f"no 'Elapsed time was' / objective line in {f}")
                continue
            rows.append(row)
    else:
        for p in [x for x in args.problem.split(",") if x] or list(PROBLEMS):
            pub, missing = published_rows(p, sample=args.sample)
            ours = our_rows(p, args.include_smoke)
            print(f"{p}: {len(pub)} published runs ({missing} missing), {len(ours)} runs of ours "
                  f"({', '.join(sorted({r['source'] + '/' + r['objective'] for r in ours})) or 'none yet'})")
            rows += pub + ours
    summary = summarise(rows)
    write(args.out_dir / "pt_runs.csv", rows, FIELDS)
    write(args.out_dir / "pt_summary.csv", summary,
          ["problem", "objective", "instance", "source", "runs", "runs_invalid", "best", "mean", "mean_elapsed_s",
           "pub_runs", "pub_best", "pub_mean", "pub_mean_elapsed_s", "time_ratio"])
    bad = [r for r in rows if not r.get("valid", 1)]
    write(args.out_dir / "pt_invalid_runs.csv", bad, FIELDS)
    print(f"{len(bad)} invalid run records excluded from the summaries -> {args.out_dir / 'pt_invalid_runs.csv'}")
    print(f"{len(rows)} runs -> {args.out_dir / 'pt_runs.csv'}; {len(summary)} rows -> "
          f"{args.out_dir / 'pt_summary.csv'}")
    for r in summary:
        if args.files or r["source"] != "published":
            print(f"  {r['problem']}/{r['objective']} {r['instance'][:40]} [{r['source']}] runs {r['runs']} "
                  f"best {r['best']:.0f} mean {r['mean']} time {r['mean_elapsed_s']} s"
                  + (f" | published best {r['pub_best']:.0f} time {r['pub_mean_elapsed_s']} s ratio "
                     f"{r['time_ratio']}" if 'pub_best' in r else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
