"""PX-EO, layer 2: set-guided makespan search ('tight') and the hybrid procedure.

The set-guided procedure searches assignments with the relaxed machine cost
P_k(S) + sw_k (|U(S)| - C_k)+, minimizing the penalty sum_k [(c_k - T)+]^2 for a
decreasing integer target T; tool multiplicities give fast relocation and swap
evaluation, and pair_split repartitions two machines by bounded depth-first search.
Candidate assignments are sequenced and evaluated before they replace the feasible
incumbent. decide_mode selects the procedure of an instance from the ratio between
evaluated and relaxed costs of tool-affinity constructions (thresholds
TIGHT_MAX_RATIO and HYBRID_MAX_RATIO).
"""
from __future__ import annotations
import argparse, json, os, random, sys, time
from typing import List, Optional, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_PARENT = os.path.dirname(_HERE)
for _p in (_PARENT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fable_eval import parse, evaluate
from npmx import Kernel
from paths import INST_I as I1, INST_II as I2
import pxeo

TIGHT_MAX_RATIO = 1.05
PAIR_NODES = 4000
PAIR_NODES_DEEP = 150000
STALL_RESTART = 60


def tight_ratio(inst, K: Kernel, seed: int = 7) -> float:
    """Ratio of summed evaluated machine costs to summed relaxed costs over two tool-affinity
    constructions (machines with at least two jobs).
    """
    num = den = 0
    for s_ in (seed, seed + 1):
        E = pxeo.Estado(inst, K, "fmax")
        E = pxeo.construir_afinidade(E, random.Random(s_))
        for k, s in enumerate(E.seqs):
            if len(s) < 2:
                continue
            sq, c = K.local_search(s, k, "fmax")
            U = set().union(*(inst["tools"][j] for j in sq))
            lb = sum(inst["proc"][k][j] for j in sq) + inst["sw"][k] * max(0, len(U) - inst["cap"][k])
            num += c
            den += lb
    return num / den if den else 1.0


class TS:
    """Assignment state with tool multiplicities and relaxed machine costs."""
    __slots__ = ("m", "n", "T", "cap", "sw", "proc", "tl", "elig", "eligset",
                 "cnt", "usz", "P", "asg", "jobs")

    def __init__(self, inst):
        """Prepare the instance data, eligibility and empty machines."""
        self.m, self.n, self.T = inst["m"], inst["j"], inst["t"]
        self.cap, self.sw, self.proc = inst["cap"], inst["sw"], inst["proc"]
        self.tl = [tuple(sorted(r)) for r in inst["tools"]]
        self.elig = [[k for k in range(self.m) if len(inst["tools"][j]) <= self.cap[k]]
                     for j in range(self.n)]
        self.eligset = [set(e) for e in self.elig]
        self.cnt = [[0] * self.T for _ in range(self.m)]
        self.usz = [0] * self.m
        self.P = [0] * self.m
        self.asg = [-1] * self.n
        self.jobs = [[] for _ in range(self.m)]

    def c(self, k: int) -> int:
        """Relaxed cost of machine k: processing plus switch time times (distinct tools - capacity)+.
        """
        e = self.usz[k] - self.cap[k]
        return self.P[k] + self.sw[k] * e if e > 0 else self.P[k]

    def costs(self) -> List[int]:
        """Relaxed costs of all machines."""
        return [self.c(k) for k in range(self.m)]

    def add(self, j: int, k: int):
        """Assign job j to machine k and update the tool counts."""
        cn = self.cnt[k]
        u = 0
        for t in self.tl[j]:
            if cn[t] == 0:
                u += 1
            cn[t] += 1
        self.usz[k] += u
        self.P[k] += self.proc[k][j]
        self.asg[j] = k
        self.jobs[k].append(j)

    def rem(self, j: int) -> int:
        """Remove job j from its machine and return that machine."""
        k = self.asg[j]
        cn = self.cnt[k]
        u = 0
        for t in self.tl[j]:
            cn[t] -= 1
            if cn[t] == 0:
                u += 1
        self.usz[k] -= u
        self.P[k] -= self.proc[k][j]
        self.asg[j] = -1
        self.jobs[k].remove(j)
        return k

    def c_rem(self, j: int, k: int) -> int:
        """Relaxed cost of machine k after removing job j, without changing the state."""
        cn = self.cnt[k]
        u = 0
        for t in self.tl[j]:
            if cn[t] == 1:
                u += 1
        e = self.usz[k] - u - self.cap[k]
        P = self.P[k] - self.proc[k][j]
        return P + self.sw[k] * e if e > 0 else P

    def c_add(self, j: int, k: int) -> int:
        """Relaxed cost of machine k after adding job j, without changing the state."""
        cn = self.cnt[k]
        u = 0
        for t in self.tl[j]:
            if cn[t] == 0:
                u += 1
        e = self.usz[k] + u - self.cap[k]
        P = self.P[k] + self.proc[k][j]
        return P + self.sw[k] * e if e > 0 else P

    def load(self, asg: List[int]):
        """Load a complete assignment."""
        for k in range(self.m):
            self.cnt[k] = [0] * self.T
            self.usz[k] = 0
            self.P[k] = 0
            self.jobs[k] = []
        self.asg = [-1] * self.n
        for j, k in enumerate(asg):
            self.add(j, k)

    def snapshot(self) -> List[int]:
        """Return a copy of the assignment."""
        return list(self.asg)


def build_greedy(st: TS, rng: random.Random, ruido: float = 0.0, key: str = "p") -> None:
    """Greedy construction on relaxed costs, optionally noisy, by processing time or tool count."""
    st.load([st.elig[j][0] for j in range(st.n)])
    for k in range(st.m):
        st.cnt[k] = [0] * st.T
        st.usz[k] = 0
        st.P[k] = 0
        st.jobs[k] = []
    st.asg = [-1] * st.n
    if key == "p":
        order = sorted(range(st.n), key=lambda j: (-max(st.proc[k][j] for k in st.elig[j]), rng.random()))
    elif key == "r":
        order = sorted(range(st.n), key=lambda j: (-len(st.tl[j]), rng.random()))
    else:
        order = sorted(range(st.n), key=lambda j: rng.random())
    for j in order:
        best = None
        for k in st.elig[j]:
            v = st.c_add(j, k) * (1.0 + ruido * rng.random())
            if best is None or v < best[0]:
                best = (v, k)
        st.add(j, best[1])


class _Stop(Exception):
    """Raised to stop pair_split when its node budget is exhausted."""
    pass


def pair_split(st: TS, a: int, b: int, T: int, node_cap: int = PAIR_NODES, cache=None) -> bool:
    """Repartition the jobs of machines a and b so that both relaxed costs are at most T, by
    depth-first search with a node cap.
    """
    J = st.jobs[a] + st.jobs[b]
    n = len(J)
    if n == 0:
        return False
    ckey = None
    if cache is not None:
        ckey = (a, b, T, node_cap, frozenset(J))
        if ckey in cache:
            return False
    Ca, Cb = st.cap[a], st.cap[b]
    swa, swb = st.sw[a], st.sw[b]
    pa, pb = st.proc[a], st.proc[b]
    tl, es = st.tl, st.eligset
    J.sort(key=lambda j: -max(pa[j] if a in es[j] else 0, pb[j] if b in es[j] else 0))
    remmin = [0] * (n + 1)
    fa = [0] * (n + 1)
    fb = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        j = J[i]
        oa, ob = a in es[j], b in es[j]
        if oa and ob:
            mn = min(pa[j], pb[j])
        elif oa:
            mn = pa[j]
        elif ob:
            mn = pb[j]
        else:
            return False
        remmin[i] = remmin[i + 1] + mn
        fa[i] = fa[i + 1] + (pa[j] if (oa and not ob) else 0)
        fb[i] = fb[i + 1] + (pb[j] if (ob and not oa) else 0)
    cna = [0] * st.T
    cnb = [0] * st.T
    choice = [0] * n
    nodes = [0]
    T2 = 2 * T

    def ck(P, u, C, sw):
        """Relaxed machine cost from processing, distinct tools, capacity and switch time."""
        e = u - C
        return P + sw * e if e > 0 else P

    def dfs(i, Pa, ua, Pb, ub):
        """Assign the i-th job to machine a or b, pruning by the target."""
        nodes[0] += 1
        if nodes[0] > node_cap:
            raise _Stop
        ea = ua - Ca
        eb = ub - Cb
        sa = swa * ea if ea > 0 else 0
        sb = swb * eb if eb > 0 else 0
        if Pa + fa[i] + sa > T:
            return False
        if Pb + fb[i] + sb > T:
            return False
        if Pa + Pb + remmin[i] + sa + sb > T2:
            return False
        if i == n:
            return True
        j = J[i]
        opts = []
        if a in es[j]:
            d = 0
            for t in tl[j]:
                if cna[t] == 0:
                    d += 1
            opts.append((ck(Pa + pa[j], ua + d, Ca, swa), 0, d))
        if b in es[j]:
            d = 0
            for t in tl[j]:
                if cnb[t] == 0:
                    d += 1
            opts.append((ck(Pb + pb[j], ub + d, Cb, swb), 1, d))
        opts.sort()
        for _, side, d in opts:
            if side == 0:
                for t in tl[j]:
                    cna[t] += 1
                choice[i] = 0
                if dfs(i + 1, Pa + pa[j], ua + d, Pb, ub):
                    return True
                for t in tl[j]:
                    cna[t] -= 1
            else:
                for t in tl[j]:
                    cnb[t] += 1
                choice[i] = 1
                if dfs(i + 1, Pa, ua, Pb + pb[j], ub + d):
                    return True
                for t in tl[j]:
                    cnb[t] -= 1
        return False

    try:
        ok = dfs(0, 0, 0, 0, 0)
    except _Stop:
        ok = False
    if not ok:
        if cache is not None and len(cache) < 400000:
            cache[ckey] = True
        return False
    for j in J:
        st.rem(j)
    for i, j in enumerate(J):
        st.add(j, a if choice[i] == 0 else b)
    return True


def _phi(cost: List[int], T: int) -> int:
    """Penalty sum of squared excesses of the machine costs over the target T."""
    s = 0
    for c in cost:
        if c > T:
            d = c - T
            s += d * d
    return s


def descend_target(st: TS, T: int, deadline: float, rng: random.Random,
                   use_pair: bool = True, pair_cap: int = PAIR_NODES, cache=None) -> bool:
    """Descend on the penalty by relocations, swaps and pair repartitions until every machine meets T
    or no move improves.
    """
    cost = st.costs()
    ph = _phi(cost, T)
    guard = 0
    while ph > 0:
        guard += 1
        if guard % 8 == 0 and time.time() > deadline:
            return False
        moved = False
        viol = sorted((k for k in range(st.m) if cost[k] > T), key=lambda k: -cost[k])
        for k in viol:
            jobs = sorted(st.jobs[k], key=lambda j: -st.proc[k][j])
            for j in jobs:
                c1 = st.c_rem(j, k)
                for k2 in st.elig[j]:
                    if k2 == k:
                        continue
                    c2 = st.c_add(j, k2)
                    nc = list(cost)
                    nc[k] = c1
                    nc[k2] = c2
                    np_ = _phi(nc, T)
                    if np_ < ph or (np_ == ph and sorted(nc, reverse=True) < sorted(cost, reverse=True)):
                        st.rem(j)
                        st.add(j, k2)
                        cost, ph = nc, np_
                        moved = True
                        break
                if moved:
                    break
            if moved:
                break
        if moved:
            continue
        for k in viol:
            for j in list(st.jobs[k]):
                for k2 in st.elig[j]:
                    if k2 == k:
                        continue
                    for j2 in list(st.jobs[k2]):
                        if k not in st.eligset[j2]:
                            continue
                        st.rem(j)
                        st.rem(j2)
                        c1 = st.c_add(j2, k)
                        c2 = st.c_add(j, k2)
                        st.add(j, k)
                        st.add(j2, k2)
                        nc = list(cost)
                        nc[k] = c1
                        nc[k2] = c2
                        np_ = _phi(nc, T)
                        if np_ < ph or (np_ == ph and sorted(nc, reverse=True) < sorted(cost, reverse=True)):
                            st.rem(j)
                            st.rem(j2)
                            st.add(j2, k)
                            st.add(j, k2)
                            cost, ph = nc, np_
                            moved = True
                            break
                    if moved:
                        break
                if moved:
                    break
            if moved:
                break
        if moved:
            continue
        if use_pair and time.time() < deadline:
            for a in viol:
                partners = sorted((k for k in range(st.m) if k != a), key=lambda k: cost[k])
                for b in partners:
                    if time.time() > deadline:
                        return False
                    if pair_split(st, a, b, T, pair_cap, cache):
                        cost = st.costs()
                        ph = _phi(cost, T)
                        moved = True
                        break
                if moved:
                    break
            if moved:
                continue
        return False
    return True


def perturb(st: TS, T: int, rng: random.Random):
    """Move a random job from a machine above the target to an eligible machine."""
    cost = st.costs()
    viol = [k for k in range(st.m) if cost[k] > T]
    if not viol:
        viol = [max(range(st.m), key=lambda k: cost[k])]
    k = rng.choice(viol)
    if len(st.jobs[k]) < 2:
        return
    q = rng.randint(1, min(4, len(st.jobs[k]) - 1))
    jobs = sorted(st.jobs[k], key=lambda j: -(st.proc[k][j]))
    chosen = []
    for _ in range(q):
        cand = [j for j in jobs if j not in chosen]
        if not cand:
            break
        idx = min(len(cand) - 1, int(len(cand) * (rng.random() ** 1.4)))
        chosen.append(cand[idx])
    for j in chosen:
        st.rem(j)
    for j in chosen:
        opts = sorted(((st.c_add(j, k2), k2) for k2 in st.elig[j]))
        pick = opts[0] if rng.random() < 0.6 else opts[rng.randrange(min(3, len(opts)))]
        st.add(j, pick[1])


class Sequencer:
    """Evaluation of an assignment by sequencing its machines."""
    def __init__(self, inst, K: Kernel, obj: str):
        """Bind the instance, kernel and objective."""
        self.inst, self.K, self.obj = inst, K, obj
        self.base = pxeo.Estado(inst, K, obj)
        self.memo = {}

    def value(self, asg: List[int], exato: bool = False) -> Tuple[int, List[List[int]]]:
        """Sequence every machine of an assignment (optionally exactly) and return the objective and
        sequences.
        """
        m = self.inst["m"]
        parts = [[] for _ in range(m)]
        for j, k in enumerate(asg):
            parts[k].append(j)
        seqs = []
        cost = []
        for k in range(m):
            S = parts[k]
            key = (k, frozenset(S))
            r = self.memo.get(key)
            if r is None:
                if not S:
                    r = (0, [])
                else:
                    s0 = pxeo.seq_afinidade(self.base, k, S)
                    sq, c = self.K.local_search(s0, k, self.obj)
                    if exato and len(S) >= 3:
                        if self.obj == "tft":
                            c2, sq2, _, _ = self.K.tft_exact(S, k, time_limit=0.2, seq0=sq, node_limit=40000)
                        else:
                            _, sq2, _, _ = self.K.ssp_exact(S, k, time_limit=0.2, seq0=sq, node_limit=40000)
                            c2 = self.K.seq_cost(sq2, k, self.obj) if sq2 else c
                        if sq2 and c2 < c:
                            sq, c = sq2, c2
                    r = (c, sq)
                if len(self.memo) < 200000:
                    self.memo[key] = r
            cost.append(r[0])
            seqs.append(list(r[1]))
        val = max(cost) if self.obj == "fmax" else sum(cost)
        return val, seqs


def tight_run(inst, obj: str, seed: int, time_limit: float, shared=None, wid: int = 0, log=None,
              init_asg: Optional[List[int]] = None, K: Optional[Kernel] = None):
    """Set-guided search: decrease T while the penalty reaches zero, sequence candidate assignments and
    keep the best evaluated schedule.
    """
    t0 = time.time()
    deadline = t0 + time_limit
    K = K or Kernel(inst)
    rng = random.Random(seed)
    st = TS(inst)
    sq = Sequencer(inst, K, obj)

    best_asg, best_val = None, None
    starts = [("p", 0.0), ("r", 0.0), ("p", 0.25), ("x", 0.0)]
    if init_asg is not None:
        st.load(init_asg)
        best_val, best_asg = sq.value(st.snapshot())[0], st.snapshot()
        starts = starts[:2]
    for key, ruido in starts:
        build_greedy(st, rng, ruido, key)
        lb = max(st.costs())
        descend_target(st, lb - 1, min(deadline, time.time() + 1.0), rng, use_pair=False)
        v, _ = sq.value(st.snapshot())
        if best_val is None or v < best_val:
            best_val, best_asg = v, st.snapshot()
    st.load(best_asg)
    if log:
        log(f"[t{wid}] sementes -> {best_val}")

    T = max(st.costs()) - 1
    stall = 0
    it = 0
    cache = {}
    while time.time() < deadline:
        it += 1
        deep = (stall > 0 and stall % 25 == 0)
        ok = descend_target(st, T, deadline, rng,
                            pair_cap=PAIR_NODES_DEEP if deep else PAIR_NODES, cache=cache)
        if ok:
            v, _ = sq.value(st.snapshot())
            if v < best_val:
                best_val, best_asg = v, st.snapshot()
                if log:
                    log(f"[t{wid}] {time.time()-t0:6.1f}s it {it} melhor {best_val}")
            T = max(st.costs()) - 1
            stall = 0
        else:
            stall += 1
            if stall >= STALL_RESTART:
                stall = 0
                src = rng.random()
                if shared is not None and src < 0.35 and shared.get("best") is not None \
                        and shared["best"][0] <= best_val:
                    st.load(shared["best"][1])
                elif src < 0.7:
                    build_greedy(st, rng, 0.4, "p" if rng.random() < 0.5 else "r")
                else:
                    st.load(best_asg)
                    for _ in range(6):
                        perturb(st, T, rng)
                T = max(max(st.costs()) - 1, best_val - 1)
            else:
                perturb(st, T, rng)
        if shared is not None and it % 20 == 0:
            cur = shared.get("best")
            if cur is None or best_val < cur[0]:
                shared["best"] = (best_val, list(best_asg))

    v_ex, seqs = sq.value(best_asg, exato=True)
    if v_ex <= best_val:
        best_val = v_ex
    else:
        best_val, seqs = sq.value(best_asg)
    return best_val, seqs


def _polish_true(inst, obj, seed, seqs, val, deadline):
    """Improve a sequenced schedule by the direct sequence search in the remaining time."""
    if time.time() >= deadline:
        return val, seqs
    W = pxeo.Walker(inst, obj, seed)
    E = W.base.copy()
    for k, s in enumerate(seqs):
        E.set_seq(k, s)
    E = W.polish(E, deadline)
    W.intensifica(E, deadline)
    if E.total() < val:
        return E.total(), [list(x) for x in E.seqs]
    return val, seqs


def _tight_worker(args):
    """Process entry point of one set-guided worker."""
    path, obj, seed, time_limit, wid, shared, verbose = args
    inst = parse(path)
    log = (lambda s: print(s, flush=True)) if (wid == 0 and verbose) else None
    t0 = time.time()
    reserva = min(1.5, 0.08 * time_limit)
    val, seqs = tight_run(inst, obj, seed, time_limit - reserva, shared, wid, log)
    val, seqs = _polish_true(inst, obj, seed, seqs, val, t0 + time_limit)
    return val, seqs, 0


class SeededWalker(pxeo.Walker):
    """Direct sequence walker that starts from injected schedules."""
    def __init__(self, inst, obj, seed, K=None, log=None, inject=None):
        """Create the walker with the schedules to inject."""
        super().__init__(inst, obj, seed, K=K, log=log)
        self.inject = inject or []

    def run(self, time_limit=60.0, iters=None, shared=None, wid=0):
        """Run the direct sequence search starting from the injected schedules."""
        t0 = time.time()
        deadline = t0 + time_limit
        seeds = []
        for sq in self.inject:
            E = self.base.copy()
            for k, s in enumerate(sq):
                E.set_seq(k, s)
            seeds.append(E)
        for s in seeds:
            s.memo = self.base.memo
        seeds = [self.polish(s, deadline) for s in seeds]
        if not seeds or time.time() - t0 < 0.35 * time_limit:
            extra = [pxeo.construir_afinidade(self.base, self.rng), pxeo.construir_lpt(self.base, self.rng)]
            if not seeds:
                extra.append(pxeo.construir_concentrada(self.base, self.rng))
            for s in extra:
                s.memo = self.base.memo
                seeds.append(self.polish(s, deadline))
        b = min(seeds, key=lambda s: s.vetor())
        self.best = b.copy()
        if self.log:
            self.log(f"[h{wid}] sementes {[s.total() for s in seeds]} -> {b.total()}")
        h = 0
        it = 0
        last_share = time.time()
        while time.time() < deadline and (iters is None or it < iters):
            it += 1
            s = b.copy()
            if it % 7 == 0:
                self.move_cacho(s)
            else:
                self.kick(s)
            s = self.polish(s, deadline)
            if s.vetor() < b.vetor():
                b = s
                h = 0
                if b.vetor() < self.best.vetor():
                    self.best = b.copy()
                    if self.log:
                        self.log(f"[h{wid}] {time.time()-t0:7.1f}s it {it} melhor {self.best.total()}")
            else:
                h += 1
            if h in (10, 25):
                self.intensifica(b, deadline)
                if b.vetor() < self.best.vetor():
                    self.best = b.copy()
            if h >= pxeo.STALL:
                src = self.rng.random()
                if shared is not None and src < 0.4 and shared.get("best") is not None \
                        and shared["best"][0] <= self.best.total():
                    b = self.from_shared(shared["best"])
                elif src < 0.6:
                    b = self.polish(pxeo.construir_afinidade(self.base, self.rng, ruido=0.5), deadline)
                elif src < 0.8 and self.inject:
                    E = self.base.copy()
                    for k, s2 in enumerate(self.inject[self.rng.randrange(len(self.inject))]):
                        E.set_seq(k, s2)
                    b = self.polish(E, deadline)
                else:
                    b = self.best.copy()
                    for _ in range(4):
                        self.kick(b)
                    b = self.polish(b, deadline)
                h = 0
            if shared is not None and time.time() - last_share > 1.0:
                last_share = time.time()
                cur = shared.get("best")
                if cur is None or self.best.total() < cur[0]:
                    shared["best"] = (self.best.total(), [list(x) for x in self.best.seqs])
                elif cur[0] < b.total() and self.rng.random() < 0.3:
                    b = self.from_shared(cur)
        self.best.check()
        return self.best


def _hybrid_worker(args):
    """Hybrid worker: set-guided search for a fraction of the allowance, then direct sequence search
    from its result.
    """
    path, obj, seed, time_limit, wid, shared, verbose, frac = args
    inst = parse(path)
    t0 = time.time()
    v1, s1 = tight_run(inst, obj, seed, time_limit * frac)
    rest = max(0.5, time_limit - (time.time() - t0))
    log = (lambda s: print(s, flush=True)) if (wid == 0 and verbose) else None
    W = SeededWalker(inst, obj, seed, log=log, inject=[s1])
    b = W.run(rest, None, shared, wid)
    if b.total() <= v1:
        return b.total(), [list(x) for x in b.seqs], W.evals
    return v1, s1, W.evals


HYBRID_MAX_RATIO = 1.40
HYBRID_FRAC = 0.30


def decide_mode(path: str, obj: str) -> str:
    """Return the procedure of an instance and objective: tight, hybrid or classic."""
    if obj != "fmax":
        return "classic"
    inst = parse(path)
    K = Kernel(inst)
    r = tight_ratio(inst, K)
    if r <= TIGHT_MAX_RATIO:
        return "tight"
    if r <= HYBRID_MAX_RATIO:
        return "hybrid"
    return "classic"


def run_parallel(path: str, obj: str, time_limit: float, workers: int, seed: int = 0,
                 iters=None, mode: Optional[str] = None, verbose: bool = True):
    """Run the selected procedure with cooperative workers and return the best result."""
    import multiprocessing as mp
    import npmx
    npmx.build()
    t_det = time.time()
    if mode is None:
        mode = decide_mode(path, obj)
    det = time.time() - t_det
    tl = max(0.5, time_limit - det)
    if mode == "classic":
        return pxeo.run_parallel(path, obj, tl, workers, seed, iters)
    if mode == "tight":
        fn, args = _tight_worker, lambda w, sd, sh: (path, obj, sd, tl, w, sh, verbose)
    else:
        fn, args = _hybrid_worker, lambda w, sd, sh: (path, obj, sd, tl, w, sh, verbose, HYBRID_FRAC)
    if workers <= 1:
        return fn(args(0, seed, None))
    with mp.Manager() as man:
        shared = man.dict()
        with mp.Pool(workers) as pool:
            res = pool.map(fn, [args(w, seed * 10000 + w, shared) for w in range(workers)])
    best = min(res, key=lambda r: r[0])
    return best[0], best[1], sum(r[2] for r in res)


def main(argv=None):
    """Command-line entry point for a single instance."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--set", default="II")
    ap.add_argument("--name", required=True)
    ap.add_argument("--obj", default="fmax")
    ap.add_argument("--time", type=float, default=60.0)
    ap.add_argument("--iters", type=int, default=None)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--force", default=None, choices=["tight", "hybrid", "classic"])
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    path = f"{I1 if a.set == 'I' else I2}/{a.name}"
    t0 = time.time()
    val, seqs, evals = run_parallel(path, a.obj, a.time, a.workers, a.seed, a.iters, mode=a.force)
    inst = parse(path)
    ev = evaluate(inst, seqs)
    assert ev[a.obj] == val, ("re-avaliacao independente divergiu", ev, val)
    secs = round(time.time() - t0, 1)
    print(f"\n== melhor {a.obj} = {val}  (ts,fmax,tft) = {(ev['ts'], ev['fmax'], ev['tft'])} em {secs} s")
    for k, s in enumerate(seqs):
        print(f"   maquina {k} (C={inst['cap'][k]}, sw={inst['sw'][k]}): {s}")
    if a.out:
        rec = dict(instance=a.name, objective=a.obj, value=val, all=ev, sequence=seqs,
                   seconds=secs, workers=a.workers, seed=a.seed, algo="px-eo/2")
        with open(a.out, "a") as fh:
            fh.write(json.dumps(rec) + "\n")


if __name__ == "__main__":
    main()
