"""Run the PT of the authors (calmels_pt_brkga_git/PT-FMS, published configuration, sources unchanged)
on a
10% sample of a benchmark on the current machine, ten runs per instance, writing one log per run and
a
run manifest with the machine, the binary hash and the flags.
"""
from __future__ import annotations

import argparse
import csv
import datetime as _dt
import hashlib
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pt_common import (BIN_DIR, PT_FMS, CONFIGS, DEFAULT_MACHINE, DEFAULT_OBJECTIVES, DEFAULT_SAMPLE, EXE,
                       EXPECTED_THREADS, PROBLEMS, RESULTS, ROOT, SAMPLE_MANIFESTS, SMOKE, objectives_of,
                       parse_log, pt_input_name, pt_input_text, published_log, read_manifest)


def cpu_model() -> str:
    """Return the processor model of the machine."""
    try:
        for line in Path("/proc/cpuinfo").read_text(errors="replace").splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def sha256(path: Path) -> str:
    """Return the SHA-256 of a file."""
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:16]


def command_flags(cfg: dict, smoke: bool, stop: str = "full") -> list:
    """Flags of a configuration. stop='full': as published (every run performs the PTL exchanges; --STOP_PTL equal
    to --PTL). stop='trigger': the default of the sources in calmels_pt_brkga_git (no --STOP_PTL: the run ends after
    0.1*PTL exchanges without improvement), kept only to show the effect of that early stop."""
    flags = list(cfg["flags"])
    if smoke:
        for key, value in cfg["smoke"].items():
            if key in flags:
                flags[flags.index(key) + 1] = value
    if stop == "trigger":
        if "--STOP_PTL" not in flags:
            raise SystemExit(f"{cfg['binary']}: this program has no stagnation stop; the 'trigger' arm does not exist for it")
        i = flags.index("--STOP_PTL")
        del flags[i:i + 2]
    return flags


def published_mean_seconds(problem: str, objective: str, stem: str) -> float:
    """Mean elapsed time of the ten published PT runs of an instance."""
    times = []
    for k in range(1, 11):
        log = parse_log(published_log(problem, objective, stem, k))
        if log:
            times.append(log["elapsed_ms"] / 1000.0)
    return statistics.mean(times) if times else float("nan")


def bind_manifest(dest: Path, manifest: dict) -> None:
    """Write the run manifest, or refuse to continue a folder written with a different binary or
    configuration.
    """
    path = dest / "pt_run_manifest.json"
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        keys = ("problem", "objective", "flags", "machine", "threads")
        if any(old.get(k) != manifest.get(k) for k in keys):
            raise SystemExit(f"{path} records a different configuration:\n  old {[old.get(k) for k in keys]}\n"
                             f"  new {[manifest.get(k) for k in keys]}\nUse another --machine label or folder.")
        if old.get("binary_sha256") != manifest.get("binary_sha256"):
            print(f"warning: binary differs from the one recorded in {path.name} "
                  f"({old.get('binary_sha256')} -> {manifest.get('binary_sha256')}); "
                  f"the new hash is appended to 'rebuilds'")
            old.setdefault("rebuilds", []).append(dict(binary_sha256=manifest["binary_sha256"],
                                                       at=manifest["created"]))
            path.write_text(json.dumps(old, indent=2), encoding="utf-8", newline="\n")
        return
    dest.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8", newline="\n")


def run_one(binary: Path, problem: str, row: dict, flags: list, dest: Path, run: int) -> dict:
    """Run the PT once on one instance in a temporary folder and keep its log."""
    target = dest / f"PT_{row['stem']}_r{run}.txt"
    tmp = Path(tempfile.mkdtemp(prefix=f"pt_{problem}_"))
    try:
        name = pt_input_name(problem, row)
        (tmp / name).write_text(pt_input_text(problem, row["path"]), encoding="utf-8", newline="\n")
        cmd = [str(binary), "./" + name] + flags
        started = time.time()
        proc = subprocess.run(cmd, cwd=tmp, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        wall = time.time() - started
        logs = sorted(tmp.glob("PT_*.txt"))
        if proc.returncode != 0 or len(logs) != 1:
            raise RuntimeError(f"{row['stem']} r{run}: return code {proc.returncode}, {len(logs)} PT_*.txt "
                               f"written; stderr: {proc.stderr.decode(errors='replace')[-500:]}")
        partial = target.with_suffix(".part")
        shutil.move(str(logs[0]), str(partial))
        os.replace(partial, target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    parsed = parse_log(target) or {}
    record = dict(instance=row["stem"], run=run, value=parsed.get("value"),
                  elapsed_ms=parsed.get("elapsed_ms"), wall_seconds=round(wall, 3),
                  finished_at=_dt.datetime.now().isoformat(timespec="seconds"))
    new = not (dest / "runs.csv").exists()
    with (dest / "runs.csv").open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(record))
        if new:
            writer.writeheader()
        writer.writerow(record)
    return record


def main(argv=None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description="Run the PT of the authors (calmels_pt_brkga_git/PT-FMS) on a 10 %% "
                                             "sample (evaluation or calibration) with the published configuration.")
    ap.add_argument("--problem", required=True, choices=PROBLEMS)
    ap.add_argument("--objective", default="",
                    help="comma-separated; rcpms/ipmtc: makespan; npm: makespan, tft, makespan_xlsx "
                         "(default: makespan for rcpms/ipmtc, makespan,tft for npm)")
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--limit", type=int, default=0, help="run only the first N pending executions")
    ap.add_argument("--machine", default="", help="label of this machine (default: minipc for rcpms/npm, "
                                                  "xeon for ipmtc); the folder is <sample>_instances_<machine>")
    ap.add_argument("--sample", choices=sorted(SAMPLE_MANIFESTS), default=DEFAULT_SAMPLE,
                    help="which 10 %% sample: evaluation (evaluation_instances/, the hardware campaign) or "
                         "calibration (calibration_instances/<problem>/ours)")
    ap.add_argument("--smoke", action="store_true",
                    help="short PTL/MCL, output in results/smoke/pt_<problem>/<objective>")
    ap.add_argument("--stop", choices=("full", "trigger"), default="full",
                    help="full (default): every run performs the PTL exchanges, as in the published runs; trigger: the "
                         "early stop of the repository sources (0.1*PTL exchanges without improvement), RCPMS and IPMTC "
                         "only, output folder <sample>_instances_<machine>_trigger")
    ap.add_argument("--dry-run", action="store_true", help="print the plan and the first commands, run nothing")
    ap.add_argument("--bin-dir", type=Path, default=BIN_DIR)
    args = ap.parse_args(argv)

    objectives = [o for o in args.objective.split(",") if o] or DEFAULT_OBJECTIVES[args.problem]
    for o in objectives:
        if (args.problem, o) not in CONFIGS:
            raise SystemExit(f"objective {o!r} not available for {args.problem}: {objectives_of(args.problem)}")
    machine = args.machine or DEFAULT_MACHINE[args.problem]
    threads = os.cpu_count() or 0
    rows = read_manifest(args.problem, args.sample)
    missing = [r["stem"] for r in rows if not r["path"].is_file()]
    if missing:
        raise SystemExit(f"{len(missing)} instances of the manifest not found, e.g. {missing[0]}")

    for objective in objectives:
        cfg = CONFIGS[(args.problem, objective)]
        binary = args.bin_dir / (cfg["binary"] + EXE)
        flags = command_flags(cfg, args.smoke, args.stop)
        suffix = "_trigger" if args.stop == "trigger" else ""
        if args.smoke:
            dest = SMOKE / f"pt_{args.problem}{suffix}" / objective
        else:
            dest = RESULTS[args.problem] / f"{args.sample}_instances_{machine}{suffix}" / objective
            expected = EXPECTED_THREADS.get(machine)
            if expected and expected != threads:
                if not args.machine:
                    raise SystemExit(f"refusing: --problem {args.problem} is meant for the {machine} "
                                     f"({expected} hardware threads) but this computer reports {threads}. "
                                     f"Run it on the {machine}, or pass --machine <label> explicitly to "
                                     f"record the runs under {args.sample}_instances_<label>.")
                print(f"warning: machine label {machine!r} expects {expected} hardware threads, "
                      f"this computer reports {threads}")
        tasks = [(k, r) for k in range(1, args.runs + 1) for r in rows]
        pending = [(k, r) for k, r in tasks if not (dest / f"PT_{r['stem']}_r{k}.txt").exists()]
        if args.limit:
            pending = pending[:args.limit]
        done = sum(1 for k, r in tasks if (dest / f"PT_{r['stem']}_r{k}.txt").exists())
        print(f"[{args.problem}/{objective}] {len(rows)} instances x {args.runs} runs; done {done}, "
              f"pending now {len(pending)}")
        print(f"  binary {binary}{'' if binary.exists() else '  (NOT BUILT: run build_pt.sh)'}")
        print(f"  flags  {' '.join(flags)}   (stop: {args.stop})")
        print(f"  output {dest}")
        print(f"  hardware threads here {threads} (the PT uses a pool of this many threads; not changed)")
        if args.dry_run:
            est = {}
            for _, r in pending:
                if r["stem"] not in est:
                    est[r["stem"]] = published_mean_seconds(args.problem, objective, r["stem"])
            total = sum(est[r["stem"]] for _, r in pending if est[r["stem"]] == est[r["stem"]])
            print(f"  published PT wall clock of the pending runs (authors' Xeon): {total / 3600:.2f} h")
            for k, r in pending[:3]:
                print(f"  e.g. (cwd = temporary folder) {binary.name} ./{pt_input_name(args.problem, r)} "
                      f"{' '.join(flags)}   -> PT_{r['stem']}_r{k}.txt")
            print("  dry run: nothing executed")
            continue
        if not binary.exists():
            raise SystemExit(f"{binary} not found: run hardware_experiments/pt_reference/build_pt.py first")
        src_dir = {"mainRCPMS": PT_FMS / "RCPMS" / "source", "mainIPMTC": PT_FMS / "IPMTC" / "source",
                   "mainNPM_makespan": PT_FMS / "NPM" / "source" / "makespan", "mainNPM": PT_FMS / "NPM" / "source"}[cfg["binary"]]
        newest = max(f.stat().st_mtime for f in src_dir.rglob("*") if f.is_file())
        if binary.stat().st_mtime < newest:
            raise SystemExit(f"{binary.name} is older than the sources in {src_dir.relative_to(ROOT).as_posix()}: "
                             f"run hardware_experiments/pt_reference/build_pt.py first")
        if not pending:
            continue
        bind_manifest(dest, dict(
            problem=args.problem, objective=objective, binary=binary.name, binary_sha256=sha256(binary),
            flags=flags, stop=args.stop, smoke=args.smoke, machine=machine, threads=threads, cpu=cpu_model(),
            platform=platform.platform(), python=platform.python_version(),
            published_logs=cfg["published"], evidence=cfg["evidence"],
            sample=args.sample, manifest=SAMPLE_MANIFESTS[args.sample][args.problem].relative_to(ROOT).as_posix(),
            created=_dt.datetime.now().isoformat(timespec="seconds")))
        for i, (k, r) in enumerate(pending, 1):
            rec = run_one(binary, args.problem, r, flags, dest, k)
            print(f"[{i}/{len(pending)}] {r['stem'][:48]:48s} r{k:<2d} value={rec['value']}  "
                  f"elapsed={rec['elapsed_ms']} ms", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
