"""Move set and punctuated-equilibrium search of BS-EO.

Candidate moves act on blocks around the critical machine: move, re-slice, swap,
reorder and merge. Descent takes the best improving candidate; the extremal kick
selects a candidate by power-law rank (exponent tau); a stall counter triggers a
restart from a new packing.
"""
import random, time, sys, os, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rcpms_core import load_instance, evaluate, evaluate_detail
from solver_v2 import S, jobs_by_tool, tool_weights, randomized_packing, exact_packing, build, best_subset

INF = float("inf")


def candidates(cur, fin, idle, rng, wide=False):
    """Generate neighbor solutions by moving, re-slicing, swapping, reordering and merging blocks
    around the critical machine.
    """
    inst = cur.inst
    m, ch, tax = inst["m"], inst["change"], inst["tax"]
    crit = max(range(m), key=lambda i: fin[i])
    order = sorted(range(m), key=lambda i: fin[i])
    span = m if wide else max(3, m // 2)
    out = []
    seq_c = cur.mseq[crit]

    if len(seq_c) > 1:
        for b in list(seq_c):
            for j in order[:span]:
                if j == crit:
                    continue
                positions = {0, len(cur.mseq[j])}
                for k, bb in enumerate(cur.mseq[j]):
                    if cur.tool[bb] == cur.tool[b]:
                        positions.update((k, k + 1))
                for pos in positions:
                    s2 = cur.clone()
                    s2.mseq[crit].remove(b)
                    s2.mseq[j].insert(pos, b)
                    out.append(s2)
    tool_locs = {}
    for i in range(m):
        for b in cur.mseq[i]:
            tool_locs.setdefault(cur.tool[b], []).append((i, b))
    for b in list(seq_c):
        f = cur.tool[b]
        njobs = len(cur.jobs[b])
        if njobs < 2:
            continue
        partners = [x for x in tool_locs[f] if x[1] != b]
        for j in order[:3 if not wide else m]:
            if j == crit:
                continue
            gap = fin[crit] - fin[j]
            if gap < 8:
                continue
            has_partner_here = [x for x in partners if x[0] == j]
            targets = {gap // 2}
            if not has_partner_here:
                targets.add(max(4, gap - ch - 2))
            for target in targets:
                sub, sm = best_subset(cur.jobs[b], tax, target)
                if not sub or sm == 0 or len(sub) >= njobs:
                    continue
                if has_partner_here:
                    s2 = cur.clone()
                    tb = has_partner_here[0][1]
                    s2.jobs[b] = [x for x in s2.jobs[b] if x not in sub]
                    s2.work[b] -= sm
                    s2.jobs[tb].extend(sub); s2.work[tb] += sm
                    out.append(s2)
                else:
                    for last in (True, False):
                        s2 = cur.clone()
                        s2.jobs[b] = [x for x in s2.jobs[b] if x not in sub]
                        s2.work[b] -= sm
                        nb = s2.new_bid()
                        s2.tool[nb] = f; s2.jobs[nb] = sub; s2.work[nb] = sm
                        if last:
                            s2.mseq[j].append(nb)
                        else:
                            s2.mseq[j].insert(0, nb)
                        out.append(s2)
    for b in seq_c:
        for j in order[:2]:
            if j == crit:
                continue
            for b2 in cur.mseq[j]:
                if cur.work[b2] < cur.work[b]:
                    s2 = cur.clone()
                    ic = s2.mseq[crit].index(b); ij = s2.mseq[j].index(b2)
                    s2.mseq[crit][ic] = b2; s2.mseq[j][ij] = b
                    out.append(s2)
    for i in range(m):
        if (idle[i] > 4 or i == crit) and len(cur.mseq[i]) > 1:
            L = len(cur.mseq[i])
            for k in range(L):
                for k2 in (0, L - 1):
                    if k == k2:
                        continue
                    s2 = cur.clone()
                    blk = s2.mseq[i].pop(k)
                    s2.mseq[i].insert(k2, blk)
                    out.append(s2)
    for f, lst in tool_locs.items():
        if len(lst) > 1:
            for (i1, b1) in lst:
                for (i2, b2) in lst:
                    if b1 == b2 or i1 == max(range(m), key=lambda i: fin[i]):
                        continue
                    s2 = cur.clone()
                    s2.jobs[b1].extend(s2.jobs[b2]); s2.work[b1] += s2.work[b2]
                    s2.mseq[i2].remove(b2)
                    del s2.jobs[b2], s2.work[b2], s2.tool[b2]
                    out.append(s2)
    return out


def descend(cur, mk, deadline, counter):
    """Apply best-improvement descent over the candidate moves until no candidate improves or the
    deadline passes.
    """
    while time.perf_counter() < deadline:
        _, fin, idle = cur.eval_detail()
        cands = candidates(cur, fin, idle, None, wide=False)
        best_c, best_mk = None, mk
        for s2 in cands:
            mk2 = s2.eval_mk()
            counter[0] += 1
            if mk2 < best_mk:
                best_mk, best_c = mk2, s2
        if best_c is None:
            return cur, mk
        cur, mk = best_c, best_mk
    return cur, mk


def eo_kick(cur, rng, tau, counter):
    """Perturb the solution by a candidate chosen by power-law rank over the evaluated candidates
    (extremal optimization).
    """
    _, fin, idle = cur.eval_detail()
    cands = candidates(cur, fin, idle, rng, wide=True)
    if not cands:
        return cur, INF
    scored = []
    for s2 in cands:
        mk2 = s2.eval_mk()
        counter[0] += 1
        scored.append((mk2, s2))
    scored.sort(key=lambda x: x[0])
    K = len(scored)
    z = rng.random()
    wsum = sum(k ** -tau for k in range(1, K + 1))
    acc = 0.0
    for i in range(K):
        acc += (i + 1) ** -tau
        if z <= acc / wsum:
            return scored[i][1], scored[i][0]
    return scored[-1][1], scored[-1][0]


def solve(inst_path, budget, seed=1, tau=1.15, stall=30, verbose=True, ckpt=None, used_before=0.0):
    """Run descent and extremal kicks with restarts from new packings within the budget; return the
    best solution and makespan.
    """
    inst = load_instance(inst_path)
    rng = random.Random(seed * 7919 + int(used_before * 131))
    t0 = time.perf_counter()
    deadline = t0 + budget
    counter = [0]
    gbest, gbest_mk, restarts = None, INF, 0
    if ckpt and os.path.exists(ckpt):
        with open(ckpt, "rb") as fh:
            d = pickle.load(fh)
        gbest_mk = d["mk"]
        gbest = S(inst)
        gbest.tool, gbest.work, gbest.jobs, gbest.mseq = d["tool"], d["work"], d["jobs"], d["mseq"]
        restarts = d.get("restarts", 0)

    def new_start():
        """Return a new starting solution: the exact mold packing first, randomized packings
        afterwards.
        """
        nonlocal restarts
        if restarts == 0 and gbest is None:
            a = exact_packing(inst, min(1.5, budget * 0.05))
        else:
            a = randomized_packing(inst, rng, noise=0.25)
        restarts += 1
        return build(inst, a)

    cur = gbest.clone() if gbest is not None else new_start()
    mk = cur.eval_mk()
    kicks_no_gain = 0
    while time.perf_counter() < deadline:
        cur, mk = descend(cur, mk, deadline, counter)
        if mk < gbest_mk:
            gbest_mk, gbest = mk, cur.clone()
            kicks_no_gain = 0
            if verbose:
                print(f"    imp {gbest_mk} @{time.perf_counter()-t0:.0f}s ev={counter[0]}")
        else:
            kicks_no_gain += 1
        if time.perf_counter() >= deadline:
            break
        if kicks_no_gain >= stall:
            cur = new_start()
            mk = cur.eval_mk()
            kicks_no_gain = 0
        else:
            cur, mk = eo_kick(cur, rng, tau, counter)
    if ckpt and gbest is not None:
        with open(ckpt, "wb") as fh:
            pickle.dump({"mk": gbest_mk, "tool": gbest.tool, "work": gbest.work,
                         "jobs": gbest.jobs, "mseq": gbest.mseq, "restarts": restarts}, fh)
    if verbose:
        print(f"  final mk={gbest_mk} evals={counter[0]} t={time.perf_counter()-t0:.1f}s restarts={restarts}")
    return gbest, gbest_mk


if __name__ == "__main__":
    path = sys.argv[1]
    budget = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    ckpt = sys.argv[4] if len(sys.argv) > 4 else None
    used = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0
    best, mk = solve(path, budget, seed, ckpt=ckpt, used_before=used)
    print("MAKESPAN", mk)
