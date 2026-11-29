"""Cross-entropy model for the BS-EO+CEM variant.

Local optima are summarized by mold pairings (molds sharing a machine), split molds
and solo molds; a cross-entropy model learned from elite local optima samples new
block structures used as restart points.
"""
import random, time, sys, os, pickle, itertools
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rcpms_core import load_instance
from solver_v2 import S, jobs_by_tool, tool_weights, randomized_packing, exact_packing, build, best_subset
import solver_v3 as v3
import bseo

INF = float("inf")
ELITE_CAP = 40
RHO = 0.01
ALPHA = 0.35
BETA = 0.7


def signature(st):
    """Return a canonical signature of the mold sets of the machines, used to detect repeated local
    optima.
    """
    return tuple(sorted(tuple(sorted(st.tool[b] for b in seq)) for seq in st.mseq))


def extract_stats(st):
    """Extract mold pairings, split molds and solo molds from a solution."""
    pairs, splits, solos = set(), {}, set()
    cnt = {}
    for seq in st.mseq:
        tools = [st.tool[b] for b in seq]
        for f in tools:
            cnt[f] = cnt.get(f, 0) + 1
        uniq = sorted(set(tools))
        if len(uniq) == 1:
            solos.add(uniq[0])
        for a, b in itertools.combinations(uniq, 2):
            pairs.add((a, b))
    for f, c in cnt.items():
        if c > 1:
            splits[f] = c
    return pairs, splits, solos


class Model:
    """Cross-entropy model over mold pairings (A), split probabilities (q) and solo probabilities (s).
    """
    def __init__(self, inst):
        """Initialize uniform pairing weights and default split and solo probabilities."""
        t = inst["t"]
        self.t = t
        self.A = [[1.0] * t for _ in range(t)]
        self.q = [0.25] * t
        self.s = [0.25] * t

    def update(self, elites):
        """Smooth the model towards the statistics of the elite local optima."""
        if not elites:
            return
        t = self.t
        n = len(elites)
        cA = [[0.0] * t for _ in range(t)]
        cq = [0.0] * t
        cs = [0.0] * t
        for (_, _, pairs, splits, solos) in elites:
            for (a, b) in pairs:
                cA[a][b] += 1.0
                cA[b][a] += 1.0
            for f in splits:
                cq[f] += 1.0
            for f in solos:
                cs[f] += 1.0
        for f in range(t):
            self.q[f] = (1 - ALPHA) * self.q[f] + ALPHA * (cq[f] / n)
            self.s[f] = (1 - ALPHA) * self.s[f] + ALPHA * (cs[f] / n)
            for g in range(t):
                self.A[f][g] = (1 - ALPHA) * self.A[f][g] + ALPHA * (cA[f][g] / n)


def sample_structure(inst, model, rng, c_target):
    """Sample a block structure from the model and pack it onto the machines."""
    t, m, ch, tax = inst["t"], inst["m"], inst["change"], inst["tax"]
    W = tool_weights(inst)
    jb = jobs_by_tool(inst)

    order_q = sorted(range(t), key=lambda f: -(model.q[f] * (0.5 + W[f] / max(W))))
    K = []
    for f in order_q:
        if len(K) >= 3:
            break
        if rng.random() < min(0.85, model.q[f] + (0.25 if W[f] > c_target * 0.8 else 0)):
            K.append(f)
    wholes = [f for f in range(t) if f not in K]

    groups = [[] for _ in range(m)]
    loads = [0.0] * m
    order_w = sorted(wholes, key=lambda f: -W[f])
    for f in order_w:
        weights = []
        for i in range(m):
            if not groups[i]:
                base = 1.2 if not any(groups[j] for j in range(m)) else 1.0
                wgt = base * (0.6 + model.s[f])
            else:
                aff = sum(model.A[f][g] for g in groups[i]) / len(groups[i])
                newload = loads[i] + W[f] + ch * len(groups[i])
                if newload > c_target + 25:
                    wgt = 0.0
                else:
                    wgt = aff * (1.0 + 0.5 * (c_target - newload) / c_target)
            weights.append(max(0.0, wgt))
        tot = sum(weights)
        if tot <= 0:
            i = min(range(m), key=lambda i: loads[i])
        else:
            z = rng.random() * tot
            acc = 0.0
            i = m - 1
            for k in range(m):
                acc += weights[k]
                if z <= acc:
                    i = k
                    break
        groups[i].append(f)
        loads[i] = sum(W[g] for g in groups[i]) + ch * (len(groups[i]) - 1)

    parts = [[] for _ in range(m)]
    for f in sorted(K, key=lambda f: -W[f]):
        remaining = list(jb[f])
        rem_w = W[f]
        for _ in range(4):
            if rem_w <= 0:
                break
            defs = sorted(range(m), key=lambda i: -(c_target - loads[i]))
            i = defs[0]
            deficit = c_target - loads[i] - (ch if (groups[i] or parts[i]) else 0)
            if deficit < 6:
                i = min(range(m), key=lambda i: loads[i])
                deficit = max(6, c_target - loads[i] - ch)
            if rem_w <= deficit:
                sub, sm = remaining, rem_w
            else:
                sub, sm = best_subset(remaining, tax, int(deficit), cap_extra=0)
                if sm <= 0:
                    sub, sm = remaining, rem_w
            parts[i].append((f, list(sub)))
            ssub = set(sub)
            remaining = [x for x in remaining if x not in ssub]
            rem_w -= sm
            loads[i] += sm + ch
        if rem_w > 0 and remaining:
            i = min(range(m), key=lambda i: loads[i])
            parts[i].append((f, remaining))
            loads[i] += rem_w + ch

    st = S(inst)
    bid = 0
    seen = set()
    for i in range(m):
        blocks = [(1, f, jb[f]) for f in groups[i]]
        for f, js in parts[i]:
            first = f not in seen
            seen.add(f)
            blocks.append((0 if first else 2, f, js))
        blocks.sort(key=lambda x: x[0])
        for _, f, js in blocks:
            st.tool[bid] = f
            st.jobs[bid] = list(js)
            st.work[bid] = sum(tax[x] for x in js)
            st.mseq[i].append(bid)
            bid += 1
    for i in range(m):
        if not st.mseq[i]:
            j = max(range(m), key=lambda k: sum(st.work[b] for b in st.mseq[k]) if len(st.mseq[k]) > 1 else -1)
            if len(st.mseq[j]) > 1:
                st.mseq[i].append(st.mseq[j].pop())
    return st


def solve(inst_path, budget, seed=1, tau=1.15, stall=40, verbose=True, ckpt=None, used_before=0.0):
    """Sequential BS-EO+CEM: BS-EO search whose restarts are sampled from the cross-entropy model
    learned from elites.
    """
    inst = load_instance(inst_path)
    rng = random.Random(seed * 7919 + int(used_before * 131))
    t0 = time.perf_counter()
    deadline = t0 + budget
    counter = [0]
    model = Model(inst)
    elites = []
    sigs = set()
    gbest, gbest_mk, restarts = None, INF, 0
    model_restarts = lpt_restarts = 0
    if ckpt and os.path.exists(ckpt):
        with open(ckpt, "rb") as fh:
            d = pickle.load(fh)
        gbest_mk = d["mk"]
        gbest = S(inst)
        gbest.tool, gbest.work, gbest.jobs, gbest.mseq = d["tool"], d["work"], d["jobs"], d["mseq"]
        restarts = d.get("restarts", 0)
        if "model" in d:
            model.A, model.q, model.s = d["model"]

    def log_local_opt(st, mk):
        """Record a local optimum as an elite if it is within RHO of the best and not seen before.
        """
        if mk > gbest_mk * (1 + RHO) and gbest_mk < INF:
            return
        sig = signature(st)
        if sig in sigs:
            return
        sigs.add(sig)
        pairs, splits, solos = extract_stats(st)
        elites.append((mk, sig, pairs, splits, solos))
        elites.sort(key=lambda e: e[0])
        while len(elites) > ELITE_CAP:
            worst = elites.pop()
            sigs.discard(worst[1])

    cur = gbest.clone() if gbest is not None else build(inst, exact_packing(inst, min(1.5, budget * 0.05)))
    mk = cur.eval_mk()
    kicks_no_gain = 0
    while time.perf_counter() < deadline:
        cur, mk = v3.descend(cur, mk, deadline, counter)
        log_local_opt(cur, mk)
        if mk < gbest_mk:
            gbest_mk, gbest = mk, cur.clone()
            kicks_no_gain = 0
            if verbose:
                print(f"    imp {gbest_mk} @{time.perf_counter()-t0:.1f}s ev={counter[0]}", flush=True)
        else:
            kicks_no_gain += 1
        if time.perf_counter() >= deadline:
            break
        if kicks_no_gain >= stall:
            restarts += 1
            model.update(elites)
            if elites and rng.random() < BETA:
                cur = sample_structure(inst, model, rng, max(gbest_mk - 1, 1))
                model_restarts += 1
            else:
                cur = build(inst, randomized_packing(inst, rng, noise=0.25))
                lpt_restarts += 1
            mk = cur.eval_mk()
            kicks_no_gain = 0
        else:
            cur, mk = v3.eo_kick(cur, rng, tau, counter)
    if ckpt and gbest is not None:
        with open(ckpt, "wb") as fh:
            pickle.dump({"mk": gbest_mk, "tool": gbest.tool, "work": gbest.work,
                         "jobs": gbest.jobs, "mseq": gbest.mseq, "restarts": restarts,
                         "model": (model.A, model.q, model.s)}, fh)
    if verbose:
        print(f"  final mk={gbest_mk} evals={counter[0]} t={time.perf_counter()-t0:.1f}s "
              f"restarts={restarts} (model={model_restarts}, lpt={lpt_restarts}) elites={len(elites)}", flush=True)
    return gbest, gbest_mk


if __name__ == "__main__":
    path = sys.argv[1]
    budget = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
    seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
    ckpt = sys.argv[4] if len(sys.argv) > 4 else None
    used = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0
    best, mk = solve(path, budget, seed, stall=18, ckpt=ckpt, used_before=used)
    print("MAKESPAN", mk)
