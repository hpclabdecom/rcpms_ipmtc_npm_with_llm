"""PX-EO/6: the SSP-NPM-II campaign engine (the method called PX-EO in the paper).

Re-implements the relaxed state of the prefix-guided TFT search with explicit
machine orders (class PR), so that relaxed costs follow the sequence actually
evaluated, and dispatches every instance to the procedure chosen by the detector of
the earlier layers: set-guided, hybrid or direct sequence search for makespan, and
prefix-guided or direct sequence search for TFT.
"""
from __future__ import annotations
import os, random, sys, time
from typing import List, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_PARENT = os.path.dirname(_HERE)
for _p in (_PARENT, _HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from fable_eval import parse, evaluate
from npmx import Kernel
from paths import INST_I as I1, INST_II as I2
import pxeo, pxeo3, pxeo4
from pxeo4 import (Seqr, seq_prefix, descend_hat, kick_hat, move_cacho_tool, descend_true,
                   N_TRIAGEM, N_REFINO, RAJADA, TOL, PERFIS, FRAC_SURR)


def _pc(x: int) -> int:
    """Number of set bits of an integer."""
    return bin(x).count("1")


class PR:
    """Assignment state with explicit machine orders and relaxed prefix costs."""
    __slots__ = ("m", "n", "T", "cap", "sw", "proc", "tl", "R", "elig", "seq", "pos",
                 "asg", "jobs", "cost", "nk", "theta", "Uc", "Pc", "Hc")

    def __init__(self, inst):
        """Prepare the instance data, tool bit masks and empty machines."""
        self.m, self.n, self.T = inst["m"], inst["j"], inst["t"]
        self.cap, self.sw, self.proc = inst["cap"], inst["sw"], inst["proc"]
        self.tl = [tuple(sorted(r)) for r in inst["tools"]]
        self.R = [sum(1 << t for t in r) for r in inst["tools"]]
        self.elig = [[k for k in range(self.m) if len(inst["tools"][j]) <= self.cap[k]]
                     for j in range(self.n)]
        self.seq = [[] for _ in range(self.m)]
        self.pos = [-1] * self.n
        self.asg = [-1] * self.n
        self.jobs = [set() for _ in range(self.m)]
        self.cost = [0] * self.m
        self.nk = [0] * self.m
        self.theta = [1.0] * self.m
        self.Uc = [[0] for _ in range(self.m)]
        self.Pc = [[0] for _ in range(self.m)]
        self.Hc = [[0] for _ in range(self.m)]

    def _rcost(self, k: int, seq) -> int:
        """Relaxed TFT cost of a machine order from cumulative unions and processing times."""
        cap, sw, p, R = self.cap[k], self.sw[k], self.proc[k], self.R
        U = 0; P = 0; tot = 0
        for j in seq:
            U |= R[j]; P += p[j]
            e = _pc(U) - cap
            tot += P + (sw * e if e > 0 else 0)
        return tot

    def _refresh(self, k: int):
        """Recompute the cumulative union, processing and cost arrays of machine k."""
        cap, sw, p, R = self.cap[k], self.sw[k], self.proc[k], self.R
        Uc = [0]; Pc = [0]; Hc = [0]
        U = 0; P = 0; tot = 0
        for j in self.seq[k]:
            U |= R[j]; P += p[j]
            e = _pc(U) - cap
            tot += P + (sw * e if e > 0 else 0)
            Uc.append(U); Pc.append(P); Hc.append(tot)
        self.Uc[k], self.Pc[k], self.Hc[k] = Uc, Pc, Hc
        self.cost[k] = tot

    def chat(self, k: int) -> float:
        """Relaxed cost of machine k."""
        return float(self.cost[k])

    def total_hat(self) -> float:
        """Sum of the relaxed machine costs."""
        return float(sum(self.cost))

    def _cands(self, j: int, k: int):
        """Candidate insertion positions of job j in machine k."""
        s = self.seq[k]; n = len(s)
        c = {n}
        p = self.proc[k]; pj = p[j]
        q = 0
        while q < n and p[s[q]] <= pj:
            q += 1
        c.add(q)
        Rj = self.R[j]; best = -1; bq = -1
        for i, x in enumerate(s):
            o = _pc(self.R[x] & Rj)
            if o > best:
                best, bq = o, i + 1
        if bq >= 0:
            c.add(bq)
        return c

    def _cost_with(self, k: int, j: int, q: int) -> int:
        """Relaxed cost of machine k with job j inserted at position q."""
        s = self.seq[k]
        cap, sw, p, R = self.cap[k], self.sw[k], self.proc[k], self.R
        U = self.Uc[k][q]; P = self.Pc[k][q]; tot = self.Hc[k][q]; i = q; n = len(s)
        U |= R[j]; P += p[j]; e = _pc(U) - cap; tot += P + (sw * e if e > 0 else 0)
        while i < n:
            x = s[i]; U |= R[x]; P += p[x]; e = _pc(U) - cap; tot += P + (sw * e if e > 0 else 0); i += 1
        return tot

    def _best_insert(self, j: int, k: int):
        """Best insertion position of job j in machine k and its relaxed cost."""
        bc, bq = None, None
        for q in self._cands(j, k):
            c = self._cost_with(k, j, q)
            if bc is None or c < bc:
                bc, bq = c, q
        return bc, bq

    def d_add(self, j: int, k: int) -> float:
        """Change of the relaxed cost of machine k when job j is inserted at its best position."""
        bc, _ = self._best_insert(j, k)
        return float(bc - self.cost[k])

    def d_rem(self, j: int, k: int) -> float:
        """Change of the relaxed cost of machine k when job j is removed."""
        s = self.seq[k]; q = s.index(j)
        cap, sw, p, R = self.cap[k], self.sw[k], self.proc[k], self.R
        U = self.Uc[k][q]; P = self.Pc[k][q]; tot = self.Hc[k][q]
        for i in range(q + 1, len(s)):
            x = s[i]; U |= R[x]; P += p[x]; e = _pc(U) - cap; tot += P + (sw * e if e > 0 else 0)
        return float(tot - self.cost[k])

    def add(self, j: int, k: int):
        """Insert job j at its best position in machine k."""
        bc, bq = self._best_insert(j, k)
        self.seq[k].insert(bq, j)
        self._refresh(k)
        assert self.cost[k] == bc
        self.asg[j] = k; self.jobs[k].add(j); self.nk[k] += 1

    def rem(self, j: int) -> int:
        """Remove job j from its machine and return that machine."""
        k = self.asg[j]
        self.seq[k].remove(j)
        self._refresh(k)
        self.asg[j] = -1; self.jobs[k].discard(j); self.nk[k] -= 1
        return k

    def load(self, asg: List[int], seqs=None):
        """Load an assignment and, optionally, machine orders."""
        self.seq = [[] for _ in range(self.m)]
        self.asg = list(asg)
        self.jobs = [set() for _ in range(self.m)]
        for j, k in enumerate(asg):
            self.jobs[k].add(j)
        for k in range(self.m):
            S = sorted(self.jobs[k])
            if seqs is not None and set(seqs[k]) == set(S):
                self.seq[k] = list(seqs[k])
            else:
                self.seq[k] = _greedy_prefix(self, k, S)
            self._refresh(k)
            self.nk[k] = len(S)

    def snapshot(self) -> List[int]:
        """Return a copy of the assignment."""
        return list(self.asg)

    def orders(self) -> List[List[int]]:
        """Return the machine orders."""
        return [list(s) for s in self.seq]


def _greedy_prefix(st: PR, k: int, S) -> List[int]:
    """Order a job set greedily so that the cumulative union grows slowly."""
    S = list(S)
    if len(S) < 2:
        return S
    cap, sw, p, R = st.cap[k], st.sw[k], st.proc[k], st.R
    U = 0; out = []; rem = set(S)
    while rem:
        base = _pc(U) - cap
        base = base if base > 0 else 0
        best = None
        for j in rem:
            e = _pc(U | R[j]) - cap
            inc = p[j] + sw * ((e if e > 0 else 0) - base)
            if best is None or inc < best[0] or (inc == best[0] and j < best[1]):
                best = (inc, j)
        j = best[1]; out.append(j); U |= R[j]; rem.discard(j)
    return out


def build_greedy(st: PR, rng: random.Random, ruido: float = 0.0):
    """Greedy construction with best insertion on relaxed costs."""
    st.load([st.elig[j][0] for j in range(st.n)])
    st.seq = [[] for _ in range(st.m)]; st.nk = [0] * st.m
    st.asg = [-1] * st.n; st.jobs = [set() for _ in range(st.m)]
    for k in range(st.m):
        st._refresh(k)
    order = sorted(range(st.n), key=lambda j: (-len(st.tl[j]), rng.random()))
    for j in order:
        best = None
        for k in st.elig[j]:
            v = st.d_add(j, k) * (1.0 + ruido * rng.random())
            if best is None or v < best[0]:
                best = (v, k)
        st.add(j, best[1])


def sparse_tft_run(inst, seed: int, time_limit: float, K: Optional[Kernel] = None,
                   shared=None, wid: int = 0, log=None, frac_surr: float = FRAC_SURR,
                   perfil: str = "b"):
    """Prefix-guided TFT search on the explicit-order state."""
    t0 = time.time(); dl = t0 + time_limit
    K = K or Kernel(inst)
    rng = random.Random(seed)
    st = PR(inst)
    SQ = Seqr(inst, K, "tft")
    PF = PERFIS.get(perfil, PERFIS["a"])

    def avalia(asg, nivel, seed_seqs=None):
        """Sequence an assignment at a refinement level."""
        return SQ.todas(asg, nivel, seed_seqs)

    best_val, best_seqs, best_asg = None, None, None
    for r in (0.0, 0.25):
        build_greedy(st, rng, ruido=r)
        seqs, cost = avalia(st.snapshot(), N_REFINO, st.orders())
        if best_val is None or sum(cost) < best_val:
            best_val, best_seqs, best_asg = sum(cost), [list(x) for x in seqs], st.snapshot()
    E = pxeo.construir_afinidade(pxeo.Estado(inst, K, "tft"), rng)
    asg = [0] * inst["j"]
    for k, sq in enumerate(E.seqs):
        for j in sq:
            asg[j] = k
    st.load(asg, E.seqs)
    seqs, cost = avalia(asg, N_REFINO, E.seqs)
    if sum(cost) < best_val:
        best_val, best_seqs, best_asg = sum(cost), [list(x) for x in seqs], list(asg)
    if log:
        log(f"[w{wid}] sementes -> {best_val}")

    best_tri = SQ.tri(best_asg)
    st.load(best_asg, best_seqs)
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
            pool.append((st.total_hat(), st.snapshot(), st.orders()))
        pool.sort(key=lambda x: x[0])
        cands = [pool[0]]
        for c in pool[1:]:
            if len(cands) >= PF["top_burst"]:
                break
            if c[1] != cands[-1][1]:
                cands.append(c)
        achou = False
        for _, a2, ord2 in cands:
            seqs, cost = avalia(a2, N_TRIAGEM, ord2)
            v_tri = SQ.tri(a2)
            v = sum(cost)
            if v_tri <= best_tri * TOL:
                seqs, cost = avalia(a2, N_REFINO, seqs)
                v = sum(cost)
            if v_tri < best_tri:
                best_tri = v_tri
            if v < best_val:
                best_val, best_seqs, best_asg = v, [list(x) for x in seqs], list(a2)
                achou = True
        st.load(cands[0][1], cands[0][2])
        if achou:
            fail = 0
            if log:
                log(f"[w{wid}] {time.time()-t0:6.1f}s it{it} relaxacao -> {best_val}")
        else:
            fail += 1
        if fail >= 4:
            st.load(best_asg, best_seqs); fail = 0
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
                st.load(best_asg, best_seqs)

    st.load(best_asg, best_seqs)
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
        log(f"[w{wid}] memo hits={SQ.hits} miss={SQ.miss} it={it}")
    return int(best_val), [list(x) for x in best_seqs], it


def _sparse_worker(args):
    """Process entry point of one prefix-guided worker."""
    path, seed, tl, wid, shared, verbose, perfil = args
    inst = parse(path)
    log = (lambda s: print(s, flush=True)) if (verbose and wid == 0) else None
    v, seqs, it = sparse_tft_run(inst, seed, tl, shared=shared, wid=wid, log=log, perfil=perfil)
    return v, seqs, it


decide_mode = pxeo4.decide_mode


def run_parallel(path: str, obj: str, time_limit: float, workers: int, seed: int = 0,
                 iters=None, mode: Optional[str] = None, verbose: bool = True, perfil: str = "b"):
    """Run the procedure selected for the instance with cooperative workers and return the best result.
    """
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
    import argparse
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
