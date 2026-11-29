#!/usr/bin/env python3
"""The PT hardware campaign of this machine as one resumable command.

    python hardware_experiments/run_pt_campaign.py              # run everything this machine owes, in order; resumes
    python hardware_experiments/run_pt_campaign.py --status     # done / pending per (problem, objective), nothing runs
    python hardware_experiments/run_pt_campaign.py --dry-run    # plan and published hours, nothing runs

Mini-PC (16 hardware threads): RCPMS makespan, then SSP-NPM makespan, then SSP-NPM TFT (180 + 480 + 480 runs).
Xeon (44 hardware threads): IPMTC makespan (1,440 runs) - start only after the IPMTC 200-job campaign.

Every run performs the full PTL exchanges (the PT version of the published runs; folder evaluation_instances_<machine>).
`--stop trigger` runs instead the early-stop default of the repository sources (RCPMS and IPMTC only; folder
evaluation_instances_<machine>_trigger), kept to show the effect of that early stop on the mini-PC.

Each item is `pt_reference/run_pt.py --problem <p> --objective <o>`, which skips the logs already on disk and moves
a log into place only when its run has finished, so stopping the command (Ctrl-C, reboot, crash) loses at most the
run in progress; run the same command again and it continues. A crash of run_pt.py is retried up to --max-retries
times per item (60 s pause); the campaign stops only when every item is complete or an item keeps failing.
A lock file (results/.pt_campaign_<machine>.lock) prevents two copies from running at once on the same machine.
Progress is appended to results/pt_campaign_<machine>.log.

Pre-flight first: python hardware_experiments/smoke_pt_campaign.py must end with GO.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "pt_reference"))
from pt_common import BIN_DIR, CONFIGS, DEFAULT_MACHINE, EXE, EXPECTED_THREADS, RESULTS, ROOT, read_manifest  # noqa: E402

PY = sys.executable
RUN_PT = HERE / "pt_reference" / "run_pt.py"
ITEMS = {  # in execution order
    "minipc": [("rcpms", "makespan")],
    "xeon": [("ipmtc", "makespan")],
}
RUNS = 10


def detect_machine(label: str) -> str:
    """Return the machine label (minipc or xeon) from the argument or the thread count."""
    threads = os.cpu_count() or 0
    if label:
        return label
    for m, t in EXPECTED_THREADS.items():
        if t == threads:
            return m
    raise SystemExit(f"this computer reports {threads} hardware threads: neither the mini-PC (16) nor the Xeon (44). "
                     f"The campaign runs on the machine of each problem; pass --machine only for a deliberate exception.")


def dest_dir(problem: str, objective: str, machine: str, stop: str = "full") -> Path:
    """Return the output folder of a problem, objective, machine and stopping rule."""
    return RESULTS[problem] / f"evaluation_instances_{machine}{'_trigger' if stop == 'trigger' else ''}" / objective


def status(problem: str, objective: str, machine: str, stop: str = "full"):
    """Count completed runs of a campaign."""
    rows = read_manifest(problem, "evaluation")
    dest = dest_dir(problem, objective, machine, stop)
    done = sum(1 for k in range(1, RUNS + 1) for r in rows if (dest / f"PT_{r['stem']}_r{k}.txt").exists())
    return done, len(rows) * RUNS - done, dest


def log_line(path: Path, text: str):
    """Append a time-stamped line to the campaign log."""
    stamp = dt.datetime.now().isoformat(timespec="seconds")
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"{stamp} {text}\n")
    print(f"[{stamp}] {text}", flush=True)


def main(argv=None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--machine", default="", choices=["", "minipc", "xeon"],
                    help="override the thread-count detection (passed on to run_pt.py; deliberate exceptions only)")
    ap.add_argument("--status", action="store_true", help="print done / pending per item and exit")
    ap.add_argument("--dry-run", action="store_true", help="print the plan of each item (run_pt.py --dry-run) and exit")
    ap.add_argument("--max-retries", type=int, default=5, help="consecutive failures tolerated per item (default 5)")
    ap.add_argument("--force", action="store_true", help="ignore an existing lock file (after a crash that left it behind)")
    ap.add_argument("--stop", choices=("full", "trigger"), default="full",
                    help="full (default): PTL exchanges in every run; trigger: the early stop of the repository sources "
                         "(RCPMS/IPMTC items only), folder evaluation_instances_<machine>_trigger")
    args = ap.parse_args(argv)

    machine = detect_machine(args.machine)
    items = ITEMS[machine]
    if args.stop == "trigger":
        items = [(p, o) for p, o in items if p != "npm"]   # the SSP-NPM programs have no stagnation stop
    results_dir = ROOT / "results"
    results_dir.mkdir(exist_ok=True)
    tag = f"{machine}_trigger" if args.stop == "trigger" else machine
    log_path = results_dir / f"pt_campaign_{tag}.log"
    lock = results_dir / f".pt_campaign_{tag}.lock"

    print(f"machine: {machine} ({os.cpu_count()} hardware threads); stop: {args.stop}; items: "
          + ", ".join(f"{p}/{o}" for p, o in items))
    total_pending = 0
    for problem, objective in items:
        done, pending, dest = status(problem, objective, machine, args.stop)
        total_pending += pending
        binary = BIN_DIR / (CONFIGS[(problem, objective)]["binary"] + EXE)
        print(f"  {problem}/{objective}: done {done}, pending {pending}  -> {dest.relative_to(ROOT).as_posix()}"
              + ("" if binary.exists() else f"   (binary {binary.name} NOT BUILT)"))
    if args.status:
        return 0
    if args.dry_run:
        for problem, objective in items:
            cmd = [PY, RUN_PT, "--problem", problem, "--objective", objective, "--dry-run", "--stop", args.stop]
            if args.machine:
                cmd += ["--machine", args.machine]
            subprocess.run([str(c) for c in cmd], cwd=str(ROOT))
        return 0
    if total_pending == 0:
        print("nothing pending: the campaign of this machine is complete")
        return 0
    if machine == "xeon":
        print("reminder: the Xeon campaign starts only after the IPMTC 200-job campaign has finished there")

    if lock.exists() and not args.force:
        raise SystemExit(f"lock file {lock} exists: another copy may be running on this machine. "
                         f"If it is not (crash, reboot), re-run with --force.")
    lock.write_text(f"pid {os.getpid()} started {dt.datetime.now().isoformat(timespec='seconds')}\n", encoding="utf-8")
    log_line(log_path, f"campaign start on {machine}: pending {total_pending} runs")
    try:
        for problem, objective in items:
            failures = 0
            while True:
                done, pending, dest = status(problem, objective, machine, args.stop)
                if pending == 0:
                    log_line(log_path, f"{problem}/{objective}: complete ({done} logs in {dest.relative_to(ROOT).as_posix()})")
                    break
                log_line(log_path, f"{problem}/{objective}: starting run_pt.py, pending {pending}")
                cmd = [PY, RUN_PT, "--problem", problem, "--objective", objective, "--runs", str(RUNS), "--stop", args.stop]
                if args.machine:
                    cmd += ["--machine", args.machine]
                code = subprocess.run([str(c) for c in cmd], cwd=str(ROOT)).returncode
                if code == 0:
                    continue   # loop once more to confirm nothing is pending
                failures += 1
                log_line(log_path, f"{problem}/{objective}: run_pt.py exited with {code} (failure {failures}/{args.max_retries})")
                if failures >= args.max_retries:
                    log_line(log_path, f"{problem}/{objective}: giving up after {failures} consecutive failures; "
                                       f"fix the cause and run this command again")
                    return 1
                time.sleep(60)
        log_line(log_path, "campaign complete on this machine; next: parse_pt_logs.py and hardware_control.py")
        return 0
    except KeyboardInterrupt:
        log_line(log_path, "interrupted by the user; run the same command again to resume")
        return 130
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
