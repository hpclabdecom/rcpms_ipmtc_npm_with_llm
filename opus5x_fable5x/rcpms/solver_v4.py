"""Exact repacking of two machines, added to the BS-EO move set.

Importing this module extends solver_v3.candidates with move F: the blocks of the
critical machine and of another machine are re-partitioned between the two.
"""
import random, time, sys, os, pickle, itertools
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rcpms_core import load_instance
from solver_v2 import S, jobs_by_tool, tool_weights, randomized_packing, exact_packing, build, best_subset
import solver_v3 as v3

INF = float("inf")


def repack_two(cur, i, j, tax, ch):
    """Re-partition the blocks of machines i and j between the two machines, optionally slicing one
    block, and return the candidates.
    """
    out = []
    pool = {}
    for mach in (i, j):
        for b in cur.mseq[mach]:
            pool.setdefault(cur.tool[b], []).extend(cur.jobs[b])
    tools = list(pool)
    if not tools or len(tools) > 8:
        return out
    weights = {f: sum(tax[x] for x in pool[f]) for f in tools}

    def make(sideA, sliced=None):
        """Build the candidate solution that puts the blocks of sideA on machine i and the others on
        machine j.
        """
        s2 = cur.clone()
        for mach in (i, j):
            for b in list(s2.mseq[mach]):
                del s2.jobs[b], s2.work[b], s2.tool[b]
            s2.mseq[mach] = []
        for f in tools:
            jobs = list(pool[f])
            if sliced and sliced[0] == f:
                sub = set(sliced[1])
                jb_a = [x for x in jobs if x not in sub]
                jb_b = [x for x in jobs if x in sub]
                tgtA = i if (f in sideA) else j
                tgtB = sliced[2]
                if jb_a:
                    nb = s2.new_bid(); s2.tool[nb] = f; s2.jobs[nb] = jb_a
                    s2.work[nb] = sum(tax[x] for x in jb_a); s2.mseq[tgtA].append(nb)
                if jb_b:
                    nb = s2.new_bid(); s2.tool[nb] = f; s2.jobs[nb] = jb_b
                    s2.work[nb] = sum(tax[x] for x in jb_b); s2.mseq[tgtB].append(nb)
            else:
                tgt = i if f in sideA else j
                nb = s2.new_bid(); s2.tool[nb] = f; s2.jobs[nb] = jobs
                s2.work[nb] = sum(tax[x] for x in jobs); s2.mseq[tgt].append(nb)
        if not s2.mseq[i] or not s2.mseq[j]:
            return None
        return s2

    scored_parts = []
    for mask in range(1, 1 << len(tools)):
        sideA = {tools[k] for k in range(len(tools)) if mask >> k & 1}
        la = sum(weights[f] for f in sideA) + ch * max(0, len(sideA) - 1)
        lb = sum(weights[f] for f in tools if f not in sideA) + ch * max(0, len(tools) - len(sideA) - 1)
        if len(sideA) == len(tools):
            continue
        scored_parts.append((max(la, lb), abs(la - lb), sideA))
    scored_parts.sort(key=lambda x: (x[0], x[1]))
    for _, diff, sideA in scored_parts[:6]:
        s2 = make(sideA)
        if s2:
            out.append(s2)
        if diff > 12:
            la = sum(weights[f] for f in sideA) + ch * max(0, len(sideA) - 1)
            lbv = sum(weights[f] for f in tools if f not in sideA) + ch * max(0, len(tools) - len(sideA) - 1)
            heavy_side = sideA if la > lbv else [f for f in tools if f not in sideA]
            light_mach = j if la > lbv else i
            f = max(heavy_side, key=lambda f: weights[f])
            if len(pool[f]) >= 2:
                sub, sm = best_subset(pool[f], tax, (abs(la - lbv) + ch) // 2)
                if sub and 0 < sm < weights[f]:
                    s2 = make(sideA, sliced=(f, sub, light_mach))
                    if s2:
                        out.append(s2)
    return out


_orig_candidates = v3.candidates

def candidates(cur, fin, idle, rng, wide=False):
    """Candidate moves of solver_v3 plus the two-machine repacking of the critical machine."""
    out = _orig_candidates(cur, fin, idle, rng, wide)
    inst = cur.inst
    m, ch, tax = inst["m"], inst["change"], inst["tax"]
    crit = max(range(m), key=lambda i: fin[i])
    order = sorted(range(m), key=lambda i: fin[i])
    span = m if wide else 3
    for j in order[:span]:
        if j != crit:
            out.extend(repack_two(cur, crit, j, tax, ch))
    return out

v3.candidates = candidates
solve = v3.solve


if __name__ == "__main__":
    path = sys.argv[1]
    budget = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    ckpt = sys.argv[4] if len(sys.argv) > 4 else None
    used = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0
    best, mk = solve(path, budget, seed, ckpt=ckpt, used_before=used)
    print("MAKESPAN", mk)
