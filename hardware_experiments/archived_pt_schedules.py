#!/usr/bin/env python3
"""Re-evaluation of the RCPMS-II schedules archived with the PT study.

Reads the logs of the ten PT run series released in repository FMS (calmels_pt_brkga_git/PT-FMS/RCPMS/result/exec_1 to
exec_10), decodes the machine sequences of every log, checks that each job appears exactly once, and recomputes the
makespan with opus5x_fable5x/rcpms/rcpms_core.evaluate (mold availability and setup rules of the reference evaluator).
Writes results/archived_by_instance/rcpms_pt_schedules.csv (one row per log: instance, run series, logged makespan,
recomputed makespan, coverage and agreement flags) and rcpms_pt_schedules_summary.csv (logs, logs with full coverage,
logs whose recomputed makespan equals the logged value, instances, and instances whose best feasible archived makespan
attains the workload-and-setup bound and the structural bound of structural_certificates_180.csv).

    python hardware_experiments/archived_pt_schedules.py            # writes the two files
    python hardware_experiments/archived_pt_schedules.py --check    # recomputes and compares with the stored files
"""
from __future__ import annotations

import argparse, csv, io, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "opus5x_fable5x" / "rcpms"))
from rcpms_core import evaluate, flatten, load_instance  # noqa: E402

LOGS = ROOT / "calmels_pt_brkga_git" / "PT-FMS" / "RCPMS" / "result"
INSTANCES = ROOT / "calmels_pt_brkga_git" / "PT-FMS" / "RCPMS" / "instance" / "RCPMSII"
BOUNDS = ROOT / "results" / "rcpms" / "fable5" / "full_16w_minipc" / "structural_certificates_180.csv"
OUT = ROOT / "results" / "archived_by_instance"
SERIES = range(1, 11)
LOGGED = re.compile(r"Melhor Solu.{1,3}o\s*:\s*(\d+)")
MACHINE = re.compile(r"^Maquina\s+(\d+)\s*:(.*)$", re.M)


def read_log(path):
    """Return the logged makespan and the machine sequences of a PT log, or None when a field is missing."""
    text = path.read_text(encoding="utf-8", errors="replace")
    logged = LOGGED.search(text)
    machines = [[int(x) for x in body.split()] for _, body in MACHINE.findall(text)]
    if not logged or not machines:
        return None
    return int(logged.group(1)), machines


def recompute(instance, machines):
    """Check job coverage and recompute the makespan of a decoded schedule."""
    jobs = sorted(j for seq in machines for j in seq)
    covered = jobs == list(range(instance["n"])) and len(machines) == instance["m"] and all(machines)
    if not covered:
        return False, None
    perm, cut_start, cut_end = flatten(machines, instance["n"])
    return True, int(evaluate(perm, cut_start, cut_end, instance))


def build():
    """Re-evaluate every archived log; return the per-log rows and the summary row."""
    with BOUNDS.open(newline="", encoding="utf-8") as fh:
        bounds = {r["stem"]: (int(r["lbase"]), int(r["lstruct"])) for r in csv.DictReader(fh)}
    logs, best = [], {}
    for path in sorted(INSTANCES.iterdir(), key=lambda p: int(re.search(r"Instance_(\d+)_", p.name).group(1))):
        instance = load_instance(str(path))
        for k in SERIES:
            log = LOGS / f"exec_{k}" / f"PT_{path.name}.txt"
            parsed = read_log(log) if log.exists() else None
            if parsed is None:
                continue
            logged, machines = parsed
            covered, value = recompute(instance, machines)
            logs.append(dict(instance=path.name, series=k, logged=logged, recomputed="" if value is None else value,
                             covered=int(covered), agrees=int(covered and value == logged)))
            if covered:
                best[path.name] = min(best.get(path.name, value), value)
    below = [s for s, v in best.items() if v < bounds[s][1]]
    if below:
        raise SystemExit(f"recomputed makespan below the structural bound: {below}")
    summary = [dict(logs=len(logs), covered=sum(r["covered"] for r in logs), agree=sum(r["agrees"] for r in logs),
                    instances=len(best), certified_base=sum(best[s] == bounds[s][0] for s in best),
                    certified_struct=sum(best[s] == bounds[s][1] for s in best))]
    return {"rcpms_pt_schedules.csv": logs, "rcpms_pt_schedules_summary.csv": summary}


def render(table):
    """Format a table as CSV text."""
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(table[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(table)
    return buffer.getvalue()


def main(argv=None):
    """Write the two files, or compare a fresh computation with the stored files."""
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
