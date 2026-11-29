"""PX-EO at the BRKGA+VND time on SSP-NPM-I, on the mini-PC: the whole campaign as one resumable command.

Every run gets, as wall-clock allowance, the mean time of BRKGA+VND (Soares and Carvalho, 2024) on the group of the
instance (`results/npm/brkga_published_runs.csv`; 1.4 to 19 s), with the protocol of the PX-EO campaigns: 16 walkers,
master seed 20260910, every schedule re-evaluated before it is written. The question is whether the heuristic, within
that time, reaches the values the exact solver proved. Items, in this order:

  1. SSP-NPM-I, makespan, 160 instances x 10 runs
  2. SSP-NPM-I, total flow time, 160 instances x 10 runs

    python campanha_brkga_minipc.py --plan        # items, pending runs, nominal hours; writes nothing
    python campanha_brkga_minipc.py --rehearsal   # checks, two short runs into results/smoke, report on them; GO / NO-GO
    python campanha_brkga_minipc.py               # the campaign; stop it and run it again at any time
    python campanha_brkga_minipc.py --status      # progress
    python campanha_brkga_minipc.py --report      # comparison with the proved optima and with BRKGA+VND

Each item is one call of `campanha_final.py --set I --orcamento-ref brkga`, which skips the runs already on disk.
"""
from __future__ import annotations

import argparse, csv, hashlib, json, os, platform, re, shutil, statistics, subprocess, sys, time
from pathlib import Path

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path: sys.path.insert(0, _HERE)

import campanha_final as CF
from paths import ROOT, INST_I, BRKGA_CSV
from fable_eval import parse, evaluate
from campaign_common import load_valid_json

CF.REF_ORCAMENTO = "brkga"
ALGO = "px-eo6"
WORKERS = CF.WORKERS_PROTOCOLO
RUNS_SET_I = CF.RUNS_PROTOCOLO
ATTEMPTS = 5
SMOKE_TAG = "smoke_brkga_time"
RESULTS = Path(ROOT) / "results" / "npm"
LOG = RESULTS / "brkga_time_campaign_minipc.log"
LOCK = RESULTS / ".brkga_time_campaign.lock"
EXACT = RESULTS / "ssp-npm-set-i" / "full_16w_minipc" / "w16_3600"
OBJ_NAME = {"fmax": "makespan", "tft": "total flow time"}
INSTANCE_FINGERPRINT = {INST_I: "5441670809764704"}


def number(name: str) -> int:
    """Return the instance number of a file name."""
    return int(re.match(r"ins(\d+)_", name).group(1))


def items() -> list:
    """List the campaign items: Set-I makespan and TFT with ten runs each."""
    return [dict(conj="I", obj="fmax", select="todas", runs=RUNS_SET_I, label="Set-I makespan, 10 runs"),
            dict(conj="I", obj="tft", select="todas", runs=RUNS_SET_I, label="Set-I total flow time, 10 runs")]


def folder(conj: str, obj: str, smoke: bool = False) -> Path:
    """Return the output folder of an item."""
    tag = SMOKE_TAG if smoke else "brkga_time_16w_minipc"
    return CF.out_dir(obj, tag, conj)


def names_of(it: dict) -> list:
    """Return the instances of an item."""
    return CF.instancias(it["select"], it["conj"])


def records(dirp: Path) -> dict:
    """instance -> {run: record} of the valid run files of a folder."""
    out = {}
    for path in sorted(dirp.glob(f"{ALGO}_*.json")):
        rec = load_valid_json(path, CF.CAMPOS)
        if rec is not None: out.setdefault(rec["instance"], {})[rec["run"]] = rec
    return out


def pending(it: dict, have: dict) -> list:
    """List the pending (run, instance) pairs of an item."""
    return [(u, n) for u in range(1, it["runs"] + 1) for n in names_of(it) if u not in have.get(n, {})]


def allowance(it: dict, name: str) -> float:
    """Return the nominal budget of an instance: the published BRKGA+VND group time."""
    return CF.orcamento(it["obj"], name, None, it["conj"])


def log(msg: str) -> None:
    """Print a time-stamped message and append it to the log."""
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {msg}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as fh: fh.write(line + "\n")


def take_lock():
    """Refuses a second copy on the same machine. A lock that cannot be taken for any other reason is reported and
    does not stop the campaign."""
    import errno
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    fh = open(LOCK, "a+")
    try:
        if fh.tell() == 0 and os.path.getsize(LOCK) == 0:
            fh.write("lock\n"); fh.flush()
        if os.name == "nt":
            import msvcrt
            fh.seek(0); msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as e:
        if e.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK, getattr(errno, "EDEADLOCK", errno.EDEADLK)):
            raise SystemExit(f"another copy of this campaign is running on this machine (lock {LOCK}); "
                             "use --status to follow it. If no other copy is running, start it with --no-lock.")
        print(f"  note: the lock file could not be locked ({e}); make sure no other copy of the campaign is running",
              flush=True)
    return fh


def machine() -> str:
    """Describe the machine (host, processor, threads, system, Python)."""
    return f"{platform.node()}, {platform.processor() or platform.machine()}, {os.cpu_count()} hardware threads, " \
           f"{platform.system()} {platform.release()}, Python {platform.python_version()}"


def show_plan() -> float:
    """Print the runs on disk, pending runs and nominal hours of every item."""
    total = 0.0
    print(f"{'item':34s} {'runs':>11s} {'pending':>8s} {'nominal h':>10s}")
    for it in items():
        names, pend = names_of(it), pending(it, records(folder(it["conj"], it["obj"])))
        expected = len(names) * it["runs"]
        hours = sum(allowance(it, n) for _, n in pend) / 3600
        total += hours
        print(f"{it['label']:34s} {expected - len(pend):5d}/{expected:<5d} {len(pend):8d} {hours:10.1f}")
    print(f"{'pending in total':34s} {'':11s} {'':8s} {total:10.1f}  (allowances only; start-up and re-evaluation add "
          f"about 2 s per run)")
    return total


def run_item(it: dict, smoke: bool = False, extra=()) -> bool:
    """Run the campaign driver for one item in a subprocess."""
    cmd = [sys.executable, os.path.join(_HERE, "campanha_final.py"), "--set", it["conj"], "--obj", it["obj"],
           "--motor", "pxeo6", "--orcamento-ref", "brkga", "--select", it["select"], "--runs", str(it["runs"])]
    if smoke: cmd += ["--tag", SMOKE_TAG, "--limite", "1"]
    cmd += list(extra)
    return subprocess.run(cmd, cwd=_HERE).returncode == 0


def campaign(use_lock: bool = True) -> int:
    """Run all items in order."""
    problems = check_inputs()
    if problems:
        for p in problems: print("  !! " + p)
        raise SystemExit("NO-GO: fix the points above")
    if (os.cpu_count() or 0) < WORKERS:
        raise SystemExit(f"this machine has {os.cpu_count()} hardware threads; the protocol runs {WORKERS} walkers. "
                         "Run the campaign on the mini-PC.")
    lock = take_lock() if use_lock else open(os.devnull)
    log(f"campaign start on {machine()}")
    for it in items():
        dirp, worked = folder(it["conj"], it["obj"]), False
        for attempt in range(1, ATTEMPTS + 1):
            pend = pending(it, records(dirp))
            if not pend: break
            worked = True
            hours = sum(allowance(it, n) for _, n in pend) / 3600
            log(f"{it['label']}: {len(pend)} runs pending, {hours:.1f} h of allowance (attempt {attempt}/{ATTEMPTS})")
            ok = run_item(it)
            if not ok: log(f"{it['label']}: campanha_final.py ended with an error")
            time.sleep(2 if ok else 30)
        left = len(pending(it, records(dirp)))
        if left:
            log(f"{it['label']}: {left} runs still pending after {ATTEMPTS} attempts; campaign stopped "
                f"(see the *.erro files in {dirp}); run the command again to resume")
            lock.close(); return 1
        for stale in dirp.glob("*.erro"): stale.unlink()
        if worked: log(f"{it['label']}: complete in {dirp}")
        else: print(f"{it['label']}: already complete", flush=True)
    log("campaign complete on this machine; next: python campanha_brkga_minipc.py --report")
    lock.close(); return 0


def fingerprint(folder_: str) -> str:
    """Names and contents (line ends normalised) of the instance files of a folder."""
    h = hashlib.sha256()
    for f in sorted(x for x in os.listdir(folder_) if re.match(r"ins\d+_.+\.csv$", x)):
        h.update(f.encode())
        with open(os.path.join(folder_, f), "rb") as fh: h.update(hashlib.sha256(fh.read().replace(b"\r\n", b"\n")).digest())
    return h.hexdigest()[:16]


def check_inputs() -> list:
    """Check the instances and reference files needed by the campaign."""
    bad = []
    for d, n in ((INST_I, 160),):
        got = len([f for f in os.listdir(d) if re.match(r"ins\d+_.+\.csv$", f)]) if os.path.isdir(d) else 0
        if got != n: bad.append(f"{d}: {got} instance files, {n} expected (see calmels_pt_brkga_git/README.md)")
        elif fingerprint(d) != INSTANCE_FINGERPRINT[d]:
            bad.append(f"{d}: the instance files differ from the ones of the campaigns (fingerprint "
                       f"{fingerprint(d)}, expected {INSTANCE_FINGERPRINT[d]})")
    try:
        rows = brkga()
        if len(rows) != 1280: bad.append(f"{BRKGA_CSV}: {len(rows)} rows, 1280 expected")
    except OSError as e:
        bad.append(f"BRKGA+VND reference: {e}")
    try:
        if len(CF._brkga_setI()) != 16: bad.append("exact solver/reference/brkga_vnd_setI_groups.csv: 16 rows expected")
    except OSError as e:
        bad.append(f"Set-I group times: {e}")
    return bad


def brkga() -> dict:
    """Read the published BRKGA+VND group values of Set-I."""
    out = {}
    with open(BRKGA_CSV, encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            out[(r["conjunto"], r["objetivo"], r["instancia"])] = dict(
                best=float(r["brkga_best"]), mean=float(r["brkga_media"]), seconds=float(r["brkga_tempo"]),
                runs=int(r["brkga_runs"]))
    return out


def exact(obj: str) -> dict:
    """Read the proven optima of an objective."""
    out = {}
    path = EXACT / f"setI_{obj}_final.jsonl"
    if not path.exists(): return out
    for line in open(path, encoding="utf-8"):
        if line.strip():
            r = json.loads(line); out[int(r["instance"])] = (int(r["best"]), r["status"] == "OPT")
    return out


def reevaluated(inst_dir: str, recs: dict, obj: str) -> tuple:
    """Re-evaluate every recorded schedule and count agreements."""
    good = total = 0
    for name, runs in recs.items():
        inst = parse(os.path.join(inst_dir, name))
        for rec in runs.values():
            total += 1
            good += int(evaluate(inst, rec["sequence"])[obj] == rec["value"])
    return good, total


def pct(a: float, b: float) -> float:
    """Percentage difference of a over b."""
    return 100.0 * (a - b) / b


def counts(pairs: list) -> str:
    """Count pairs lower, equal and higher."""
    return "/".join(str(sum(1 for a, b in pairs if c(a, b))) for c in
                    (lambda a, b: a < b - 1e-9, lambda a, b: abs(a - b) <= 1e-9, lambda a, b: a > b + 1e-9))


def timing(recs: dict) -> str:
    """Summarize elapsed-time overruns of the runs."""
    runs = [r for v in recs.values() for r in v.values()]
    over = [r["overrun_pct"] for r in runs]
    return (f"elapsed time against the allowance: mean {statistics.mean(over):+.2f}%, maximum {max(over):+.2f}%, "
            f"above the allowance in {sum(1 for x in over if x > 0)} of {len(over)} runs; "
            f"sum of elapsed times {sum(r['wall_seconds'] for r in runs) / 3600:.2f} h, "
            f"of allowances {sum(r['requested_budget'] for r in runs) / 3600:.2f} h")


def write_csv(path: Path, rows: list) -> None:
    """Write rows to CSV."""
    if not rows: return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(f"  per-instance table: {path}")


def report_set_i(obj: str, smoke: bool) -> None:
    """Compare the runs of an objective with the optima and with the published BRKGA+VND values."""
    dirp = folder("I", obj, smoke)
    recs, ref, opt = records(dirp), brkga(), exact(obj)
    print(f"\n=== SSP-NPM-I, {OBJ_NAME[obj]}: PX-EO at the BRKGA+VND time ({dirp})")
    if not recs: print("  no runs on disk"); return
    good, total = reevaluated(INST_I, recs, obj)
    print(f"  {total} runs on {len(recs)} of 160 instances; schedules re-evaluated: {good} of {total} agree"
          + ("" if good == total else "  !! DISAGREEMENT"))
    print("  " + timing(recs))
    if not opt: print(f"  !! {EXACT / f'setI_{obj}_final.jsonl'} not found: no comparison with the exact results")
    rows = []
    for name in sorted(recs, key=number):
        vals = [recs[name][u]["value"] for u in sorted(recs[name])]
        b, (known, proved) = ref[("I", obj, name)], opt.get(number(name), (None, False))
        rows.append(dict(instance=name, group="/".join(map(str, CF.classe(name))), runs=len(vals), best=min(vals),
                         mean=round(statistics.mean(vals), 3), worst=max(vals),
                         exact_value=known, proved_optimal=int(proved),
                         runs_at_exact_value=sum(1 for v in vals if v == known) if known is not None else "",
                         brkga_best=b["best"], brkga_mean=b["mean"], brkga_seconds=b["seconds"],
                         allowance=recs[name][min(recs[name])]["requested_budget"],
                         mean_elapsed=round(statistics.mean(recs[name][u]["wall_seconds"] for u in recs[name]), 2)))
    write_csv(dirp.parent / f"brkga_time_setI_{obj}.csv", rows)
    below = [r["instance"] for r in rows if r["proved_optimal"] and r["best"] < r["exact_value"]]
    if below: print(f"  !! {len(below)} instance(s) with a value below a proved optimum: {below[:5]}")
    print(f"  {'group':10s} {'inst':>4s} {'proved':>6s} {'best=opt':>8s} {'all runs=opt':>12s} {'runs=opt':>11s} "
          f"{'mean gap %':>10s} {'best vs BRKGA best':>19s} {'mean vs BRKGA mean':>19s}")
    for g in sorted({r["group"] for r in rows}, key=lambda s: tuple(map(int, s.split("/")))) + ["all"]:
        R = [r for r in rows if g in ("all", r["group"])]
        P = [r for r in R if r["proved_optimal"]]
        gap = f"{statistics.mean(pct(r['mean'], r['exact_value']) for r in P):10.3f}" if P else f"{'-':>10s}"
        n_runs = sum(r["runs"] for r in P)
        print(f"  {g:10s} {len(R):4d} {len(P):6d} {sum(1 for r in P if r['best'] == r['exact_value']):8d} "
              f"{sum(1 for r in P if r['runs_at_exact_value'] == r['runs']):12d} "
              f"{sum(r['runs_at_exact_value'] for r in P):5d}/{n_runs:<5d} {gap} "
              f"{counts([(r['best'], r['brkga_best']) for r in R]):>19s} "
              f"{counts([(r['mean'], r['brkga_mean']) for r in R]):>19s}")
    print("  (opt: optimum proved by the exact solver; mean gap: mean over the proved instances of the relative "
          "difference of the mean of the runs to the optimum;\n   best vs BRKGA best, mean vs BRKGA mean: instances "
          "lower/equal/higher for PX-EO)")
    open_ = [r for r in rows if not r["proved_optimal"] and r["exact_value"] is not None]
    if open_:
        print(f"  {len(open_)} instances without a proved optimum: PX-EO best against the best value of the exact "
              f"campaign {counts([(r['best'], r['exact_value']) for r in open_])}, against the BRKGA+VND best "
              f"{counts([(r['best'], r['brkga_best']) for r in open_])} (lower/equal/higher)")


def report(smoke: bool = False) -> None:
    """Report both objectives."""
    for obj in ("fmax", "tft"): report_set_i(obj, smoke)


def status() -> None:
    """Print the plan and the last lines of the log."""
    show_plan()
    if LOG.exists():
        print(f"\nlast lines of {LOG}:")
        for line in open(LOG, encoding="utf-8").read().splitlines()[-8:]: print("  " + line)


def rehearsal() -> int:
    """Run a short rehearsal of every item and check the records."""
    print(f"machine: {machine()}")
    problems = check_inputs()
    if (os.cpu_count() or 0) < WORKERS:
        print(f"  note: {os.cpu_count()} hardware threads here; the campaign itself needs {WORKERS}")
    extra = [] if (os.cpu_count() or 0) >= WORKERS else ["--workers", str(max(2, os.cpu_count() or 2)), "--forcar-workers"]
    if not problems:
        import npmx
        npmx.build()
        for it in items():
            dirp = folder(it["conj"], it["obj"], smoke=True)
            if dirp.exists(): shutil.rmtree(dirp)
            print(f"\n--- rehearsal run: Set-{it['conj']} {OBJ_NAME[it['obj']]}", flush=True)
            if not run_item(dict(it, runs=1), smoke=True, extra=extra) or sum(len(v) for v in records(dirp).values()) != 1:
                problems.append(f"rehearsal run of Set-{it['conj']} {it['obj']} did not produce its record")
        report(smoke=True)
    print("\nplan of the campaign:")
    show_plan()
    for p in problems: print("  !! " + p)
    print("\nNO-GO" if problems else "\nGO: python campanha_brkga_minipc.py")
    return 1 if problems else 0


def main() -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-lock", action="store_true",
                    help="start the campaign without the lock that refuses a second copy on the same machine")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--plan", action="store_true"); g.add_argument("--status", action="store_true")
    g.add_argument("--rehearsal", action="store_true"); g.add_argument("--report", action="store_true")
    a = ap.parse_args()
    if a.plan:
        for p in check_inputs(): print("  !! " + p)
        show_plan(); return 0
    if a.status: status(); return 0
    if a.report: report(); return 0
    if a.rehearsal: return rehearsal()
    return campaign(use_lock=not a.no_lock)


if __name__ == "__main__":
    sys.exit(main())
