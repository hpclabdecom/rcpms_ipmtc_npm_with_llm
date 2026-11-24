"""PX-EO at the BRKGA+VND time on the mini-PC: the whole campaign as one resumable command.

Every run gets, as wall-clock allowance, the mean time of BRKGA+VND (Soares and Carvalho, 2024) on the group of the
instance (`results/npm/brkga_published_runs.csv`), with the protocol of the PX-EO campaigns: 16 walkers, master seed
20260910, every schedule re-evaluated before it is written. Items, in this order:

  1. SSP-NPM-I, makespan, 160 instances x 10 runs
  2. SSP-NPM-I, total flow time, 160 instances x 10 runs
  3. SSP-NPM-II, held-out sample of 48 instances (`../reference/sample_heldout_setII.json`), in rounds: round u is run u
     of the 48 instances under makespan, then under total flow time (`--rounds`, default 3)

    python campanha_brkga_minipc.py --plan        # items, pending runs, nominal hours; writes nothing
    python campanha_brkga_minipc.py --rehearsal   # checks, four short runs into results/smoke, report on them; GO / NO-GO
    python campanha_brkga_minipc.py               # the campaign; stop it and run it again at any time
    python campanha_brkga_minipc.py --status      # progress
    python campanha_brkga_minipc.py --report      # comparison with the proved optima (Set-I) and with BRKGA+VND

Each item is one call of `campanha_final.py --orcamento-ref brkga`, which skips the runs already on disk. The rounds of
Set-II extend the same folders: `--rounds 10` after `--rounds 3` runs rounds 4 to 10.
"""
from __future__ import annotations

import argparse, csv, hashlib, json, os, platform, random, re, shutil, statistics, subprocess, sys, time
from pathlib import Path

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path: sys.path.insert(0, _HERE)

import campanha_final as CF
from paths import ROOT, INST_I, INST_II, NPM_DIR, BRKGA_CSV
from fable_eval import parse, evaluate
from campaign_common import load_valid_json

CF.REF_ORCAMENTO = "brkga"
ALGO = "px-eo6"
WORKERS = CF.WORKERS_PROTOCOLO
RUNS_SET_I = CF.RUNS_PROTOCOLO
ROUNDS_DEFAULT = 3
SAMPLE_FILE = os.path.join(NPM_DIR, "sample_heldout_setII.json")
DEVELOPMENT_FILE = os.path.join(NPM_DIR, "sample_10pct.json")
SAMPLE_SEED = 20261123
PER_CELL = 2
BOOTSTRAP, BOOTSTRAP_SEED = 10000, 20261123
ATTEMPTS = 5
SMOKE_TAG = "smoke_brkga_time"
RESULTS = Path(ROOT) / "results" / "npm"
LOG = RESULTS / "brkga_time_campaign_minipc.log"
LOCK = RESULTS / ".brkga_time_campaign.lock"
EXACT = RESULTS / "ssp-npm-set-i" / "full_16w_minipc" / "w16_3600"
CAMPAIGN_II = RESULTS / "ssp-npm-set-ii" / "full_16w_minipc"
OBJ_NAME = {"fmax": "makespan", "tft": "total flow time"}
INSTANCE_FINGERPRINT = {INST_I: "5441670809764704", INST_II: "ace350064fc923ea"}


def cell(name: str) -> str:
    return re.match(r"ins\d+_(.+)_var=\d+\.csv$", name).group(1)


def number(name: str) -> int:
    return int(re.match(r"ins(\d+)_", name).group(1))


def draw_heldout() -> dict:
    """The sample as a function of the instance folder, the development sample and the seed."""
    development = {n for v in json.load(open(DEVELOPMENT_FILE, encoding="utf-8"))["cells"].values() for n in v}
    names = sorted((f for f in os.listdir(INST_II) if re.match(r"ins\d+_.+\.csv$", f)), key=number)
    cells = {}
    for n in names:
        if n not in development: cells.setdefault(cell(n), []).append(n)
    rng = random.Random(SAMPLE_SEED)
    drawn = {c: sorted(rng.sample(cells[c], PER_CELL), key=number) for c in sorted(cells)}
    return {"set": "SSP-NPM-II", "seed": SAMPLE_SEED, "per_cell": PER_CELL, "population": len(names),
            "excluded": "the 48 instances of sample_10pct.json (development sample)",
            "sampled": sum(len(v) for v in drawn.values()),
            "rule": "cells (m, j, t, switch cost, density) in sorted order; in each cell the instances outside the "
                    "development sample, ordered by instance number; one random.Random(seed) for the whole draw, "
                    "rng.sample(candidates, per_cell) per cell (campanha_brkga_minipc.draw_heldout)",
            "cells": drawn}


def check_sample() -> list:
    """Problems of the committed sample (empty list: it is the draw described in it)."""
    if not os.path.isdir(INST_II): return []      # reported by check_inputs
    if not os.path.exists(SAMPLE_FILE): return [f"{SAMPLE_FILE} is missing (python campanha_brkga_minipc.py --write-sample)"]
    stored, drawn = json.load(open(SAMPLE_FILE, encoding="utf-8")), draw_heldout()
    bad = []
    if stored.get("cells") != drawn["cells"]: bad.append("the committed held-out sample is not the draw of its rule and seed")
    names = [n for v in stored.get("cells", {}).values() for n in v]
    development = {n for v in json.load(open(DEVELOPMENT_FILE, encoding="utf-8"))["cells"].values() for n in v}
    if len(names) != 48 or len(set(names)) != 48: bad.append(f"held-out sample has {len(set(names))} distinct instances, 48 expected")
    if set(names) & development: bad.append("held-out sample intersects the development sample")
    return bad


def items(rounds: int) -> list:
    plan = [dict(conj="I", obj="fmax", select="todas", runs=RUNS_SET_I, label="Set-I makespan, 10 runs"),
            dict(conj="I", obj="tft", select="todas", runs=RUNS_SET_I, label="Set-I total flow time, 10 runs")]
    for u in range(1, rounds + 1):
        for obj in ("fmax", "tft"):
            plan.append(dict(conj="II", obj=obj, select="reservada", runs=u,
                             label=f"Set-II held-out sample {OBJ_NAME[obj]}, round {u}"))
    return plan


def folder(conj: str, obj: str, smoke: bool = False) -> Path:
    tag = SMOKE_TAG if smoke else "brkga_time_16w_minipc" + ("_heldout" if conj == "II" else "")
    return CF.out_dir(obj, tag, conj)


def names_of(it: dict) -> list:
    return CF.instancias(it["select"], it["conj"])


def records(dirp: Path) -> dict:
    """instance -> {run: record} of the valid run files of a folder."""
    out = {}
    for path in sorted(dirp.glob(f"{ALGO}_*.json")):
        rec = load_valid_json(path, CF.CAMPOS)
        if rec is not None: out.setdefault(rec["instance"], {})[rec["run"]] = rec
    return out


def pending(it: dict, have: dict) -> list:
    return [(u, n) for u in range(1, it["runs"] + 1) for n in names_of(it) if u not in have.get(n, {})]


def allowance(it: dict, name: str) -> float:
    return CF.orcamento(it["obj"], name, None, it["conj"])


def log(msg: str) -> None:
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
    return f"{platform.node()}, {platform.processor() or platform.machine()}, {os.cpu_count()} hardware threads, " \
           f"{platform.system()} {platform.release()}, Python {platform.python_version()}"


def show_plan(rounds: int, verbose: bool = True) -> float:
    total, cache = 0.0, {}
    print(f"{'item':58s} {'runs':>11s} {'pending':>8s} {'nominal h':>10s}")
    for it in items(rounds):
        key = (it["conj"], it["obj"])
        if key not in cache: cache[key] = records(folder(*key))
        names, pend = names_of(it), pending(it, cache[key])
        if it["conj"] == "II": pend = [(u, n) for u, n in pend if u == it["runs"]]
        expected = len(names) * (it["runs"] if it["conj"] == "I" else 1)
        hours = sum(allowance(it, n) for _, n in pend) / 3600
        total += hours
        print(f"{it['label']:58s} {expected - len(pend):5d}/{expected:<5d} {len(pend):8d} {hours:10.1f}")
    print(f"{'pending in total':58s} {'':11s} {'':8s} {total:10.1f}  = {total / 24:.1f} days "
          f"(allowances only; start-up and re-evaluation add about 2 s per run)")
    return total


def run_item(it: dict, smoke: bool = False, extra=()) -> bool:
    cmd = [sys.executable, os.path.join(_HERE, "campanha_final.py"), "--set", it["conj"], "--obj", it["obj"],
           "--motor", "pxeo6", "--orcamento-ref", "brkga", "--select", it["select"], "--runs", str(it["runs"])]
    if smoke: cmd += ["--tag", SMOKE_TAG, "--limite", "1"]
    cmd += list(extra)
    return subprocess.run(cmd, cwd=_HERE).returncode == 0


def campaign(rounds: int, use_lock: bool = True) -> int:
    problems = check_sample() + check_inputs()
    if problems:
        for p in problems: print("  !! " + p)
        raise SystemExit("NO-GO: fix the points above")
    if (os.cpu_count() or 0) < WORKERS:
        raise SystemExit(f"this machine has {os.cpu_count()} hardware threads; the protocol runs {WORKERS} walkers. "
                         "Run the campaign on the mini-PC.")
    lock = take_lock() if use_lock else open(os.devnull)
    log(f"campaign start on {machine()}; rounds of Set-II: {rounds}")
    for it in items(rounds):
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
    bad = []
    for d, n in ((INST_I, 160), (INST_II, 480)):
        got = len([f for f in os.listdir(d) if re.match(r"ins\d+_.+\.csv$", f)]) if os.path.isdir(d) else 0
        if got != n: bad.append(f"{d}: {got} instance files, {n} expected (see calmels_pt_git/README.md)")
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
    out = {}
    with open(BRKGA_CSV, encoding="utf-8") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            out[(r["conjunto"], r["objetivo"], r["instancia"])] = dict(
                best=float(r["brkga_best"]), mean=float(r["brkga_media"]), seconds=float(r["brkga_tempo"]),
                runs=int(r["brkga_runs"]))
    return out


def exact(obj: str) -> dict:
    out = {}
    path = EXACT / f"setI_{obj}_final.jsonl"
    if not path.exists(): return out
    for line in open(path, encoding="utf-8"):
        if line.strip():
            r = json.loads(line); out[int(r["instance"])] = (int(r["best"]), r["status"] == "OPT")
    return out


def reevaluated(inst_dir: str, recs: dict, obj: str) -> tuple:
    good = total = 0
    for name, runs in recs.items():
        inst = parse(os.path.join(inst_dir, name))
        for rec in runs.values():
            total += 1
            good += int(evaluate(inst, rec["sequence"])[obj] == rec["value"])
    return good, total


def pct(a: float, b: float) -> float:
    return 100.0 * (a - b) / b


def interval(values: list) -> tuple:
    rng, n = random.Random(BOOTSTRAP_SEED), len(values)
    means = sorted(sum(values[rng.randrange(n)] for _ in range(n)) / n for _ in range(BOOTSTRAP))
    return means[int(0.025 * BOOTSTRAP)], means[int(0.975 * BOOTSTRAP) - 1]


def counts(pairs: list) -> str:
    return "/".join(str(sum(1 for a, b in pairs if c(a, b))) for c in
                    (lambda a, b: a < b - 1e-9, lambda a, b: abs(a - b) <= 1e-9, lambda a, b: a > b + 1e-9))


def timing(recs: dict) -> str:
    runs = [r for v in recs.values() for r in v.values()]
    over = [r["overrun_pct"] for r in runs]
    return (f"elapsed time against the allowance: mean {statistics.mean(over):+.2f}%, maximum {max(over):+.2f}%, "
            f"above the allowance in {sum(1 for x in over if x > 0)} of {len(over)} runs; "
            f"sum of elapsed times {sum(r['wall_seconds'] for r in runs) / 3600:.2f} h, "
            f"of allowances {sum(r['requested_budget'] for r in runs) / 3600:.2f} h")


def write_csv(path: Path, rows: list) -> None:
    if not rows: return
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(f"  per-instance table: {path}")


def report_set_i(obj: str, smoke: bool) -> None:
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


def report_set_ii(obj: str, smoke: bool) -> None:
    dirp = folder("II", obj, smoke)
    recs, ref = records(dirp), brkga()
    sample = CF.instancias("reservada", "II")
    print(f"\n=== SSP-NPM-II, held-out sample, {OBJ_NAME[obj]}: PX-EO at the BRKGA+VND time ({dirp})")
    if not recs: print("  no runs on disk"); return
    k = 0
    while all(k + 1 in recs.get(n, {}) for n in sample): k += 1
    total_runs = sum(len(v) for v in recs.values())
    good, total = reevaluated(INST_II, recs, obj)
    print(f"  {total_runs} runs on {len(recs)} of {len(sample)} instances; complete rounds: {k}; "
          f"schedules re-evaluated: {good} of {total} agree" + ("" if good == total else "  !! DISAGREEMENT"))
    print("  " + timing(recs))
    if k == 0:
        print("  no complete round yet: the comparison below needs run 1 of the 48 instances"); return
    ours_dir = CAMPAIGN_II / CF.OBJ_DIR[obj]
    rows = []
    for name in sample:
        vals = [recs[name][u]["value"] for u in range(1, k + 1)]
        b = ref[("II", obj, name)]
        row = dict(instance=name, cell=cell(name), rounds=k, best=min(vals), mean=round(statistics.mean(vals), 3),
                   brkga_best=b["best"], brkga_mean=b["mean"], brkga_runs=b["runs"], brkga_seconds=b["seconds"],
                   allowance=recs[name][1]["requested_budget"],
                   mean_elapsed=round(statistics.mean(recs[name][u]["wall_seconds"] for u in range(1, k + 1)), 1),
                   mode=recs[name][1].get("mode") or "")
        camp = [load_valid_json(ours_dir / CF.nome_arquivo(ALGO, name, u), CF.CAMPOS) for u in range(1, 11)]
        if all(c is not None for c in camp):
            cv = [c["value"] for c in camp]
            row.update(campaign_allowance=camp[0]["requested_budget"], campaign_best_same_runs=min(cv[:k]),
                       campaign_mean_same_runs=round(statistics.mean(cv[:k]), 3), campaign_best_10=min(cv),
                       campaign_mean_10=round(statistics.mean(cv), 3))
        rows.append(row)
    write_csv(dirp.parent / f"brkga_time_setII_heldout_{obj}.csv", rows)

    def line(label, pairs):
        d = [pct(a, b) for a, b in pairs]
        lo, hi = interval(d)
        print(f"  {label:66s} {statistics.mean(d):+7.3f}% [{lo:+.3f}, {hi:+.3f}]  {counts(pairs)}")
    print(f"  mean over the {len(rows)} instances of the relative difference, 95% bootstrap interval over instances, "
          f"instances lower/equal/higher for the first method")
    line(f"PX-EO best of {k} vs BRKGA+VND best of 10", [(r["best"], r["brkga_best"]) for r in rows])
    line(f"PX-EO mean of {k} vs BRKGA+VND mean of 10", [(r["mean"], r["brkga_mean"]) for r in rows])
    with_campaign = [r for r in rows if "campaign_best_10" in r]
    if len(with_campaign) == len(rows):
        line(f"PX-EO at the BRKGA+VND time vs PX-EO campaign, best of runs 1..{k}",
             [(r["best"], r["campaign_best_same_runs"]) for r in rows])
        line(f"PX-EO at the BRKGA+VND time vs PX-EO campaign, mean of runs 1..{k}",
             [(r["mean"], r["campaign_mean_same_runs"]) for r in rows])
        line("PX-EO campaign best of 10 vs BRKGA+VND best of 10 (same instances)",
             [(r["campaign_best_10"], r["brkga_best"]) for r in rows])
        ratio = sum(r["allowance"] for r in rows) / sum(r["campaign_allowance"] for r in rows)
        print(f"  allowance at the BRKGA+VND time / campaign allowance on these instances: {ratio:.1f}")
    else:
        print(f"  PX-EO campaign runs of these instances not found in {ours_dir}: comparison with the campaign skipped")


def report(smoke: bool = False) -> None:
    for obj in ("fmax", "tft"): report_set_i(obj, smoke)
    for obj in ("fmax", "tft"): report_set_ii(obj, smoke)


def status(rounds: int) -> None:
    show_plan(rounds)
    if LOG.exists():
        print(f"\nlast lines of {LOG}:")
        for line in open(LOG, encoding="utf-8").read().splitlines()[-8:]: print("  " + line)


def rehearsal(rounds: int) -> int:
    print(f"machine: {machine()}")
    problems = check_sample() + check_inputs()
    if (os.cpu_count() or 0) < WORKERS:
        print(f"  note: {os.cpu_count()} hardware threads here; the campaign itself needs {WORKERS}")
    extra = [] if (os.cpu_count() or 0) >= WORKERS else ["--workers", str(max(2, os.cpu_count() or 2)), "--forcar-workers"]
    if not problems:
        import npmx
        npmx.build()
        smoke_plan = [dict(conj="I", obj="fmax", select="todas", runs=1), dict(conj="I", obj="tft", select="todas", runs=1),
                      dict(conj="II", obj="fmax", select="reservada", runs=1),
                      dict(conj="II", obj="tft", select="reservada", runs=1)]
        for it in smoke_plan:
            dirp = folder(it["conj"], it["obj"], smoke=True)
            if dirp.exists(): shutil.rmtree(dirp)
            more = extra + (["--time", "20"] if it["conj"] == "II" else [])
            print(f"\n--- rehearsal run: Set-{it['conj']} {OBJ_NAME[it['obj']]}"
                  + (" (20 s instead of the BRKGA+VND time)" if it["conj"] == "II" else ""), flush=True)
            if not run_item(it, smoke=True, extra=more) or sum(len(v) for v in records(dirp).values()) != 1:
                problems.append(f"rehearsal run of Set-{it['conj']} {it['obj']} did not produce its record")
        report(smoke=True)
    print("\nplan of the campaign:")
    show_plan(rounds)
    for p in problems: print("  !! " + p)
    print("\nNO-GO" if problems else "\nGO: python campanha_brkga_minipc.py")
    return 1 if problems else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-lock", action="store_true",
                    help="start the campaign without the lock that refuses a second copy on the same machine")
    ap.add_argument("--rounds", type=int, default=ROUNDS_DEFAULT,
                    help=f"rounds of the Set-II held-out sample (default {ROUNDS_DEFAULT}, at most 10)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--plan", action="store_true"); g.add_argument("--status", action="store_true")
    g.add_argument("--rehearsal", action="store_true"); g.add_argument("--report", action="store_true")
    g.add_argument("--write-sample", action="store_true", help="write the held-out sample file from its rule and seed")
    a = ap.parse_args()
    if not 0 <= a.rounds <= 10: raise SystemExit("--rounds: 0 to 10")
    if a.write_sample:
        with open(SAMPLE_FILE, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(draw_heldout(), fh, indent=1); fh.write("\n")
        print(f"written: {SAMPLE_FILE}"); return 0
    if a.plan:
        for p in check_sample() + check_inputs(): print("  !! " + p)
        show_plan(a.rounds); return 0
    if a.status: status(a.rounds); return 0
    if a.report: report(); return 0
    if a.rehearsal: return rehearsal(a.rounds)
    return campaign(a.rounds, use_lock=not a.no_lock)


if __name__ == "__main__":
    sys.exit(main())
