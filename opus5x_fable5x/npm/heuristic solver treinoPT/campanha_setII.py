"""SSP-NPM-II group data and the JSON-lines driver of this tree."""
from __future__ import annotations
import argparse, csv, glob, json, os, re, statistics as st, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import INST_II, NPM_DIR, RESULTS, sample_names
from fable_eval import parse, evaluate
import pxeo

PT_FMAX = {(4, 40, 60): (303.59, 305.26, 727.62, 303.06, 303.41, 107.25),
           (4, 40, 120): (608.41, 609.86, 2158.34, 607.88, 608.14, 97.67),
           (4, 60, 60): (445.59, 448.24, 3397.35, 443.10, 444.71, 182.31),
           (4, 60, 120): (894.58, 898.17, 3607.23, 891.49, 892.86, 149.23),
           (6, 80, 120): (861.55, 866.41, 3611.23, 841.50, 846.20, 436.09),
           (6, 120, 120): (1320.16, 1330.26, 3661.32, 1257.83, 1262.94, 782.05)}
PT_TFT = {(4, 40, 60): (4566.71, 4658.65, 187.69, 4526.05, 4551.30, 69.31),
          (4, 40, 120): (9220.81, 9332.09, 491.68, 9196.53, 9239.49, 72.03),
          (4, 60, 60): (10531.94, 10830.26, 493.28, 10323.35, 10414.25, 113.02),
          (4, 60, 120): (21189.85, 21517.01, 1278.12, 21050.34, 21161.14, 117.41),
          (6, 80, 120): (27656.43, 28487.65, 2330.22, 26213.90, 26449.14, 367.95),
          (6, 120, 120): (67517.21, 68554.15, 3568.08, 60160.89, 60595.96, 659.23)}


def classe(name):
    """Return the (m, j, t) group of an instance name."""
    m, j, t = map(int, re.search(r"m=(\d+)_j=(\d+)_t=(\d+)", name).groups()); return (m, j, t)


def budget(obj, name, override=None):
    """Return the nominal budget of an instance from the group table, or the override."""
    if override: return override
    tab = PT_FMAX if obj == "fmax" else PT_TFT if obj == "tft" else None
    return tab[classe(name)][5] if tab else 3600.0


def semente_run(master, u):
    """Seed of run u derived from the master seed."""
    return (master % 100000) + u


def out_path(obj, tag):
    """Return the JSON-lines output file of an objective and tag."""
    return os.path.join(RESULTS, f"setII_{obj}_{tag}.jsonl")


def linhas_ok(path):
    """Read the valid lines of a JSON-lines file and count the damaged ones."""
    R, mau = [], 0
    if os.path.exists(path):
        for l in open(path, encoding="utf-8"):
            if not l.strip(): continue
            try: R.append(json.loads(l))
            except Exception: mau += 1
    if mau: print(f"[retomada] {mau} linha(s) corrompida(s) ignorada(s) em {os.path.basename(path)}", flush=True)
    return R


def done_keys(path):
    """Return the (instance, run) pairs already recorded."""
    return {(r["instance"], r["run"]) for r in linhas_ok(path)}


def grava(path, rec):
    """Append one record to a JSON-lines file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n"); fh.flush(); os.fsync(fh.fileno())


def run(a):
    """Run the pending (instance, run) pairs of a selection."""
    names = sample_names() if a.select == "sample" else sorted(os.path.basename(f) for f in glob.glob(os.path.join(INST_II, "ins*.csv")))
    path = out_path(a.obj, a.tag); done = done_keys(path)
    for u in range(1, a.runs + 1):
        for nm in names:
            if (nm, u) in done: continue
            tl = budget(a.obj, nm, a.time)
            t0 = time.time()
            r_seed = semente_run(a.seed, u)
            val, seqs, evals = pxeo.run_parallel(os.path.join(INST_II, nm), a.obj, tl, a.workers, seed=r_seed)
            inst = parse(os.path.join(INST_II, nm)); ev = evaluate(inst, seqs)
            assert ev[a.obj] == val
            rec = dict(instance=nm, objective=a.obj, run=u, value=val, all=ev, sequence=seqs, budget=tl,
                       seconds=round(time.time() - t0, 1), workers=a.workers, seed=r_seed, evals=evals, algo="px-eo/1")
            grava(path, rec)
            print(f"run {u} {nm[:40]:40s} {a.obj} = {val:7d}  ({rec['seconds']:.0f}s / {tl:.0f}s)", flush=True)


def report(a):
    """Summarize the recorded runs by group."""
    path = out_path(a.obj, a.tag)
    R = linhas_ok(path)
    by = {}
    for r in R: by.setdefault(r["instance"], []).append(r["value"])
    cal = {}
    with open(os.path.join(NPM_DIR, "reference_calmels_setii.csv")) as fh:
        for row in csv.DictReader(fh, delimiter=";"):
            cal[(int(row["m"]), int(row["j"]), int(row["t"]))] = float(row["best_" + a.obj])
    useo = {}
    for f in glob.glob(os.path.join(NPM_DIR, "results", "eo", "w1_600", f"{a.obj}_*.json")):
        d = json.load(open(f)); useo[d["instance"] + ".csv"] = d["value"]
    tab = PT_FMAX if a.obj == "fmax" else PT_TFT if a.obj == "tft" else {}
    cls = {}
    for nm, vals in by.items():
        c = classe(nm); cls.setdefault(c, []).append((min(vals), st.mean(vals), useo.get(nm)))
    print(f"\n{a.obj}: classe | n inst | runs | S* nosso | S nosso | US-EO@600 | PT S* | BRKGA S* | Calmels best | nosso vs PT | vs BRKGA | vs Calmels")
    for c in sorted(cls):
        L = cls[c]; sstar = st.mean(x[0] for x in L); smean = st.mean(x[1] for x in L)
        us = st.mean(x[2] for x in L if x[2] is not None) if any(x[2] is not None for x in L) else float("nan")
        pt = tab.get(c); calv = cal.get(c)
        line = f"{c} | {len(L)} | {len(by[next(iter(by))])} | {sstar:.2f} | {smean:.2f} | {us:.2f}"
        if pt: line += f" | {pt[3]:.2f} | {pt[0]:.2f}"
        else: line += " | - | -"
        line += f" | {calv:.0f}" if calv else " | -"
        if pt: line += f" | {100*(sstar-pt[3])/pt[3]:+.2f}% | {100*(sstar-pt[0])/pt[0]:+.2f}%"
        else: line += " | - | -"
        line += f" | {100*(sstar-calv)/calv:+.2f}%" if calv else " | -"
        print(line)
    print("Nota: PT/BRKGA/Calmels sao medias das 80 instancias da linha; a amostra tem 8 por linha -- a comparacao "
          "por linha so e conclusiva com --select all.")


def main(argv=None):
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--obj", default="fmax"); ap.add_argument("--select", default="sample", choices=["sample", "all"])
    ap.add_argument("--runs", type=int, default=1); ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--time", type=float, default=None, help="sobrescreve o orcamento do PT")
    ap.add_argument("--seed", type=int, default=20260910); ap.add_argument("--tag", default="pt_budget")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args(argv)
    if a.report: report(a)
    else: run(a)


if __name__ == "__main__":
    main()
