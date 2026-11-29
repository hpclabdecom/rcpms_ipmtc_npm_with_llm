"""Block-structured representation of RCPMS schedules and the base search of BS-EO.

A schedule is a set of blocks (a mold and the jobs processed with it) placed in
sequence on each machine. This module holds the representation, the constructive
packings (randomized and exact over mold workloads), the subset-sum helper used to
slice blocks, and the extremal-optimization loop that solver_v3/bseo extend.
"""
import random, time, math, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rcpms_core import load_instance, evaluate, evaluate_detail, flatten

INF = float("inf")


class S:
    """Block-structured RCPMS solution: per-block mold, workload and jobs, and the block sequence of
    each machine.
    """
    __slots__ = ("inst", "tool", "work", "jobs", "mseq")

    def __init__(self, inst):
        """Create an empty solution for an instance."""
        self.inst = inst
        self.tool = {}
        self.work = {}
        self.jobs = {}
        self.mseq = [[] for _ in range(inst["m"])]

    def clone(self):
        """Return an independent copy of the solution."""
        c = S(self.inst)
        c.tool = dict(self.tool)
        c.work = dict(self.work)
        c.jobs = {b: list(j) for b, j in self.jobs.items()}
        c.mseq = [list(x) for x in self.mseq]
        return c

    def new_bid(self):
        """Return an unused block identifier."""
        return max(self.tool) + 1 if self.tool else 0

    def compose(self):
        """Translate the block structure into the permutation and cut vectors of the evaluator."""
        perm = []; cs = []; ce = []
        for seq in self.mseq:
            cs.append(len(perm))
            for b in seq:
                perm.extend(self.jobs[b])
            ce.append(len(perm))
        return perm, cs, ce

    def eval_detail(self):
        """Evaluate the solution and return makespan, machine finishing times and idle times (infinite
        if a machine is empty).
        """
        perm, cs, ce = self.compose()
        for a, b in zip(cs, ce):
            if a == b:
                return INF, [INF] * self.inst["m"], [0] * self.inst["m"]
        return evaluate_detail(perm, cs, ce, self.inst)

    def eval_mk(self):
        """Return the makespan of the solution (infinite if a machine is empty)."""
        perm, cs, ce = self.compose()
        for a, b in zip(cs, ce):
            if a == b:
                return INF
        return evaluate(perm, cs, ce, self.inst)


def jobs_by_tool(inst):
    """Group job indices by the mold they require."""
    out = [[] for _ in range(inst["t"])]
    for j, f in enumerate(inst["tools"]):
        out[f].append(j)
    return out


def tool_weights(inst):
    """Return the total processing time of the jobs of each mold."""
    W = [0] * inst["t"]
    for f, tx in zip(inst["tools"], inst["tax"]):
        W[f] += tx
    return W


def randomized_packing(inst, rng, noise=0.15):
    """Assign whole molds to machines by noisy longest-processing-time packing."""
    W = tool_weights(inst)
    m, ch = inst["m"], inst["change"]
    order = sorted(range(inst["t"]), key=lambda f: -W[f] * (1 + rng.uniform(-noise, noise)))
    loads = [0] * m
    cnt = [0] * m
    assign = [[] for _ in range(m)]
    for f in order:
        j = min(range(m), key=lambda i: loads[i] + W[f] + (ch if cnt[i] else 0))
        loads[j] += W[f] + (ch if cnt[j] else 0)
        cnt[j] += 1
        assign[j].append(f)
    return assign


def exact_packing(inst, time_limit=1.5):
    """Assign whole molds to machines minimizing the largest load (workload plus setups) by depth-first
    search within a time limit.
    """
    W = tool_weights(inst)
    t, m, ch = inst["t"], inst["m"], inst["change"]
    order = sorted(range(t), key=lambda f: -W[f])
    best = [INF, None]
    loads = [0] * m; counts = [0] * m
    assign = [[] for _ in range(m)]
    t0 = time.perf_counter()

    def dfs(i):
        """Place the i-th heaviest mold on every machine in turn, pruning by the incumbent maximum
        load.
        """
        if time.perf_counter() - t0 > time_limit:
            return
        if i == len(order):
            if max(loads) < best[0]:
                best[0] = max(loads); best[1] = [list(a) for a in assign]
            return
        f = order[i]
        seen = set()
        for j in range(m):
            key = (loads[j], counts[j])
            if key in seen:
                continue
            seen.add(key)
            add = W[f] + (ch if counts[j] else 0)
            if loads[j] + add >= best[0]:
                continue
            loads[j] += add; counts[j] += 1; assign[j].append(f)
            dfs(i + 1)
            loads[j] -= add; counts[j] -= 1; assign[j].pop()
    dfs(0)
    return best[1] if best[1] else randomized_packing(inst, random.Random(0))


def build(inst, assign):
    """Build a block-structured solution in which each mold forms one block on its assigned machine.
    """
    st = S(inst)
    jb = jobs_by_tool(inst)
    bid = 0
    for mach, tools in enumerate(assign):
        for f in tools:
            st.tool[bid] = f; st.jobs[bid] = list(jb[f])
            st.work[bid] = sum(inst["tax"][j] for j in jb[f])
            st.mseq[mach].append(bid)
            bid += 1
    return st


def best_subset(jobs, tax, target, cap_extra=40):
    """Return a subset of jobs whose processing times sum as close as possible to a target (subset-sum
    by dynamic programming).
    """
    parent = {0: None}
    for j in jobs:
        w = tax[j]
        for sm in list(parent):
            ns = sm + w
            if ns <= target + cap_extra and ns not in parent:
                parent[ns] = (sm, j)
    bestsum = min(parent, key=lambda sm: (abs(sm - target), -sm))
    sub = []
    sm = bestsum
    while parent[sm] is not None:
        sm, job = parent[sm]
        sub.append(job)
    if sum(tax[j] for j in sub) != bestsum or len(sub) != len(set(sub)):
        raise AssertionError(
            f"best_subset reconstruction inconsistent: {sub} sums to "
            f"{sum(tax[j] for j in sub)}, expected {bestsum}")
    return sub, bestsum


def eo(st, deadline, rng, tau=1.35, stag_limit=220, report=None, best_known=INF):
    """Extremal-optimization loop over the block structure: rank candidate moves around the critical
    machine and accept by power-law rank.
    """
    inst = st.inst
    m, ch, tax = inst["m"], inst["change"], inst["tax"]
    cur = st
    mk, fin, idle = cur.eval_detail()
    best, best_mk = cur.clone(), mk
    evals, stag = 1, 0
    jb = jobs_by_tool(inst)

    while time.perf_counter() < deadline:
        crit = max(range(m), key=lambda i: fin[i])
        order_light = sorted(range(m), key=lambda i: fin[i])
        cands = []
        seq_c = cur.mseq[crit]

        def try_struct(s2):
            """Evaluate a candidate structure and record it in the candidate list."""
            nonlocal evals
            mk2 = s2.eval_mk()
            evals += 1
            cands.append((mk2, s2))

        for b in list(seq_c):
            if len(seq_c) <= 1:
                break
            for j in order_light[:max(3, m // 2)]:
                if j == crit:
                    continue
                positions = {0, len(cur.mseq[j])}
                for k, bb in enumerate(cur.mseq[j]):
                    if cur.tool[bb] == cur.tool[b]:
                        positions.add(k); positions.add(k + 1)
                for pos in positions:
                    s2 = cur.clone()
                    s2.mseq[crit].remove(b)
                    s2.mseq[j].insert(pos, b)
                    try_struct(s2)
        for b in list(seq_c):
            if len(cur.jobs[b]) < 2:
                continue
            f = cur.tool[b]
            for j in order_light[:3]:
                if j == crit:
                    continue
                gap = fin[crit] - fin[j]
                if gap < 8:
                    continue
                for target in {gap // 2, max(4, gap - ch - 2)}:
                    sub, sm = best_subset(cur.jobs[b], tax, target)
                    if not sub or sm == 0 or len(sub) >= len(cur.jobs[b]):
                        continue
                    s2 = cur.clone()
                    s2.jobs[b] = [x for x in s2.jobs[b] if x not in sub]
                    s2.work[b] -= sm
                    tgt = None
                    for bb in s2.mseq[j]:
                        if s2.tool[bb] == f:
                            tgt = bb; break
                    if tgt is not None:
                        s2.jobs[tgt].extend(sub); s2.work[tgt] += sm
                    else:
                        nb = s2.new_bid()
                        s2.tool[nb] = f; s2.jobs[nb] = sub; s2.work[nb] = sm
                        s2.mseq[j].append(nb)
                    try_struct(s2)
        for b in seq_c:
            for j in order_light[:2]:
                if j == crit:
                    continue
                for b2 in cur.mseq[j]:
                    if cur.work[b2] < cur.work[b]:
                        s2 = cur.clone()
                        ic = s2.mseq[crit].index(b); ij = s2.mseq[j].index(b2)
                        s2.mseq[crit][ic] = b2; s2.mseq[j][ij] = b
                        try_struct(s2)
        for i in range(m):
            if idle[i] > 4 and len(cur.mseq[i]) > 1:
                for k in range(len(cur.mseq[i])):
                    for k2 in range(len(cur.mseq[i])):
                        if k == k2:
                            continue
                        s2 = cur.clone()
                        blk = s2.mseq[i].pop(k)
                        s2.mseq[i].insert(k2, blk)
                        try_struct(s2)
        seen_tools = {}
        for i in range(m):
            for b in cur.mseq[i]:
                seen_tools.setdefault(cur.tool[b], []).append((i, b))
        for f, lst in seen_tools.items():
            if len(lst) > 1:
                for (i1, b1) in lst:
                    for (i2, b2) in lst:
                        if b1 == b2 or i1 == crit:
                            continue
                        s2 = cur.clone()
                        s2.jobs[b1].extend(s2.jobs[b2])
                        s2.work[b1] += s2.work[b2]
                        s2.mseq[i2].remove(b2)
                        del s2.jobs[b2], s2.work[b2], s2.tool[b2]
                        try_struct(s2)

        if not cands:
            break
        cands.sort(key=lambda x: x[0])
        K = len(cands)
        z = rng.random()
        wsum = sum(k ** -tau for k in range(1, K + 1))
        acc = 0.0; pick = K - 1
        for i in range(K):
            acc += (i + 1) ** -tau
            if z <= acc / wsum:
                pick = i; break
        mk, cur = cands[pick]
        _, fin, idle = cur.eval_detail()
        if mk < best_mk:
            best_mk = mk; best = cur.clone(); stag = 0
            if report:
                report(best_mk, evals)
        else:
            stag += 1
        if stag > stag_limit:
            return best, best_mk, evals, True
    return best, best_mk, evals, False


def solve(inst_path, budget, seed=1, tau=1.35, verbose=True, ckpt=None, used_before=0.0):
    """Run the base solver on one instance within a wall-clock budget, with optional checkpointing;
    return the best solution and makespan.
    """
    import pickle
    inst = load_instance(inst_path)
    rng = random.Random(seed + int(used_before * 131))
    t0 = time.perf_counter()
    deadline = t0 + budget
    gbest, gbest_mk, tot_evals, restarts = None, INF, 0, 0
    if ckpt and os.path.exists(ckpt):
        with open(ckpt, "rb") as fh:
            data = pickle.load(fh)
        gbest_mk = data["mk"]
        gbest = S(inst)
        gbest.tool = data["tool"]; gbest.work = data["work"]
        gbest.jobs = data["jobs"]; gbest.mseq = data["mseq"]
        restarts = data.get("restarts", 0)
    first = gbest is None
    while time.perf_counter() < deadline:
        if first:
            assign = exact_packing(inst, min(1.5, budget * 0.05))
            st = build(inst, assign)
            first = False
        elif gbest is not None and restarts % 3 == 0:
            st = gbest.clone()
        else:
            st = build(inst, randomized_packing(inst, rng))
        restarts += 1
        best, mk, ev, _ = eo(st, deadline, rng, tau=tau,
                             report=(lambda b, e: print(f"    imp {b} @{time.perf_counter()-t0:.0f}s")) if verbose else None,
                             best_known=gbest_mk)
        tot_evals += ev
        if mk < gbest_mk:
            gbest_mk, gbest = mk, best
    if ckpt:
        with open(ckpt, "wb") as fh:
            pickle.dump({"mk": gbest_mk, "tool": gbest.tool, "work": gbest.work,
                         "jobs": gbest.jobs, "mseq": gbest.mseq, "restarts": restarts}, fh)
    if verbose:
        print(f"  final mk={gbest_mk} evals={tot_evals} t={time.perf_counter()-t0:.1f}s restarts={restarts}")
    return gbest, gbest_mk


if __name__ == "__main__":
    path = sys.argv[1]
    budget = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    ckpt = sys.argv[4] if len(sys.argv) > 4 else None
    used = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0
    best, mk = solve(path, budget, seed, ckpt=ckpt, used_before=used)
    print("MAKESPAN", mk)
