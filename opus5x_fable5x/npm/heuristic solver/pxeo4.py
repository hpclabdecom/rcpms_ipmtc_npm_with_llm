"""PX-EO, layer 4: prefix-guided TFT search for sparse instances.

For TFT on instances with n*l >= JT_MIN, the construction's ratio of insertions to
summed union bounds decides between prefix-guided search (ratio at most
SPARSE_MAX_RATIO) and direct sequence search. Prefix-guided search alternates bursts
of perturbed descents on the sum of relaxed prefix costs R_k with sequence
evaluation of selected assignments, memoizing costs and refinement levels by machine
and job set.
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
import pxeo, pxeo3

SPARSE_MAX_RATIO = 1.80
JT_MIN = 6000
THETA0 = 0.70
THETA_LO, THETA_HI = 0.15, 2.50
FRAC_SURR = 0.85


def sparse_ratio_tft(inst, K: Kernel, seed: int = 7) -> float:
    """Ratio of KTNS insertions to summed union bounds of a tool-affinity TFT construction."""
    tot = z = 0
    E = pxeo.construir_afinidade(pxeo.Estado(inst, K, "tft"), random.Random(seed))
    for k, s in enumerate(E.seqs):
        if len(s) < 2:
            continue
        U = set().union(*(inst["tools"][j] for j in s))
        z += max(0, len(U) - inst["cap"][k])
        tot += sum(K.ktns(s, k))
    return tot / z if z else 1.0


class _Fen:
    """Fenwick tree of counts and sums used to update relaxed prefix costs."""
    __slots__ = ("n", "c", "s")

    def __init__(self, n: int):
        """Create an empty tree of size n."""
        self.n = n
        self.c = [0] * (n + 1)
        self.s = [0] * (n + 1)

    def upd(self, i: int, dc: int, ds: int):
        """Add dc to the count and ds to the sum at position i."""
        i += 1
        while i <= self.n:
            self.c[i] += dc
            self.s[i] += ds
            i += i & (-i)

    def pre(self, i: int) -> Tuple[int, int]:
        """Return the count and sum of the first i positions."""
        c = s = 0
        while i > 0:
            c += self.c[i]
            s += self.s[i]
            i -= i & (-i)
        return c, s


class PS:
    """Assignment state with relaxed prefix costs for TFT."""
    __slots__ = ("m", "n", "T", "cap", "sw", "proc", "tl", "elig", "rank", "pr",
                 "cnt", "usz", "nk", "A", "fen", "P", "asg", "jobs", "theta", "half")

    def __init__(self, inst):
        """Prepare the instance data, job ranks and empty machines."""
        self.m, self.n, self.T = inst["m"], inst["j"], inst["t"]
        self.cap, self.sw, self.proc = inst["cap"], inst["sw"], inst["proc"]
        self.tl = [tuple(sorted(r)) for r in inst["tools"]]
        self.elig = [[k for k in range(self.m) if len(inst["tools"][j]) <= self.cap[k]]
                     for j in range(self.n)]
        self.rank = []
        for k in range(self.m):
            o = sorted(range(self.n), key=lambda j: (self.proc[k][j], j))
            r = [0] * self.n
            for pos, j in enumerate(o):
                r[j] = pos
            self.rank.append(r)
        self.cnt = [[0] * self.T for _ in range(self.m)]
        self.usz = [0] * self.m
        self.nk = [0] * self.m
        self.A = [0] * self.m
        self.P = [0] * self.m
        self.fen = [_Fen(self.n) for _ in range(self.m)]
        self.asg = [-1] * self.n
        self.jobs = [set() for _ in range(self.m)]
        self.theta = [THETA0] * self.m

    def chat(self, k: int) -> float:
        """Relaxed TFT cost of machine k."""
        z = self.usz[k] - self.cap[k]
        if z <= 0:
            return float(self.A[k])
        return self.A[k] + self.sw[k] * self.theta[k] * z * (self.nk[k] + 1) * 0.5

    def total_hat(self) -> float:
        """Sum of the relaxed machine costs."""
        return sum(self.chat(k) for k in range(self.m))

    def add(self, j: int, k: int):
        """Assign job j to machine k and update counts and trees."""
        cn = self.cnt[k]
        u = 0
        for t in self.tl[j]:
            if cn[t] == 0:
                u += 1
            cn[t] += 1
        self.usz[k] += u
        p = self.proc[k][j]
        r = self.rank[k][j]
        c, s = self.fen[k].pre(r)
        self.A[k] += p * (self.nk[k] - c + 1) + s
        self.fen[k].upd(r, 1, p)
        self.nk[k] += 1
        self.P[k] += p
        self.asg[j] = k
        self.jobs[k].add(j)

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
        p = self.proc[k][j]
        r = self.rank[k][j]
        self.fen[k].upd(r, -1, -p)
        self.nk[k] -= 1
        c, s = self.fen[k].pre(r)
        self.A[k] -= p * (self.nk[k] - c + 1) + s
        self.P[k] -= p
        self.asg[j] = -1
        self.jobs[k].discard(j)
        return k

    def d_rem(self, j: int, k: int) -> float:
        """Change of the relaxed cost of machine k when job j is removed."""
        cn = self.cnt[k]
        u = 0
        for t in self.tl[j]:
            if cn[t] == 1:
                u += 1
        p = self.proc[k][j]
        r = self.rank[k][j]
        c, s = self.fen[k].pre(r)
        nA = self.A[k] - (p * (self.nk[k] - c) + (s - 0))
        nn = self.nk[k] - 1
        nz = self.usz[k] - u - self.cap[k]
        new = nA + (self.sw[k] * self.theta[k] * nz * (nn + 1) * 0.5 if nz > 0 else 0.0)
        return new - self.chat(k)

    def d_add(self, j: int, k: int) -> float:
        """Change of the relaxed cost of machine k when job j is added."""
        cn = self.cnt[k]
        u = 0
        for t in self.tl[j]:
            if cn[t] == 0:
                u += 1
        p = self.proc[k][j]
        r = self.rank[k][j]
        c, s = self.fen[k].pre(r)
        nA = self.A[k] + p * (self.nk[k] - c + 1) + s
        nn = self.nk[k] + 1
        nz = self.usz[k] + u - self.cap[k]
        new = nA + (self.sw[k] * self.theta[k] * nz * (nn + 1) * 0.5 if nz > 0 else 0.0)
        return new - self.chat(k)

    def load(self, asg: List[int]):
        """Load a complete assignment."""
        for k in range(self.m):
            self.cnt[k] = [0] * self.T
            self.usz[k] = 0
            self.nk[k] = 0
            self.A[k] = 0
            self.P[k] = 0
            self.fen[k] = _Fen(self.n)
            self.jobs[k] = set()
        self.asg = [-1] * self.n
        for j, k in enumerate(asg):
            self.add(j, k)

    def snapshot(self) -> List[int]:
        """Return a copy of the assignment."""
        return list(self.asg)


def build_greedy(st: PS, rng: random.Random, ruido: float = 0.0):
    """Greedy construction on relaxed TFT costs."""
    st.load([st.elig[j][0] for j in range(st.n)])
    for k in range(st.m):
        st.cnt[k] = [0] * st.T
        st.usz[k] = st.nk[k] = st.A[k] = st.P[k] = 0
        st.fen[k] = _Fen(st.n)
        st.jobs[k] = set()
    st.asg = [-1] * st.n
    order = sorted(range(st.n), key=lambda j: (-len(st.tl[j]), rng.random()))
    for j in order:
        best = None
        for k in st.elig[j]:
            v = st.d_add(j, k) * (1.0 + ruido * rng.random())
            if best is None or v < best[0]:
                best = (v, k)
        st.add(j, best[1])


def seq_prefix(inst, k: int, S) -> List[int]:
    """Order a job set greedily so that the cumulative union grows slowly."""
    S = list(S)
    if len(S) < 2:
        return S
    tools, cap, sw, p = inst["tools"], inst["cap"][k], inst["sw"][k], inst["proc"][k]
    U = set()
    out = []
    rem = set(S)
    while rem:
        best = None
        for j in rem:
            nu = len(U | tools[j])
            inc = p[j] + sw * max(0, max(0, nu - cap) - max(0, len(U) - cap))
            if best is None or inc < best[0]:
                best = (inc, j)
        j = best[1]
        out.append(j)
        U |= tools[j]
        rem.discard(j)
    return out


class Seqr:
    """Sequencing of machines with memoized costs and refinement levels."""
    TRI = 30

    def __init__(self, inst, K: Kernel, obj: str = "tft"):
        """Bind the instance, kernel and objective."""
        self.inst, self.K, self.obj = inst, K, obj
        self.memo = {}
        self.hits = self.miss = 0

    def maq(self, k: int, S, nivel: int = 30, seed_seq=None):
        """Sequence one machine: candidate orders, local search to the given level, memoized by job
        set.
        """
        if not S:
            return [], 0
        key = (k, frozenset(S))
        r = self.memo.get(key)
        if r is None:
            self.miss += 1
            inst, K = self.inst, self.K
            cands = [sorted(S, key=lambda j: inst["proc"][k][j]), seq_prefix(inst, k, S)]
            if seed_seq is not None and len(seed_seq) == len(S) and set(seed_seq) == set(S):
                cands.append(list(seed_seq))
            bs, bc = None, None
            for sq in cands:
                c = K.seq_cost(sq, k, self.obj)
                if bc is None or c < bc:
                    bs, bc = sq, int(c)
            r = [list(bs), int(bc), 0, None]
            self.memo[key] = r
        else:
            self.hits += 1
        for alvo in (min(self.TRI, nivel), nivel):
            if alvo > r[2] and len(S) >= 3:
                sq, c = self.K.local_search(r[0], k, self.obj, max_iter=alvo - r[2])
                if int(c) < r[1]:
                    r[0], r[1] = list(sq), int(c)
                r[2] = alvo
            if r[3] is None and r[2] >= min(self.TRI, nivel):
                r[3] = r[1]
        if r[3] is None:
            r[3] = r[1]
        return list(r[0]), r[1]

    def tri(self, asg: List[int]) -> int:
        """Quick evaluation of an assignment used to screen candidates."""
        m = self.inst["m"]
        parts = [[] for _ in range(m)]
        for j, k in enumerate(asg):
            parts[k].append(j)
        t = 0
        for k in range(m):
            if not parts[k]:
                continue
            key = (k, frozenset(parts[k]))
            r = self.memo.get(key)
            if r is None or r[3] is None:
                self.maq(k, parts[k], self.TRI)
                r = self.memo[key]
            t += r[3]
        return t

    def exato(self, k: int, S, tl: float):
        """Exact sequencing of a machine within a time limit, memoized."""
        key = (k, frozenset(S))
        r = self.memo.get(key)
        if r is None or len(S) < 3:
            return None
        ce, sqe, _, _ = self.K.tft_exact(r[0], k, time_limit=tl, seq0=r[0], node_limit=0)
        if sqe is not None and int(ce) < r[1]:
            r[0], r[1] = list(sqe), int(ce)
            r[2] = max(r[2], 10 ** 6)
            return r[1]
        return None

    def dica(self, k: int, S, prev):
        """Initial order for a machine derived from its previous sequence."""
        if prev is None:
            return None
        Ss = set(S)
        base = [j for j in prev if j in Ss]
        novos = [j for j in S if j not in set(prev)]
        if not base and not novos:
            return None
        if len(novos) > 6:
            return None
        for j in novos:
            _, pos = self.K.best_insertion(base, k, self.obj, j)
            base.insert(pos, j)
        return base if len(base) == len(S) else None

    def todas(self, asg: List[int], nivel: int = 30, seed_seqs=None):
        """Sequence every machine of an assignment and return the objective and sequences."""
        m = self.inst["m"]
        parts = [[] for _ in range(m)]
        for j, k in enumerate(asg):
            parts[k].append(j)
        seqs, cost = [], []
        for k in range(m):
            ss = None
            if seed_seqs:
                prev = seed_seqs[k]
                ss = list(prev) if set(prev) == set(parts[k]) else self.dica(k, parts[k], prev)
            sq, c = self.maq(k, parts[k], nivel, ss)
            seqs.append(sq); cost.append(c)
        return seqs, cost


def sequence_all(inst, K: Kernel, asg: List[int], obj: str = "tft",
                 ls_iter: int = 60, seed0=None):
    """Sequence an assignment with a new sequencer."""
    return Seqr(inst, K, obj).todas(asg, ls_iter, seed0)


def recalibra(st: PS, cost: List[int]):
    """Update the per-machine correction of the relaxed costs from evaluated costs."""
    for k in range(st.m):
        z = st.usz[k] - st.cap[k]
        if z <= 0 or st.nk[k] < 2 or st.sw[k] == 0:
            continue
        den = st.sw[k] * z * (st.nk[k] + 1) * 0.5
        if den <= 0:
            continue
        th = (cost[k] - st.A[k]) / den
        th = min(THETA_HI, max(THETA_LO, th))
        st.theta[k] = 0.5 * st.theta[k] + 0.5 * th


def descend_hat(st: PS, rng: random.Random, deadline: float, max_rounds: int = 400) -> int:
    """Descent on the sum of relaxed costs by relocations and swaps."""
    mv = 0
    movel = [j for j in range(st.n) if len(st.elig[j]) > 1]
    for _ in range(max_rounds):
        if time.time() > deadline:
            break
        rng.shuffle(movel)
        improved = False
        for j in movel:
            k1 = st.asg[j]
            dr = st.d_rem(j, k1)
            bk, bd = None, -1e-9
            for k2 in st.elig[j]:
                if k2 == k1:
                    continue
                d = dr + st.d_add(j, k2)
                if d < bd:
                    bd, bk = d, k2
            if bk is not None:
                st.rem(j); st.add(j, bk); mv += 1; improved = True
        for _ in range(min(200, st.n)):
            if not movel:
                break
            j1 = movel[rng.randrange(len(movel))]
            k1 = st.asg[j1]
            cand = [x for x in movel if st.asg[x] != k1 and k1 in st.elig[x] and st.asg[x] in st.elig[j1]]
            if not cand:
                continue
            j2 = cand[rng.randrange(len(cand))]
            k2 = st.asg[j2]
            before = st.chat(k1) + st.chat(k2)
            st.rem(j1); st.rem(j2); st.add(j1, k2); st.add(j2, k1)
            after = st.chat(k1) + st.chat(k2)
            if after < before - 1e-9:
                mv += 1; improved = True
            else:
                st.rem(j1); st.rem(j2); st.add(j1, k1); st.add(j2, k2)
        if not improved:
            break
    return mv


def kick_hat(st: PS, rng: random.Random, q: int):
    """Perturbation: move q jobs from a machine chosen by relaxed-cost rank."""
    ks = sorted(range(st.m), key=lambda k: -st.chat(k))
    k = ks[min(st.m - 1, int(st.m * (rng.random() ** 1.4)))]
    pool = [j for j in st.jobs[k] if len(st.elig[j]) > 1]
    if not pool:
        pool = [j for j in range(st.n) if len(st.elig[j]) > 1]
        if not pool:
            return
    rng.shuffle(pool)
    chosen = pool[:max(1, min(q, len(pool)))]
    for j in chosen:
        st.rem(j)
    for j in chosen:
        opts = sorted(((st.d_add(j, k2), k2) for k2 in st.elig[j]))
        pick = opts[0][1] if rng.random() < 0.6 else opts[rng.randrange(min(3, len(opts)))][1]
        st.add(j, pick)


def move_cacho_tool(st: PS, rng: random.Random) -> bool:
    """Move a group of jobs that share a tool between machines."""
    k1 = rng.randrange(st.m)
    if not st.jobs[k1]:
        return False
    j0 = rng.choice(list(st.jobs[k1]))
    if not st.tl[j0]:
        return False
    t = st.tl[j0][rng.randrange(len(st.tl[j0]))]
    grupo = [j for j in st.jobs[k1] if t in st.tl[j]]
    if not grupo or len(grupo) > max(4, st.n // 6):
        return False
    alvos = [k2 for k2 in range(st.m) if k2 != k1 and all(k2 in st.elig[j] for j in grupo)]
    if not alvos:
        return False
    k2 = alvos[rng.randrange(len(alvos))]
    before = st.chat(k1) + st.chat(k2)
    for j in grupo:
        st.rem(j)
    for j in grupo:
        st.add(j, k2)
    if st.chat(k1) + st.chat(k2) < before - 1e-9:
        return True
    for j in grupo:
        st.rem(j)
    for j in grupo:
        st.add(j, k1)
    return False


def descend_true(inst, K: Kernel, SQ, st: PS, seqs, cost, rng: random.Random, deadline: float,
                 topk: int = 4, nivel: int = 300):
    """Descent on evaluated TFT by relocations of jobs with more than one eligible machine."""
    cur = sum(cost)
    movel = [j for j in range(inst["j"]) if len(st.elig[j]) > 1]
    while time.time() < deadline:
        rng.shuffle(movel)
        improved = False
        for j in movel:
            if time.time() > deadline:
                break
            k1 = st.asg[j]
            dr = st.d_rem(j, k1)
            opts = sorted(((dr + st.d_add(j, k2), k2) for k2 in st.elig[j] if k2 != k1))
            for dh, k2 in opts[:topk]:
                if dh > 0:
                    break
                S1 = [x for x in seqs[k1] if x != j]
                s1, c1 = SQ.maq(k1, S1, nivel, S1)
                S2 = list(seqs[k2]) + [j]
                _, pos = K.best_insertion(seqs[k2], k2, "tft", j)
                hint = list(seqs[k2]); hint.insert(pos, j)
                s2, c2 = SQ.maq(k2, S2, nivel, hint)
                if c1 + c2 < cost[k1] + cost[k2]:
                    cur += (c1 + c2) - (cost[k1] + cost[k2])
                    seqs[k1], cost[k1] = s1, c1
                    seqs[k2], cost[k2] = s2, c2
                    st.rem(j); st.add(j, k2)
                    improved = True
                    break
        if not improved:
            break
    return seqs, cost, cur


N_TRIAGEM = Seqr.TRI
N_REFINO = 300
RAJADA = 6
TOL = 1.010


PERFIS = {
    "a": dict(rajada=RAJADA, top_burst=1, restart=0),
    "b": dict(rajada=RAJADA, top_burst=2, restart=8),
}


def sparse_tft_run(inst, seed: int, time_limit: float, K: Optional[Kernel] = None,
                   shared=None, wid: int = 0, log=None, frac_surr: float = FRAC_SURR,
                   perfil: str = "b"):
    """Prefix-guided search: bursts of relaxed descents, sequence evaluation of selected assignments,
    returns to the best and noisy restarts.
    """
    t0 = time.time(); dl = t0 + time_limit
    K = K or Kernel(inst)
    rng = random.Random(seed)
    st = PS(inst)
    SQ = Seqr(inst, K, "tft")
    PF = PERFIS.get(perfil, PERFIS["a"])

    def avalia(asg, nivel, seed_seqs=None):
        """Sequence an assignment at a refinement level."""
        return SQ.todas(asg, nivel, seed_seqs)

    best_val, best_seqs, best_asg = None, None, None
    for r in (0.0, 0.25):
        build_greedy(st, rng, ruido=r)
        seqs, cost = avalia(st.snapshot(), N_REFINO)
        recalibra(st, cost)
        if best_val is None or sum(cost) < best_val:
            best_val, best_seqs, best_asg = sum(cost), [list(x) for x in seqs], st.snapshot()
    E = pxeo.construir_afinidade(pxeo.Estado(inst, K, "tft"), rng)
    asg = [0] * inst["j"]
    for k, sq in enumerate(E.seqs):
        for j in sq:
            asg[j] = k
    st.load(asg)
    seqs, cost = avalia(asg, N_REFINO, E.seqs)
    recalibra(st, cost)
    if sum(cost) < best_val:
        best_val, best_seqs, best_asg = sum(cost), [list(x) for x in seqs], list(asg)
    if log:
        log(f"[w{wid}] sementes -> {best_val}")

    best_tri = SQ.tri(best_asg)
    st.load(best_asg)
    dl_surr = t0 + frac_surr * time_limit
    it = 0; fail = 0
    while time.time() < dl_surr:
        it += 1
        pool = []
        for b in range(PF["rajada"]):
            if b:
                if rng.random() < 0.25:
                    move_cacho_tool(st, rng)
                kick_hat(st, rng, rng.randint(1, max(2, inst["j"] // 15)))
            descend_hat(st, rng, dl_surr)
            pool.append((st.total_hat(), st.snapshot()))
        pool.sort(key=lambda x: x[0])
        cands = [pool[0][1]]
        for _, a2 in pool[1:]:
            if len(cands) >= PF["top_burst"]:
                break
            if a2 != cands[-1]:
                cands.append(a2)
        melhor_asg = cands[0]
        st.load(melhor_asg)
        achou = False
        for a2 in cands:
            seqs, cost = avalia(a2, N_TRIAGEM, best_seqs)
            v_tri = SQ.tri(a2)
            v = sum(cost)
            if v_tri <= best_tri * TOL:
                seqs, cost = avalia(a2, N_REFINO, best_seqs)
                v = sum(cost)
            if a2 is cands[0]:
                st.load(a2); recalibra(st, cost)
            if v_tri < best_tri:
                best_tri = v_tri
            if v < best_val:
                best_val, best_seqs, best_asg = v, [list(x) for x in seqs], list(a2)
                achou = True
        st.load(melhor_asg)
        if achou:
            fail = 0
            if log:
                log(f"[w{wid}] {time.time()-t0:6.1f}s it{it} surrogate -> {best_val}")
        else:
            fail += 1
        if fail >= 4:
            st.load(best_asg); fail = 0
        if PF["restart"] and fail == 0 and it % PF["restart"] == 0 and not achou:
            build_greedy(st, rng, ruido=0.4)
            descend_hat(st, rng, dl_surr)
        if shared is not None:
            cur = shared.get("best")
            if cur is None or best_val < cur[0]:
                shared["best"] = (best_val, [list(x) for x in best_seqs])
            elif cur[0] < best_val:
                best_val = cur[0]; best_seqs = [list(x) for x in cur[1]]
                best_asg = [0] * inst["j"]
                for k, sq in enumerate(best_seqs):
                    for j in sq:
                        best_asg[j] = k
                st.load(best_asg)

    st.load(best_asg)
    seqs, cost = avalia(best_asg, N_REFINO, best_seqs)
    if sum(cost) < best_val:
        best_val, best_seqs = sum(cost), [list(x) for x in seqs]
    seqs, cost, v = descend_true(inst, K, SQ, st, [list(x) for x in seqs], list(cost), rng, dl)
    if v < best_val:
        best_val, best_seqs, best_asg = v, [list(x) for x in seqs], st.snapshot()
        if log:
            log(f"[w{wid}] {time.time()-t0:6.1f}s verdadeiro -> {best_val}")

    if time.time() < dl:
        parts = [[] for _ in range(inst["m"])]
        for j, k in enumerate(best_asg):
            parts[k].append(j)
        ordem = sorted(range(inst["m"]), key=lambda k: -len(parts[k]))
        for k in ordem:
            rest = dl - time.time()
            if rest <= 0.05:
                break
            r = SQ.exato(k, parts[k], min(rest, max(0.1, rest / 2)))
            if r is not None:
                best_seqs[k] = SQ.memo[(k, frozenset(parts[k]))][0]
        best_val = sum(K.seq_cost(sq, k, "tft") if sq else 0 for k, sq in enumerate(best_seqs))
    if log:
        log(f"[w{wid}] memo hits={SQ.hits} miss={SQ.miss}")
    return int(best_val), [list(x) for x in best_seqs], it


def _sparse_worker(args):
    """Process entry point of one prefix-guided worker."""
    path, seed, tl, wid, shared, verbose, perfil = args
    inst = parse(path)
    log = (lambda s: print(s, flush=True)) if (verbose and wid == 0) else None
    v, seqs, it = sparse_tft_run(inst, seed, tl, shared=shared, wid=wid, log=log, perfil=perfil)
    return v, seqs, it


def decide_mode(path: str, obj: str) -> str:
    """Procedure selection: prefix-guided TFT search for sparse instances, pxeo3 rules otherwise."""
    if obj != "tft":
        return pxeo3.decide_mode(path, obj)
    inst = parse(path)
    if inst["j"] * inst["t"] < JT_MIN:
        return "classic"
    K = Kernel(inst)
    r = sparse_ratio_tft(inst, K)
    return "tftsparse" if r <= SPARSE_MAX_RATIO else "classic"


def run_parallel(path: str, obj: str, time_limit: float, workers: int, seed: int = 0,
                 iters=None, mode: Optional[str] = None, verbose: bool = True, perfil: str = "b"):
    """Run the selected procedure with cooperative workers and return the best result."""
    import multiprocessing as mp
    import npmx
    npmx.build()
    t_det = time.time()
    if mode is None:
        mode = decide_mode(path, obj)
    tl = max(0.5, time_limit - (time.time() - t_det))
    if mode != "tftsparse":
        return pxeo3.run_parallel(path, obj, tl, workers, seed, iters, mode=mode, verbose=verbose)
    if workers <= 1:
        return _sparse_worker((path, seed, tl, 0, None, verbose, perfil))
    with mp.Manager() as man:
        shared = man.dict()
        with mp.Pool(workers) as pool:
            res = pool.map(_sparse_worker, [(path, seed * 10000 + w, tl, w, shared, verbose, perfil)
                                            for w in range(workers)])
    best = min(res, key=lambda r: r[0])
    return best[0], best[1], sum(r[2] for r in res)


def main(argv=None):
    """Command-line entry point for a single instance."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--set", default="II")
    ap.add_argument("--name", required=True)
    ap.add_argument("--obj", default="tft")
    ap.add_argument("--time", type=float, default=30.0)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--force", default=None)
    a = ap.parse_args(argv)
    path = f"{I1 if a.set == 'I' else I2}/{a.name}"
    t0 = time.time()
    val, seqs, it = run_parallel(path, a.obj, a.time, a.workers, a.seed, mode=a.force)
    inst = parse(path)
    ev = evaluate(inst, seqs)
    assert ev[a.obj] == val, ("re-avaliacao divergiu", ev, val)
    print(f"== {a.obj} = {val}  (ts,fmax,tft)={(ev['ts'],ev['fmax'],ev['tft'])}  "
          f"{time.time()-t0:.1f}s  modo={a.force or decide_mode(path,a.obj)}")


if __name__ == "__main__":
    main()
