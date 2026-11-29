"""BS-EO: block-structured extremal optimization for RCPMS (sequential core).

Combines the move set of solver_v3 and solver_v4 with fine re-slicing of blocks
to balance the critical machine with machines that are almost as loaded.
"""
import random, time, sys, os, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rcpms_core import load_instance
from solver_v2 import S, jobs_by_tool, tool_weights, randomized_packing, exact_packing, build, best_subset
import solver_v3 as v3
import solver_v4

_v4_candidates = v3.candidates


def candidates(cur, fin, idle, rng, wide=False):
    """Candidate moves of solver_v4 plus fine re-slices that shift a subset of a critical block to a
    machine with a small finishing-time gap.
    """
    out = _v4_candidates(cur, fin, idle, rng, wide)
    inst = cur.inst
    m, tax = inst["m"], inst["tax"]
    crit = max(range(m), key=lambda i: fin[i])
    order = sorted(range(m), key=lambda i: fin[i])
    tool_locs = {}
    for i in range(m):
        for b in cur.mseq[i]:
            tool_locs.setdefault(cur.tool[b], []).append((i, b))
    for b in list(cur.mseq[crit]):
        f = cur.tool[b]
        if len(cur.jobs[b]) < 2:
            continue
        for (j, tb) in tool_locs.get(f, []):
            if j == crit:
                continue
            gap = fin[crit] - fin[j]
            if 2 <= gap < 10:
                sub, sm = best_subset(cur.jobs[b], tax, max(1, gap // 2))
                if sub and 0 < sm < cur.work[b]:
                    s2 = cur.clone()
                    s2.jobs[b] = [x for x in s2.jobs[b] if x not in sub]
                    s2.work[b] -= sm
                    s2.jobs[tb].extend(sub)
                    s2.work[tb] += sm
                    out.append(s2)
    return out


v3.candidates = candidates
solve = v3.solve

if __name__ == "__main__":
    path = sys.argv[1]
    budget = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    ckpt = sys.argv[4] if len(sys.argv) > 4 else None
    used = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0
    best, mk = solve(path, budget, seed, ckpt=ckpt, used_before=used, verbose=False)
    print("MAKESPAN", mk)
