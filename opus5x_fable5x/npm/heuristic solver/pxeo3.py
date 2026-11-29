"""PX-EO, layer 3: corrected relaxed model of the hybrid procedure.

The hybrid procedure ranks candidate moves with
c_k = P_k(S_k) + sw_k [ |U(S_k)| - C_k + kappa_k + alpha |S_k| ]+,
where kappa_k is reset after an accepted move so that the model agrees with the
evaluated cost of the current assignment and alpha starts at ALPHA0. The corrected
model ranks candidates only; it is neither a bound nor a reported objective.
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
import pxeo2
from pxeo2 import TS, build_greedy, _phi, perturb, SeededWalker, _Stop

PAIR_NODES = pxeo2.PAIR_NODES
PAIR_NODES_DEEP = pxeo2.PAIR_NODES_DEEP
STALL_RESTART = pxeo2.STALL_RESTART

ALPHA0 = 0.45
ALPHA_MIN, ALPHA_MAX = 0.0, 1.5
ALPHA_MIN_OBS = 12
NOIMP_PERTURB = 25


class TSC(TS):
    """Assignment state with the corrected relaxed machine cost."""
    __slots__ = ("alpha", "kk", "last", "obs", "nobs", "fixed_alpha")

    def __init__(self, inst, alpha: float = ALPHA0, fixed_alpha: bool = False):
        """Prepare the state with coefficient alpha and zero corrections."""
        super().__init__(inst)
        self.alpha = alpha
        self.fixed_alpha = fixed_alpha
        self.kk = [0.0] * self.m
        self.last = [None] * self.m
        self.obs = [[] for _ in range(self.m)]
        self.nobs = 0

    def est(self, k: int, u: int, n: int) -> float:
        """Estimated insertions of machine k with u distinct tools and n jobs."""
        e = (u - self.cap[k]) + self.kk[k] + self.alpha * n
        return e if e > 0.0 else 0.0

    def c(self, k: int) -> float:
        """Corrected relaxed cost of machine k."""
        return self.P[k] + self.sw[k] * self.est(k, self.usz[k], len(self.jobs[k]))

    def costs(self) -> List[float]:
        """Corrected relaxed costs of all machines."""
        return [self.c(k) for k in range(self.m)]

    def c_rem(self, j: int, k: int) -> float:
        """Corrected cost of machine k after removing job j, without changing the state."""
        cn = self.cnt[k]
        u = 0
        for t in self.tl[j]:
            if cn[t] == 1:
                u += 1
        return self.P[k] - self.proc[k][j] + \
            self.sw[k] * self.est(k, self.usz[k] - u, len(self.jobs[k]) - 1)

    def c_add(self, j: int, k: int) -> float:
        """Corrected cost of machine k after adding job j, without changing the state."""
        cn = self.cnt[k]
        u = 0
        for t in self.tl[j]:
            if cn[t] == 0:
                u += 1
        return self.P[k] + self.proc[k][j] + \
            self.sw[k] * self.est(k, self.usz[k] + u, len(self.jobs[k]) + 1)

    def cota(self, k: int) -> int:
        """Uncorrected union bound of machine k."""
        e = self.usz[k] - self.cap[k]
        return self.P[k] + self.sw[k] * e if e > 0 else self.P[k]

    def observe(self, k: int, n: int, extra: float):
        """Record the evaluated extra insertions of machine k and reset its correction kappa_k."""
        self.last[k] = (n, extra)
        self.obs[k].append((n, extra))
        if len(self.obs[k]) > 400:
            del self.obs[k][:200]
        self.nobs += 1
        if not self.fixed_alpha and self.nobs >= ALPHA_MIN_OBS and self.nobs % 8 == 0:
            self._fit_alpha()
        self.kk[k] = extra - self.alpha * n

    def _fit_alpha(self):
        """Fit alpha by least squares to the recorded observations unless it is fixed."""
        num = den = 0.0
        for L in self.obs:
            if len(L) < 3:
                continue
            mn = sum(x[0] for x in L) / len(L)
            me = sum(x[1] for x in L) / len(L)
            for n, e in L:
                dn = n - mn
                num += dn * (e - me)
                den += dn * dn
        if den <= 1e-9:
            return
        a = num / den
        a = ALPHA_MIN if a < ALPHA_MIN else (ALPHA_MAX if a > ALPHA_MAX else a)
        self.alpha = a
        for k in range(self.m):
            if self.last[k] is not None:
                self.kk[k] = self.last[k][1] - a * self.last[k][0]


def pair_split(st: TSC, a: int, b: int, T: float, node_cap: int = PAIR_NODES, cache=None) -> bool:
    """Repartition two machines under the corrected cost with a node cap."""
    J = st.jobs[a] + st.jobs[b]
    n = len(J)
    if n == 0:
        return False
    ckey = None
    if cache is not None:
        ckey = (a, b, round(T, 3), node_cap, frozenset(J))
        if ckey in cache:
            return False
    Ca, Cb = st.cap[a], st.cap[b]
    swa, swb = st.sw[a], st.sw[b]
    pa, pb = st.proc[a], st.proc[b]
    tl, es = st.tl, st.eligset
    al = st.alpha
    ka, kb = st.kk[a], st.kk[b]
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

    def dfs(i, Pa, ua, Pb, ub, na, nb):
        """Assign the i-th job to one of the two machines, pruning by the target."""
        nodes[0] += 1
        if nodes[0] > node_cap:
            raise _Stop
        ea = (ua - Ca) + ka + al * na
        eb = (ub - Cb) + kb + al * nb
        sa = swa * ea if ea > 0.0 else 0.0
        sb = swb * eb if eb > 0.0 else 0.0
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
            e = (ua + d - Ca) + ka + al * (na + 1)
            opts.append((Pa + pa[j] + (swa * e if e > 0.0 else 0.0), 0, d))
        if b in es[j]:
            d = 0
            for t in tl[j]:
                if cnb[t] == 0:
                    d += 1
            e = (ub + d - Cb) + kb + al * (nb + 1)
            opts.append((Pb + pb[j] + (swb * e if e > 0.0 else 0.0), 1, d))
        opts.sort()
        for _, side, d in opts:
            if side == 0:
                for t in tl[j]:
                    cna[t] += 1
                choice[i] = 0
                if dfs(i + 1, Pa + pa[j], ua + d, Pb, ub, na + 1, nb):
                    return True
                for t in tl[j]:
                    cna[t] -= 1
            else:
                for t in tl[j]:
                    cnb[t] += 1
                choice[i] = 1
                if dfs(i + 1, Pa, ua, Pb + pb[j], ub + d, na, nb + 1):
                    return True
                for t in tl[j]:
                    cnb[t] -= 1
        return False

    try:
        ok = dfs(0, 0, 0, 0, 0, 0, 0)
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


def descend_target(st: TSC, T: float, deadline: float, rng: random.Random,
                   use_pair: bool = True, pair_cap: int = PAIR_NODES, cache=None) -> bool:
    """Descend on the penalty of the corrected costs by relocations, swaps and pair repartitions."""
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


class Eval:
    """Evaluation of assignments by sequencing with the kernel."""
    def __init__(self, inst, K: Kernel, obj: str):
        """Bind the instance, kernel and objective."""
        self.inst, self.K, self.obj = inst, K, obj
        self.base = pxeo.Estado(inst, K, obj)
        self.memo = {}
        self.calls = 0
        self.aborts = 0

    def machine(self, k: int, S) -> Tuple[int, List[int]]:
        """Sequence one machine and return its evaluated cost and sequence."""
        if not S:
            return 0, []
        key = (k, frozenset(S))
        r = self.memo.get(key)
        if r is None:
            s0 = pxeo.seq_afinidade(self.base, k, list(S))
            sq, c = self.K.local_search(s0, k, self.obj)
            r = (c, sq)
            self.calls += 1
            if len(self.memo) < 200000:
                self.memo[key] = r
        return r

    def value(self, st: TSC, limit: Optional[float] = None):
        """Sequence the machines of an assignment, most loaded first, and return the objective and
        sequences.
        """
        m = st.m
        order = sorted(range(m), key=lambda k: -st.c(k))
        seqs = [None] * m
        mx = 0
        for k in order:
            S = list(st.jobs[k])
            c, sq = self.machine(k, S)
            seqs[k] = list(sq)
            if S and st.sw[k]:
                z = st.usz[k] - st.cap[k]
                if z < 0:
                    z = 0
                extra = (c - st.P[k]) / st.sw[k] - z
                st.observe(k, len(S), extra)
            if c > mx:
                mx = c
            if limit is not None and mx >= limit:
                self.aborts += 1
                return None
        return mx, seqs


def tight2_run(inst, obj: str, seed: int, time_limit: float, shared=None, wid: int = 0,
               log=None, K: Optional[Kernel] = None, alpha: float = ALPHA0,
               fixed_alpha: bool = False):
    """Set-guided search with the corrected model."""
    t0 = time.time()
    deadline = t0 + time_limit
    K = K or Kernel(inst)
    rng = random.Random(seed)
    st = TSC(inst, alpha=alpha, fixed_alpha=fixed_alpha)
    ev = Eval(inst, K, obj)

    best_val, best_asg, best_seqs = None, None, None
    for key, ruido in (("p", 0.0), ("r", 0.0), ("p", 0.25), ("x", 0.0)):
        build_greedy(st, rng, ruido, key)
        descend_target(st, max(st.costs()) - 1, min(deadline, time.time() + 1.0), rng, use_pair=False)
        r = ev.value(st)
        if r is not None and (best_val is None or r[0] < best_val):
            best_val, best_asg, best_seqs = r[0], st.snapshot(), r[1]
    st.load(best_asg)
    if log:
        log(f"[c{wid}] sementes -> {best_val}  alpha={st.alpha:.3f} kk={[round(x,1) for x in st.kk]}")

    T = max(st.costs()) - 1
    stall = noimp = it = 0
    cache = {}
    while time.time() < deadline:
        it += 1
        deep = (stall > 0 and stall % 25 == 0)
        ok = descend_target(st, T, deadline, rng,
                            pair_cap=PAIR_NODES_DEEP if deep else PAIR_NODES, cache=cache)
        if ok:
            mx_model = max(st.costs())
            r = ev.value(st, limit=best_val)
            if r is not None and r[0] < best_val:
                best_val, best_asg, best_seqs = r[0], st.snapshot(), r[1]
                stall = noimp = 0
                if log:
                    log(f"[c{wid}] {time.time()-t0:6.1f}s it {it} melhor {best_val} "
                        f"alpha={st.alpha:.3f} kk={[round(x,1) for x in st.kk]}")
            else:
                noimp += 1
                if noimp >= NOIMP_PERTURB:
                    noimp = 0
                    perturb(st, T, rng)
            T = mx_model - 1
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
                cache.clear()
            else:
                perturb(st, T, rng)
        if shared is not None and it % 20 == 0:
            cur = shared.get("best")
            if cur is None or best_val < cur[0]:
                shared["best"] = (best_val, list(best_asg))
    if log:
        log(f"[c{wid}] fim {time.time()-t0:.1f}s  it={it} medicoes={ev.calls} abortos={ev.aborts} "
            f"alpha={st.alpha:.3f}")
    return best_val, best_seqs


def _hybrid2_worker(args):
    """Hybrid worker of this layer: corrected set-guided phase, then descent on evaluated costs."""
    path, obj, seed, time_limit, wid, shared, verbose, frac, alpha, fixa, round_len = args
    inst = parse(path)
    t0 = time.time()
    log = (lambda s: print(s, flush=True)) if (wid == 0 and verbose) else None
    R = 1 if not round_len else max(1, int(round(time_limit / round_len)))
    best_val, best_seqs, evals = None, None, 0
    for r in range(R):
        rest_total = time_limit - (time.time() - t0)
        if rest_total <= 0.5:
            break
        tl_r = rest_total / (R - r)
        sd = seed + 1013 * r
        tr0 = time.time()
        v1, s1 = tight2_run(inst, obj, sd, tl_r * frac, log=log, alpha=alpha, fixed_alpha=fixa)
        rest = max(0.5, tl_r - (time.time() - tr0))
        inject = [s1] if (best_seqs is None or r == 0) else [s1, best_seqs]
        W = SeededWalker(inst, obj, sd, log=log, inject=inject)
        b = W.run(rest, None, shared, wid)
        evals += W.evals
        v, sq = (b.total(), [list(x) for x in b.seqs]) if b.total() <= v1 else (v1, s1)
        if best_val is None or v < best_val:
            best_val, best_seqs = v, sq
        if log:
            log(f"[R{r+1}/{R}] {time.time()-t0:6.1f}s rodada={v} melhor={best_val}")
    return best_val, best_seqs, evals


def _tight2_worker(args):
    """Process entry point of one corrected set-guided worker."""
    path, obj, seed, time_limit, wid, shared, verbose, alpha, fixa = args
    inst = parse(path)
    log = (lambda s: print(s, flush=True)) if (wid == 0 and verbose) else None
    t0 = time.time()
    reserva = min(1.5, 0.08 * time_limit)
    val, seqs = tight2_run(inst, obj, seed, time_limit - reserva, shared, wid, log,
                           alpha=alpha, fixed_alpha=fixa)
    val, seqs = pxeo2._polish_true(inst, obj, seed, seqs, val, t0 + time_limit)
    return val, seqs, 0


HYBRID_FRAC = 0.45
ROUND_LEN = 0.0
TIGHT_CORRIGIDO = False
MOTOR = "tt"


def decide_mode(path: str, obj: str) -> str:
    """Procedure selection, as in pxeo2."""
    return pxeo2.decide_mode(path, obj)


def run_parallel(path: str, obj: str, time_limit: float, workers: int, seed: int = 0,
                 iters=None, mode: Optional[str] = None, verbose: bool = True,
                 frac: Optional[float] = None, tight_corrigido: Optional[bool] = None,
                 alpha: float = ALPHA0, fixed_alpha: bool = False,
                 round_len: Optional[float] = None, motor: Optional[str] = None):
    """Run the selected procedure with cooperative workers and return the best result."""
    import multiprocessing as mp
    import npmx
    npmx.build()
    t_det = time.time()
    if mode is None:
        mode = decide_mode(path, obj)
    det = time.time() - t_det
    tl = max(0.5, time_limit - det)
    if frac is None:
        frac = HYBRID_FRAC
    if tight_corrigido is None:
        tight_corrigido = TIGHT_CORRIGIDO
    if round_len is None:
        round_len = ROUND_LEN
    if mode == "classic":
        return pxeo.run_parallel(path, obj, tl, workers, seed, iters)
    if mode == "tight":
        if tight_corrigido:
            fn, args = _tight2_worker, lambda w, sd, sh: (path, obj, sd, tl, w, sh, verbose, alpha, fixed_alpha)
        else:
            fn, args = pxeo2._tight_worker, lambda w, sd, sh: (path, obj, sd, tl, w, sh, verbose)
    elif (motor or MOTOR) == "tt":
        import pxeo3_tt
        fn, args = pxeo3_tt.hybrid_worker, lambda w, sd, sh: (path, obj, sd, tl, w, sh, verbose, frac, alpha)
    else:
        fn, args = _hybrid2_worker, lambda w, sd, sh: (path, obj, sd, tl, w, sh, verbose, frac, alpha, fixed_alpha, round_len)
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
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--frac", type=float, default=None)
    ap.add_argument("--alpha", type=float, default=ALPHA0)
    ap.add_argument("--fixalpha", action="store_true")
    ap.add_argument("--round", type=float, default=None)
    ap.add_argument("--motor", default=None, choices=["tt", "mc"])
    ap.add_argument("--force", default=None, choices=["tight", "hybrid", "classic"])
    a = ap.parse_args(argv)
    path = f"{I1 if a.set == 'I' else I2}/{a.name}"
    t0 = time.time()
    val, seqs, _ = run_parallel(path, a.obj, a.time, a.workers, a.seed, mode=a.force, frac=a.frac,
                                alpha=a.alpha, fixed_alpha=a.fixalpha, round_len=a.round,
                                motor=a.motor)
    inst = parse(path)
    ev = evaluate(inst, seqs)
    assert ev[a.obj] == val, ("re-avaliacao independente divergiu", ev, val)
    print(f"\n== melhor {a.obj} = {val}  (ts,fmax,tft) = {(ev['ts'], ev['fmax'], ev['tft'])} "
          f"em {round(time.time()-t0,1)} s")


if __name__ == "__main__":
    main()
