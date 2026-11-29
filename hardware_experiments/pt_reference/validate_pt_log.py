"""Re-evaluate the schedule written in a PT log (RCPMS or IPMTC) with validator_PT/harness2."""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pt_common import BIN_DIR, EXE, PT_FMS, ROOT, RUN_RE, parse_log


def find_instance(problem: str, stem: str) -> Path:
    """Return the instance file of a stem."""
    if problem == "rcpms":
        return PT_FMS / "RCPMS" / "instance" / "RCPMSII" / stem
    hits = sorted((PT_FMS / "IPMTC" / "instance" / "ipmtc-ii").glob(f"*/{stem}.PMTC"))
    if not hits:
        raise SystemExit(f"instance {stem}.PMTC not found under PT-FMS/IPMTC/instance/ipmtc-ii")
    return hits[0]


def job_count(problem: str, instance: Path) -> int:
    """Return the number of jobs of an instance."""
    head = instance.read_text(encoding="utf-8").split("\n", 1)[0].split()
    return int(head[0]) if problem == "rcpms" else int(head[1])


def default_harness() -> Path:
    """Locate the harness2 executable."""
    for p in (BIN_DIR / ("harness2" + EXE), ROOT / "validator_PT" / ("harness2" + EXE)):
        if p.exists():
            return p
    raise SystemExit("harness2 not found: run build_pt.sh (or build it in validator_PT, see its README)")


def validate(log_path: Path, problem: str, instance: Path, harness: Path) -> bool:
    """Evaluate the logged schedule with harness2 and compare with the logged value."""
    log = parse_log(log_path)
    if not log or not log["machines"]:
        print(f"{log_path.name}: no schedule found in the log")
        return False
    perm, starts, ends = [], [], []
    for jobs in log["machines"]:
        starts.append(len(perm))
        perm.extend(jobs)
        ends.append(len(perm))
    n = job_count(problem, instance)
    if sorted(perm) != list(range(n)):
        print(f"{log_path.name}: the machines do not hold a permutation of the {n} jobs")
        return False
    with tempfile.TemporaryDirectory() as tmp:
        sol = Path(tmp) / "sol.txt"
        sol.write_text("\n".join(" ".join(map(str, v)) for v in (perm, starts, ends)) + "\n", newline="\n")
        out = subprocess.run([str(harness), problem, str(instance), str(sol)], capture_output=True, text=True)
    if out.returncode != 0 or not out.stdout.startswith("EVAL"):
        print(f"{log_path.name}: harness2 failed: {out.stdout.strip()} {out.stderr.strip()}")
        return False
    value = float(out.stdout.split()[1])
    ok = value == log["value"]
    print(f"{log_path.name}: log value {log['value']:.0f}, harness2 {out.stdout.strip()}, "
          f"{len(log['machines'])} machines, {n} jobs -> {'OK' if ok else 'MISMATCH'}")
    return ok


def main(argv=None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description="Re-evaluate the schedule written in a PT log (RCPMS or IPMTC) "
                                             "with validator_PT/harness2.")
    ap.add_argument("logs", nargs="+", type=Path)
    ap.add_argument("--problem", choices=("rcpms", "ipmtc"), default="")
    ap.add_argument("--harness", type=Path, default=None)
    args = ap.parse_args(argv)
    harness = args.harness or default_harness()
    good = True
    for log_path in args.logs:
        problem = args.problem or ("rcpms" if "RCPMS_Instance" in log_path.name else "ipmtc")
        m = RUN_RE.match(log_path.name)
        stem = m.group("stem") if m else log_path.name[3:-4]
        good &= validate(log_path, problem, find_instance(problem, stem), harness)
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
