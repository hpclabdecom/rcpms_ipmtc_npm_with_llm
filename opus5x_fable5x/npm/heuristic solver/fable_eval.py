"""Independent pure-Python evaluator of SSP-NPM schedules.

Reads Calmels' instance format and evaluates a schedule (one job sequence per machine)
with KTNS (keep tool needed soonest) loading under the three objectives. Every
schedule written by the campaigns is re-evaluated with this module.
"""
import csv, glob, json, os, re, sys
from functools import lru_cache

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from paths import INST_I as INST_DIR, MATH_MODEL as REF_DIR, NPM_DIR as _NPM
RES_DIR = _os.path.join(_NPM, "results", "cpsat", "w16_3600")


def parse(path):
    """Read an SSP-NPM instance (machines, jobs, tools, capacities, switch times, processing times and
    job tools).
    """
    rows = [l.strip().split(";") for l in open(path) if l.strip()]
    m, j, t = (int(x) for x in rows[0][:3])
    cap = [int(x) for x in rows[1][:m]]
    sw = [int(x) for x in rows[2][:m]]
    proc = [[int(x) for x in rows[3 + k][:j]] for k in range(m)]
    mat = [[int(x) for x in rows[3 + m + k][:j]] for k in range(t)]
    tools = [frozenset(k for k in range(t) if mat[k][jj] == 1) for jj in range(j)]
    return dict(m=m, j=j, t=t, cap=cap, sw=sw, proc=proc, tools=tools)


def ktns_insertions(seq, tools, cap):
    """Return the KTNS tool insertions before each job of a sequence on a magazine of capacity cap.
    """
    n = len(seq)
    if n == 0:
        return []
    INF = 10 ** 9
    need = [tools[jb] for jb in seq]
    alltools = set().union(*need)
    nxt = {u: [INF] * (n + 1) for u in alltools}
    for u in alltools:
        for i in range(n - 1, -1, -1):
            nxt[u][i] = i if u in need[i] else nxt[u][i + 1]
    mag = set(need[0])
    others = sorted((u for u in alltools if u not in mag), key=lambda u: nxt[u][1])
    for u in others:
        if len(mag) >= cap:
            break
        mag.add(u)
    ins = [0]
    for i in range(1, n):
        missing = [u for u in need[i] if u not in mag]
        ins.append(len(missing))
        for u in missing:
            if len(mag) >= cap:
                cand = [v for v in mag if v not in need[i]]
                victim = max(cand, key=lambda v: nxt[v][i])
                mag.remove(victim)
            mag.add(u)
    return ins


def evaluate(inst, sequence):
    """Return makespan, total flow time and tool switches of a schedule, checking that every job
    appears once.
    """
    m, cap, sw, proc, tools = inst["m"], inst["cap"], inst["sw"], inst["proc"], inst["tools"]
    seen = [jb for s in sequence for jb in s]
    assert sorted(seen) == list(range(inst["j"])), "cada job exatamente uma vez"
    assert len(sequence) == m
    ts = 0
    tft = 0
    fmax = 0
    for k in range(m):
        seq = sequence[k]
        for jb in seq:
            assert len(tools[jb]) <= cap[k], f"job {jb} nao cabe na maquina {k}"
        ins = ktns_insertions(seq, tools, cap[k])
        ts += sum(ins)
        c = 0
        for pos, jb in enumerate(seq):
            c += proc[k][jb] + (sw[k] * ins[pos] if pos > 0 else 0)
            tft += c
        fmax = max(fmax, c)
    return dict(ts=ts, tft=tft, fmax=fmax)


def tft_exact(inst, k, seq, limit_states=2_000_000):
    """Total flow time of a machine sequence computed by an exact magazine-state dynamic program
    (independent check of KTNS).
    """
    cap, sw, proc, tools = inst["cap"][k], inst["sw"][k], inst["proc"][k], inst["tools"]
    n = len(seq)
    if n == 0:
        return 0
    from itertools import combinations
    need = [tools[jb] for jb in seq]
    alltools = sorted(set().union(*need))
    states = {}
    extra = [u for u in alltools if u not in need[0]]
    base = 0
    for i in range(n):
        base += (n - i) * proc[seq[i]]
    cur = {}
    for r in range(0, min(cap - len(need[0]), len(extra)) + 1):
        for comb in combinations(extra, r):
            cur[frozenset(need[0]) | frozenset(comb)] = 0
    for i in range(1, n):
        nxt = {}
        w = sw * (n - i)
        req = need[i]
        future = set().union(*need[i:])
        for S, cost in cur.items():
            missing = req - S
            keep_pool = [u for u in S if u not in req and u in future]
            base_set = set(req) | set()
            room = cap - len(req)
            newcost = cost + w * len(missing)
            for r in range(0, min(room, len(keep_pool)) + 1):
                for comb in combinations(keep_pool, r):
                    S2 = frozenset(req) | frozenset(comb)
                    if nxt.get(S2, 10 ** 18) > newcost:
                        nxt[S2] = newcost
            if len(nxt) > limit_states:
                return None
        cur = nxt
    return base + min(cur.values())


def load_ref():
    """Read Calmels' MILP results for the three objectives."""
    ref = {}
    for obj in ("ts", "tft", "fmax"):
        rows = list(csv.DictReader(open(f"{REF_DIR}/results_math_{obj}.csv"), delimiter=";"))
        for r in rows:
            v = r[obj]
            try:
                val = float(v)
            except ValueError:
                val = None
            try:
                gap = float(r["gap"])
            except ValueError:
                gap = None
            ref[(obj, int(r["instance"]))] = dict(value=val, seconds=float(r["time(s)"]), gap=gap, m=int(r["m"]), j=int(r["j"]), t=int(r["t"]))
    return ref


def inst_path(i):
    """Return the file of SSP-NPM-I instance i."""
    g = glob.glob(f"{INST_DIR}/ins{i}_*.csv")
    assert len(g) == 1, (i, g)
    return g[0]


if __name__ == "__main__":
    ref = load_ref()
    out = []
    for obj in ("ts", "tft", "fmax"):
        for i in range(1, 161):
            d = json.load(open(f"{RES_DIR}/{obj}_{i}.json"))
            inst = parse(inst_path(i))
            ev = evaluate(inst, d["sequence"])
            rec = dict(obj=obj, i=i, status=d["status"], value=d["value"], lb=d.get("lower_bound"),
                       seconds=d["seconds"], limit=d["requested_limit"], workers=d["workers"],
                       eval=ev, m=inst["m"], j=inst["j"], t=inst["t"],
                       pub=ref[(obj, i)])
            out.append(rec)
    json.dump(out, open("/home/claude/npm_audit/eval_w16_3600.json", "w"), indent=1)
    print("ok", len(out))
