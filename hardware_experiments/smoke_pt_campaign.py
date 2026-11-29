#!/usr/bin/env python3
"""Pre-flight of the hardware campaign (PT of the authors on the machine of each of our campaigns).

Run it on the machine where the campaign will run, from anywhere (paths are resolved from this file):

    python hardware_experiments/smoke_pt_campaign.py            # full pre-flight: checks, one short PT per problem, validation, plan
    python hardware_experiments/smoke_pt_campaign.py --plan     # checks and plan only, runs no PT
    python hardware_experiments/smoke_pt_campaign.py --build    # also compile the PT binaries first (needs bash + g++)

The machine is detected from the hardware thread count (16 -> mini-PC: RCPMS and SSP-NPM; 44 -> Xeon: IPMTC);
pass --machine minipc|xeon to override the detection (the campaign commands themselves still refuse a mismatch
unless --machine is given to run_pt.py, see pt_reference/README.md). Exit status 0 = GO, 1 = NO-GO.

What it does, in order:
  1. evaluation_instances/make_evaluation_split.py --check   (the committed sample is the one described)
  2. PT binaries present in pt_reference/bin (or --build)
  3. for each problem of this machine: run_pt.py --smoke --limit 1 (fresh smoke folder), then
     validate_pt_log.py on the smoke log (RCPMS, IPMTC) or the 'Best sol' and feasibility check (SSP-NPM)
  4. run_pt.py --dry-run for each problem: pending runs and published PT hours
  5. parse_pt_logs.py --include-smoke on the smoke logs
  6. prints GO / NO-GO and the exact campaign commands for this machine
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "pt_reference"))
from pt_common import (BIN_DIR, CONFIGS, DEFAULT_MACHINE, EXE, EXPECTED_THREADS, ROOT, RUN_RE, SMOKE, npm_log_valid, parse_log,  # noqa: E402
                       read_manifest)

PY = sys.executable
PT_REF = HERE / "pt_reference"
PROBLEMS_OF = {"minipc": ["rcpms"], "xeon": ["ipmtc"]}
OBJECTIVES_OF = {"rcpms": ["makespan"], "ipmtc": ["makespan"], "npm": ["makespan", "tft"]}
MACHINE_NAME = {"minipc": "mini-PC (Ryzen 7 5700, 16 threads)", "xeon": "Xeon E5-2696 v4 (22 cores, 44 threads)"}


def rel(p: Path) -> str:
    """Return a path relative to the repository root when possible."""
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)


def run(cmd, cwd=ROOT, capture=False):
    """Run a command, echoing it, and return the completed process."""
    print("$ " + " ".join(str(c) for c in cmd), flush=True)
    res = subprocess.run([str(c) for c in cmd], cwd=str(cwd), text=True,
                         stdout=subprocess.PIPE if capture else None, stderr=subprocess.STDOUT if capture else None)
    if capture and res.stdout:
        print(res.stdout.rstrip())
    return res


class Report:
    """Collector of OK, FAIL and WARN items of the pre-flight check."""
    def __init__(self):
        """Start an empty report."""
        self.items = []

    def ok(self, msg):
        """Record and print a passed check."""
        self.items.append(("OK", msg)); print(f"  [OK]    {msg}")

    def fail(self, msg):
        """Record and print a failed check."""
        self.items.append(("FAIL", msg)); print(f"  [FAIL]  {msg}")

    def warn(self, msg):
        """Record and print a warning."""
        self.items.append(("WARN", msg)); print(f"  [WARN]  {msg}")

    @property
    def go(self):
        """Tell whether no check failed."""
        return not any(s == "FAIL" for s, _ in self.items)


def detect_machine(label: str, rep: Report) -> str:
    """Return the machine label from the argument or the thread count."""
    threads = os.cpu_count() or 0
    if label:
        exp = EXPECTED_THREADS.get(label)
        (rep.ok if exp == threads else rep.warn)(f"machine {label!r} given; this computer reports {threads} hardware "
                                                 f"threads (expected {exp})")
        return label
    for m, t in EXPECTED_THREADS.items():
        if t == threads:
            rep.ok(f"machine detected: {m} ({threads} hardware threads)")
            return m
    rep.fail(f"this computer reports {threads} hardware threads, which is neither the mini-PC (16) nor the Xeon (44); "
             f"pass --machine minipc|xeon")
    return ""


def check_sample(rep: Report):
    """Check the evaluation sample with make_evaluation_split.py --check."""
    res = run([PY, ROOT / "evaluation_instances" / "make_evaluation_split.py", "--check"], capture=True)
    (rep.ok if res.returncode == 0 else rep.fail)("evaluation sample check (make_evaluation_split.py --check)")
    for p in ("rcpms", "ipmtc", "npm"):
        rows = read_manifest(p, "evaluation")
        missing = [r["stem"] for r in rows if not r["path"].is_file()]
        (rep.ok if not missing else rep.fail)(f"{p}: {len(rows)} evaluation instances on disk"
                                              + (f"; missing e.g. {missing[0]}" if missing else ""))


def check_binaries(problems, rep: Report, build: bool):
    """Check (and optionally build) the PT binaries and harness2."""
    needed = sorted({CONFIGS[(p, o)]["binary"] for p in problems for o in OBJECTIVES_OF[p]} | {"harness2"})
    missing = [b for b in needed if not (BIN_DIR / (b + EXE)).is_file()]
    if missing and build:
        res = run([PY, PT_REF / "build_pt.py"])
        (rep.ok if res.returncode == 0 else rep.fail)("build_pt.py")
        missing = [b for b in needed if not (BIN_DIR / (b + EXE)).is_file()]
    if missing:
        rep.fail(f"PT binaries missing in {rel(BIN_DIR)}: {', '.join(missing)}  -> python "
                 f"hardware_experiments/pt_reference/build_pt.py  (needs g++/clang++ or  pip install ziglang)")
    else:
        rep.ok(f"PT binaries present: {', '.join(needed)}")
    return not missing


def smoke_problem(problem: str, rep: Report):
    """One short PT run per objective into a fresh smoke folder, then validation of the log."""
    smoke_dir = SMOKE / f"pt_{problem}"
    if smoke_dir.exists():
        # fresh smoke folder; on Windows/OneDrive a folder may refuse deletion (WinError 5): then remove the
        # old smoke logs and manifests file by file so run_pt.py re-runs them, and keep the folder
        def _onexc(func, path, exc):
            """Error handler of the cleanup of temporary folders."""
            try:
                os.chmod(path, 0o700)
                func(path)
            except OSError:
                pass
        try:
            shutil.rmtree(smoke_dir, onexc=_onexc) if sys.version_info >= (3, 12) else shutil.rmtree(smoke_dir, onerror=lambda f, p_, e: _onexc(f, p_, e))
        except OSError:
            pass
        if smoke_dir.exists():
            for old in list(smoke_dir.rglob("PT_*.txt")) + list(smoke_dir.rglob("runs.csv")) + list(smoke_dir.rglob("pt_run_manifest.json")):
                try:
                    old.unlink()
                except OSError as err:
                    rep.warn(f"{problem}: could not delete old smoke file {rel(old)} ({err.strerror}); run_pt.py will skip it")
    for objective in OBJECTIVES_OF[problem]:
        res = run([PY, PT_REF / "run_pt.py", "--problem", problem, "--objective", objective, "--smoke", "--limit", "1"])
        if res.returncode != 0:
            rep.fail(f"{problem}/{objective}: smoke PT run failed (exit {res.returncode})")
            continue
        logs = sorted((smoke_dir / objective).glob("PT_*_r1.txt"))
        if not logs:
            rep.fail(f"{problem}/{objective}: no smoke log written in {rel(smoke_dir / objective)}")
            continue
        log = logs[0]
        text = log.read_text(encoding="utf-8", errors="replace")
        if problem in ("rcpms", "ipmtc"):
            res = run([PY, PT_REF / "validate_pt_log.py", log], capture=True)
            ok = res.returncode == 0 and re.search(r"\bOK\b", res.stdout or "")
            (rep.ok if ok else rep.fail)(f"{problem}/{objective}: harness2 re-evaluation of the smoke schedule "
                                         f"({rel(log)})")
        else:
            parsed = parse_log(log)
            m = RUN_RE.match(log.name)
            feasible = parsed is not None and m is not None and npm_log_valid(parsed, m.group("stem"))
            best = re.search(r"Best sol", text) is not None
            (rep.ok if feasible and best else rep.fail)(f"{problem}/{objective}: smoke log has 'Best sol' and its "
                                                        f"schedule is feasible against the instance file ({rel(log)})")
        if not re.search(r"Elapsed time was", text):
            rep.warn(f"{problem}/{objective}: 'Elapsed time was' not found in the smoke log; parse_pt_logs.py will "
                     f"not get the elapsed time")
        manifest = smoke_dir / objective / "pt_run_manifest.json"
        (rep.ok if manifest.is_file() else rep.fail)(f"{problem}/{objective}: pt_run_manifest.json written")


def plan_problem(problem: str, rep: Report, machine_given: str):
    """Print the dry-run plan of the campaign of a problem."""
    cmd = [PY, PT_REF / "run_pt.py", "--problem", problem, "--dry-run"]
    if machine_given:
        cmd += ["--machine", machine_given]   # dry run only: lets the plan print on a computer with another thread count
    res = run(cmd, capture=True)
    (rep.ok if res.returncode == 0 else rep.fail)(f"{problem}: dry run of the campaign command on this machine")


def analyze_smoke(rep: Report):
    """Parse the smoke logs into results/smoke."""
    res = run([PY, PT_REF / "parse_pt_logs.py", "--include-smoke", "--out-dir", ROOT / "results" / "smoke"], capture=True)
    (rep.ok if res.returncode == 0 else rep.warn)("parse_pt_logs.py --include-smoke")


def campaign_commands(machine: str):
    """Return the commands to run the campaign on a machine."""
    lines = [f"# {MACHINE_NAME[machine]} - one command, nothing else running; stop and re-run it at any time, it resumes",
             "python hardware_experiments/run_pt_campaign.py            # "
             + " then ".join(f"{p}" for p in PROBLEMS_OF[machine])
             + " -> results/<problem>/pt/evaluation_instances_" + machine + "/",
             "python hardware_experiments/run_pt_campaign.py --status   # progress at any time",
             "python hardware_experiments/pt_reference/parse_pt_logs.py && python hardware_experiments/hardware_control.py   # when complete"]
    return "\n".join(lines)


def main(argv=None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--machine", default="", choices=["", "minipc", "xeon"], help="override the thread-count detection")
    ap.add_argument("--plan", action="store_true", help="checks and dry runs only; no PT is executed")
    ap.add_argument("--build", action="store_true", help="run pt_reference/build_pt.py first if binaries are missing")
    ap.add_argument("--problem", default="", help="restrict to one problem of this machine (rcpms, ipmtc, npm)")
    args = ap.parse_args(argv)

    rep = Report()
    print("== 1. machine ==")
    machine = detect_machine(args.machine, rep)
    if not machine:
        print("\nNO-GO"); return 1
    problems = PROBLEMS_OF[machine]
    if args.problem:
        if args.problem not in problems:
            rep.fail(f"{args.problem} does not run on the {machine} in this campaign (here: {', '.join(problems)})")
            print("\nNO-GO"); return 1
        problems = [args.problem]
    print(f"  problems on this machine: {', '.join(problems)}")
    if machine == "xeon":
        print("  reminder: start only after the IPMTC 200-job campaign (ipmtc_10runs_200jobs) has finished on the Xeon")

    print("\n== 2. evaluation sample ==")
    check_sample(rep)

    print("\n== 3. PT binaries ==")
    have_bin = check_binaries(problems, rep, args.build)

    if not args.plan and have_bin:
        print("\n== 4. smoke PT runs (short MCL/PTL, one instance, results/smoke/pt_<problem>/) ==")
        for p in problems:
            smoke_problem(p, rep)
    elif not args.plan:
        rep.warn("smoke runs skipped: binaries missing")

    print("\n== 5. campaign plan on this machine (dry run) ==")
    for p in problems:
        plan_problem(p, rep, args.machine)

    if not args.plan and have_bin:
        print("\n== 6. parse and analyse the smoke logs ==")
        analyze_smoke(rep)

    print("\n== summary ==")
    for status, msg in rep.items:
        print(f"  {status:5s} {msg}")
    print("\n" + ("GO" if rep.go else "NO-GO") + f" for the {machine} campaign")
    print("\n" + campaign_commands(machine))
    return 0 if rep.go else 1


if __name__ == "__main__":
    raise SystemExit(main())
