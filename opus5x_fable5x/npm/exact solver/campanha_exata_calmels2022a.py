"""Exact campaign on the 140 instances of Calmels (2022a), the Set-I of Hadj Salem et al. (2026).

Instances: calmels_pt_brkga_git/MIP_SSP-NPM_instances (Mendeley 10.17632/ggr36f5gd5.2), the seven
groups with two and three machines that Hadj Salem et al. solve for makespan with five models under
3600 s and one thread (their Tables 4 and 5), and that Khayati et al. (2026) solve with a further model.  The format is the one of SSP-NPM-I, so the solver is
used as it is: this driver calls the functions of the campaign driver (exato16.py) with explicit
paths, because that driver resolves instances and upper bounds inside the SSP-NPM-I folder.

Protocol, the one of the SSP-NPM-I campaign: makespan, 16 processes, 3600 s of wall clock per
instance, 30 s per machine search.  The initial upper bound of an instance is the best of three
PX-EO runs of 10 s with the same 16 processes, executed before the exact budget and timed apart.
Every returned schedule is re-evaluated with the independent evaluator.

    python campanha_exata_calmels2022a.py --plan        what will run
    python campanha_exata_calmels2022a.py --rehearsal   one instance per group, seconds, results/smoke
    python campanha_exata_calmels2022a.py               the campaign (resumes where it stopped)
    python campanha_exata_calmels2022a.py --report      table by group against the published counts
"""
import argparse, csv, glob, json, multiprocessing as mp, os, re, statistics, sys, time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI.parent / "heuristic solver"))

from paths import ROOT                                    # noqa: E402
from fable_eval import parse, evaluate                    # noqa: E402
from exato16 import prefixos, _trab, ParticaoRapida       # noqa: E402

INSTANCES = Path(ROOT) / "calmels_pt_brkga_git" / "MIP_SSP-NPM_instances"
OUT = Path(ROOT) / "results" / "npm" / "calmels2022a" / "full_16w_minipc" / "w16_3600"
SMOKE = Path(ROOT) / "results" / "smoke" / "npm_calmels2022a"
OBJ, WORKERS, TIME, KERNEL_TIME, PER_PROCESS = "fmax", 16, 3600.0, 30.0, 20
UB_RUNS, UB_TIME = 3, 10.0

# Hadj Salem, Kramer and Robbes (2026), Tables 4 and 5: instances solved to proven optimality of the
# 20 of each group, per model, and mean CPU seconds of JG (None: group not reported, no model solves any).
MODELS = ("PMILP", "IP", "PAF", "JG", "JGAF")
PUBLISHED = {
    "02-05-10": ((20, 20, 20, 20, 20), 0.06),
    "02-05-15": ((20, 20, 20, 20, 20), 0.14),
    "02-10-10": ((20, 20, 18, 20, 16), 14.95),
    "02-10-15": ((20, 20, 15, 11, 9), 2021.31),
    "02-15-15": ((0, 0, 0, 2, 2), 3340.36),
    "03-15-15": ((0, 0, 0, 7, 7), 2466.67),
    "03-25-15": ((0, 0, 0, 0, 0), None),
}
GROUPS = list(PUBLISHED)
# Khayati et al. (2026), Table II: the same counts for their runs of PM and JG and for their model IPM
# (Gurobi 12.0.3, Intel Core i7-1165G7, 3600 s).
MODELS_K = ("PM", "JG", "IPM")
PUBLISHED_K = {
    "02-05-10": (20, 20, 20), "02-05-15": (20, 20, 20), "02-10-10": (20, 20, 20), "02-10-15": (18, 11, 20),
    "02-15-15": (0, 3, 2), "03-15-15": (0, 7, 11), "03-25-15": (0, 0, 0),
}


def instances(groups):
    """List the instance files of the selected groups in numeric order."""
    out = []
    for g in groups:
        files = sorted(glob.glob(str(INSTANCES / g / "ins*.csv")),
                       key=lambda p: int(re.match(r"ins(\d+)_", os.path.basename(p)).group(1)))
        assert len(files) == 20, (g, len(files))
        out += [(g, f) for f in files]
    return out


def key_of(path):
    """Return the instance key (insN) of a file."""
    return re.match(r"(ins\d+)_", os.path.basename(path)).group(1)


def heuristic_ub(path, workers, runs, seconds, fh, base):
    """Return the best of a few short PX-EO runs as initial upper bound."""
    import pxeo6
    best = None
    for run in range(1, runs + 1):
        t0 = time.time()
        value, seq, _ = pxeo6.run_parallel(path, OBJ, seconds, workers, seed=run, verbose=False)
        dt = time.time() - t0
        fh.write(json.dumps(dict(base, run=run, seed=run, value=value, seconds=round(dt, 2),
                                 allowance=seconds, workers=workers, sequence=seq)) + "\n")
        fh.flush(); os.fsync(fh.fileno())
        if best is None or value < best[0]:
            best = (value, seq)
    return best


def exact(path, inst, ub, limit, workers, kernel_time, log):
    """Run the exact search from an upper bound with the prefix decomposition and return value, proof
    and time.
    """
    d0 = 1
    while len(prefixos(inst, OBJ, d0)) < PER_PROCESS * workers and d0 < min(9, inst["j"]):
        d0 += 1
    PR = prefixos(inst, OBJ, d0)
    t0 = time.time(); fim = t0 + limit
    tasks = [(path, OBJ, kernel_time, ub + 1, fim, p, False) for p in PR]
    best, parts, nodes, over, unproven, done, last = ub + 1, None, 0, False, False, 0, time.time()
    with mp.Pool(min(workers, len(tasks))) as pool:
        for b, pp, nn, to, unp in pool.imap_unordered(_trab, tasks):
            nodes += nn; over |= to; unproven |= unp; done += 1
            if b is not None and b < best:
                best, parts = b, pp
            if time.time() - last > 120:
                log(f"      {done}/{len(tasks)} subtrees, {nodes:,} nodes, {(time.time() - t0) / 60:.1f} min"
                    + ("  [a process ran out of time]" if over else ""))
                last = time.time()
    dt = time.time() - t0
    status = "TIMEOUT" if over else ("OPT" if not unproven else "OPT?(unproven leaf)")
    found = best <= ub
    if status == "OPT" and not found:
        status = "INCONSISTENT"      # the search closed without reaching the heuristic value
    rec = dict(status=status, best=(best if found else ub), nodes=nodes, seconds=round(dt, 2),
               depth=d0, subtrees=len(PR))
    if status == "OPT" and parts is not None:
        P = ParticaoRapida(inst, OBJ, kernel_time)
        seqs = [P.zstar(k, parts[k])[1] for k in range(inst["m"])]
        if all(s is not None for s in seqs):
            ev = evaluate(inst, seqs)
            assert ev[OBJ] == rec["best"], ("certificate does not match", ev, rec["best"])
            rec["sequence"] = seqs; rec["all"] = ev
    return rec


def read_jsonl(path):
    """Read a JSON-lines file, or return an empty list."""
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()] if os.path.exists(path) else []


def run(a):
    """Run the campaign (or a short rehearsal) over the selected instances and append the records.
    """
    rehearsal = a.rehearsal
    out = SMOKE if rehearsal else OUT
    workers = a.workers
    limit, ub_runs, ub_time, ktime = (15.0, 1, 2.0, 5.0) if rehearsal else (TIME, UB_RUNS, UB_TIME, KERNEL_TIME)
    todo = instances(a.groups)
    if rehearsal:
        todo = [next(x for x in todo if x[0] == g) for g in a.groups]
    out.mkdir(parents=True, exist_ok=True)
    logf = open(out / "campaign.log", "a", encoding="utf-8")

    def log(msg):
        """Print a message and append it to the campaign log."""
        print(msg, flush=True); logf.write(msg + "\n"); logf.flush()

    if not rehearsal:
        from campaign_common import protocol_manifest, bind_protocol
        srcs = [AQUI / f for f in ("campanha_exata_calmels2022a.py", "exato16.py", "particao_exata.py",
                                   "npmx.c", "fable_eval.py")] + [AQUI.parent / "heuristic solver" / "pxeo6.py"]
        man = protocol_manifest(Path(ROOT), "exato/calmels2022a", srcs, objective=OBJ, workers=workers,
                                time_limit_wall_s=limit, kernel_time=ktime, por_processo=PER_PROCESS,
                                ub_source="best of %d PX-EO runs of %.0f s, same processes" % (ub_runs, ub_time),
                                instances="calmels_pt_brkga_git/MIP_SSP-NPM_instances, groups " + ",".join(GROUPS))
        log("protocol %s" % bind_protocol(out, man, filename="protocol_calmels2022a_exato_fmax.json"))
    final = out / "exact_fmax.jsonl"
    done = {r["instance"] for r in read_jsonl(final)}
    todo = [x for x in todo if key_of(x[1]) not in done]
    log(f"{len(todo)} instance(s) to run, {workers} processes, {limit:.0f} s each"
        + (f" ({len(done)} already recorded)" if done else ""))
    with open(out / "pxeo_ub_runs.jsonl", "a", encoding="utf-8") as ubf, open(final, "a", encoding="utf-8") as fh:
        for n, (group, path) in enumerate(todo, 1):
            inst = parse(path); key = key_of(path)
            base = dict(instance=key, group=group, file=os.path.basename(path))
            t0 = time.time()
            ub, seq = heuristic_ub(path, workers, ub_runs, ub_time, ubf, base)
            t_ub = time.time() - t0
            assert evaluate(inst, seq)[OBJ] == ub, ("heuristic schedule does not match", key)
            rec = exact(path, inst, ub, limit, workers, ktime, log)
            rec.update(base, obj=OBJ, m=inst["m"], j=inst["j"], t=inst["t"], ub=ub, ub_seconds=round(t_ub, 2),
                       ub_sequence=seq, workers=workers, time_limit=limit, kernel_time=ktime)
            fh.write(json.dumps(rec) + "\n"); fh.flush(); os.fsync(fh.fileno())
            log(f"[{n}/{len(todo)}] {group} {key}: {rec['status']}  value {rec['best']}  (PX-EO {ub} in {t_ub:.0f} s)  "
                f"{rec['nodes']:,} nodes in {rec['seconds']:.1f} s")
    report(out)


def report(out=OUT):
    """Summarize proofs and times per group."""
    rows = read_jsonl(out / "exact_fmax.jsonl")
    if not rows:
        print("no results in", out); return
    lines = []
    print(f"\n{'group':9s} {'n':>3s} {'proved':>6s} {'PX-EO=opt':>9s} {'median s':>9s} {'mean s':>8s} {'max s':>7s} "
          f"{'UB s':>6s} | " + " ".join(f"{m:>5s}" for m in MODELS) + " | JG mean s | "
          + " ".join(f"{m + '(K)':>6s}" for m in MODELS_K))
    tot = dict(n=0, proved=0)
    for g in GROUPS:
        r = [x for x in rows if x["group"] == g]
        if not r: continue
        proved = [x for x in r if x["status"] == "OPT"]
        sec = [x["seconds"] for x in r]
        same = sum(1 for x in proved if x["best"] == x["ub"])
        pub, jg = PUBLISHED[g]
        tot["n"] += len(r); tot["proved"] += len(proved)
        print(f"{g:9s} {len(r):3d} {len(proved):6d} {same:9d} {statistics.median(sec):9.2f} {statistics.mean(sec):8.1f} "
              f"{max(sec):7.0f} {statistics.mean(x['ub_seconds'] for x in r):6.1f} | "
              + " ".join(f"{v:5d}" for v in pub) + " | " + f"{'-' if jg is None else format(jg, '.2f'):>9s} | "
              + " ".join(f"{v:6d}" for v in PUBLISHED_K[g]))
        lines.append([g, len(r), len(proved), same, round(statistics.median(sec), 2), round(statistics.mean(sec), 2),
                      round(max(sec), 1), round(statistics.mean(x["ub_seconds"] for x in r), 1)] + list(pub) + list(PUBLISHED_K[g]))
    totals = [sum(PUBLISHED[g][0][i] for g in GROUPS) for i in range(len(MODELS))]
    print(f"{'total':9s} {tot['n']:3d} {tot['proved']:6d} {'':45s} | " + " ".join(f"{v:5d}" for v in totals)
          + f" | {'':9s} | " + " ".join(f"{sum(PUBLISHED_K[g][i] for g in GROUPS):6d}" for i in range(3)))
    print("(K): Khayati et al. (2026); best model per group over both studies:",
          sum(max(PUBLISHED[g][0] + PUBLISHED_K[g]) for g in GROUPS), "of 140")
    other = sorted({x["status"] for x in rows} - {"OPT"})
    if other: print("statuses other than OPT:", {s: sum(1 for x in rows if x["status"] == s) for s in other})
    with open(out / "summary_by_group.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["group", "n", "proved", "pxeo_equals_optimum", "median_s", "mean_s", "max_s", "ub_mean_s"]
                   + ["hadjsalem2026_" + m for m in MODELS] + ["khayati2026_" + m for m in MODELS_K])
        w.writerows(lines)


def main():
    """Command-line entry point."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true"); ap.add_argument("--rehearsal", action="store_true")
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--groups", default=",".join(GROUPS))
    ap.add_argument("--workers", type=int, default=WORKERS)
    a = ap.parse_args(); a.groups = [g for g in a.groups.split(",") if g]
    assert all(g in PUBLISHED for g in a.groups), a.groups
    if a.report:
        return report()
    if a.plan:
        todo = instances(a.groups); done = {r["instance"] for r in read_jsonl(OUT / "exact_fmax.jsonl")}
        ub = len(todo) * UB_RUNS * (UB_TIME + 1.5) / 3600
        print(f"{len(todo)} instances in {len(a.groups)} groups ({len(done)} already recorded); {a.workers} processes")
        print(f"upper bounds: {UB_RUNS} PX-EO runs of {UB_TIME:.0f} s per instance, about {ub:.1f} h in all")
        print(f"exact search: at most {TIME:.0f} s per instance; the cost is in the groups 02-15-15, 03-15-15 and "
              f"03-25-15 (60 instances, at most {60 * TIME / 3600:.0f} h if every one reaches the limit)")
        print("output:", OUT); return
    run(a)


if __name__ == "__main__":
    main()
