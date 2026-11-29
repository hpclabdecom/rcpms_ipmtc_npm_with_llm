"""PX-EO hybrid procedure: second phase on evaluated sequence costs.

After the set-guided phase (45% of the allowance), the search descends on evaluated
machine costs: candidate relocations and swaps are ranked by the corrected relaxed
model of pxeo3, and the best-ranked ones (14 relocations and, if needed, 10 swaps)
receive full evaluation with the kernel.
"""
from __future__ import annotations
import random, time
from typing import Optional

import pxeo
import pxeo2
import pxeo3
from fable_eval import parse
from npmx import Kernel
from pxeo2 import _phi

CAND = 14
CAND_SWAP = 10
INTENS_EVERY = 40
KICK_STALL = 12


def _vec(cost):
    """Decreasing cost vector used for lexicographic comparison."""
    return tuple(sorted(cost, reverse=True))


def tt_run(inst, obj: str, seed: int, time_limit: float, K: Optional[Kernel] = None,
           log=None, init_seqs=None, cand: int = CAND, alpha: float = pxeo3.ALPHA0,
           wid: int = 0, shared=None):
    """Descent on evaluated costs guided by the corrected model, with kicks and restarts, from the
    injected schedules.
    """
    t0 = time.time()
    deadline = t0 + time_limit
    K = K or Kernel(inst)
    rng = random.Random(seed)
    m = inst["m"]
    st = pxeo3.TSC(inst, alpha=alpha, fixed_alpha=True)
    E = pxeo.Estado(inst, K, obj)

    def anchor(k):
        """Reset the correction of machine k so that the model matches its evaluated cost."""
        S = st.jobs[k]
        if not S or not st.sw[k]:
            st.kk[k] = 0.0
            return
        z = st.usz[k] - st.cap[k]
        if z < 0:
            z = 0
        st.kk[k] = (E.cost[k] - st.P[k]) / st.sw[k] - z - st.alpha * len(S)

    def load(seqs, resequence=False):
        """Load machine sequences into the state, optionally re-sequencing them."""
        asg = [0] * inst["j"]
        for k, s in enumerate(seqs):
            for j in s:
                asg[j] = k
        st.load(asg)
        for k, s in enumerate(seqs):
            sq = list(s)
            if resequence and len(sq) >= 3:
                sq, _ = K.local_search(pxeo.seq_afinidade(E, k, sq), k, obj)
            E.set_seq(k, sq)
            anchor(k)

    if init_seqs is None:
        load([list(s) for s in pxeo.construir_afinidade(E, rng).seqs])
    else:
        load([list(s) for s in init_seqs], resequence=True)
    best = E.copy()
    best_val = best.total()
    if log:
        log(f"[tt{wid}] partida {best_val}")

    T = best_val - 1
    it = stall = since_int = 0
    while time.time() < deadline:
        it += 1
        cost = E.cost
        ph = _phi(cost, T)
        if ph == 0:
            v = E.total()
            if v < best_val:
                best_val, best = v, E.copy()
                if log:
                    log(f"[tt{wid}] {time.time()-t0:6.1f}s it {it} melhor {best_val}")
            T = max(cost) - 1
            stall = 0
            continue
        cur = (ph, _vec(cost))
        viol = [k for k in range(m) if cost[k] > T]

        prop = []
        for k1 in viol:
            for j in list(st.jobs[k1]):
                e1 = st.c_rem(j, k1)
                for k2 in st.elig[j]:
                    if k2 == k1:
                        continue
                    e2 = st.c_add(j, k2)
                    nc = list(cost)
                    nc[k1] = e1
                    nc[k2] = e2
                    prop.append((_phi(nc, T), sorted(nc, reverse=True), j, k1, k2))
        prop.sort(key=lambda x: (x[0], x[1]))

        bestmv = None
        for _, _, j, k1, k2 in prop[:cand]:
            seq1 = [x for x in E.seqs[k1] if x != j]
            c1 = K.seq_cost(seq1, k1, obj) if seq1 else 0
            c2, pos = K.best_insertion(E.seqs[k2], k2, obj, j)
            nc = list(cost)
            nc[k1] = c1
            nc[k2] = c2
            key = (_phi(nc, T), _vec(nc))
            if key < cur and (bestmv is None or key < bestmv[0]):
                seq2 = list(E.seqs[k2])
                seq2.insert(pos, j)
                bestmv = (key, j, k1, k2, seq1, seq2)

        if bestmv is None and prop:
            sw_prop = []
            for k1 in viol:
                for j in list(st.jobs[k1]):
                    for k2 in st.elig[j]:
                        if k2 == k1:
                            continue
                        for j2 in list(st.jobs[k2]):
                            if k1 not in st.eligset[j2]:
                                continue
                            st.rem(j)
                            st.rem(j2)
                            e1 = st.c_add(j2, k1)
                            e2 = st.c_add(j, k2)
                            st.add(j, k1)
                            st.add(j2, k2)
                            nc = list(cost)
                            nc[k1] = e1
                            nc[k2] = e2
                            sw_prop.append((_phi(nc, T), sorted(nc, reverse=True), j, j2, k1, k2))
            sw_prop.sort(key=lambda x: (x[0], x[1]))
            for _, _, j, j2, k1, k2 in sw_prop[:CAND_SWAP]:
                s1 = [x for x in E.seqs[k1] if x != j]
                s2 = [x for x in E.seqs[k2] if x != j2]
                c2, p2 = K.best_insertion(s2, k2, obj, j)
                c1, p1 = K.best_insertion(s1, k1, obj, j2)
                nc = list(cost)
                nc[k1] = c1
                nc[k2] = c2
                key = (_phi(nc, T), _vec(nc))
                if key < cur and (bestmv is None or key < bestmv[0]):
                    s2b = list(s2)
                    s2b.insert(p2, j)
                    s1b = list(s1)
                    s1b.insert(p1, j2)
                    bestmv = (key, None, k1, k2, s1b, s2b, j, j2)

        if bestmv is not None:
            if bestmv[1] is None:
                _, _, k1, k2, s1b, s2b, j, j2 = bestmv
                st.rem(j)
                st.rem(j2)
                st.add(j2, k1)
                st.add(j, k2)
                E.set_seq(k1, s1b)
                E.set_seq(k2, s2b)
            else:
                _, j, k1, k2, seq1, seq2 = bestmv
                st.rem(j)
                st.add(j, k2)
                E.set_seq(k1, seq1)
                E.set_seq(k2, seq2)
            anchor(k1)
            anchor(k2)
            stall = 0
            since_int += 1
            if since_int >= INTENS_EVERY:
                since_int = 0
                k = max(range(m), key=lambda x: E.cost[x])
                if len(E.seqs[k]) >= 3:
                    sq, c = K.local_search(E.seqs[k], k, obj)
                    if c < E.cost[k]:
                        E.set_seq(k, sq)
                    anchor(k)
            continue

        stall += 1
        if stall == 1:
            mudou = False
            for k in sorted(range(m), key=lambda x: -E.cost[x])[:3]:
                if len(E.seqs[k]) < 3:
                    continue
                sq, c = K.local_search(E.seqs[k], k, obj)
                if c < E.cost[k]:
                    E.set_seq(k, sq)
                    mudou = True
                if E.cost[k] > T and E.exato_maquina(k, time_limit=0.2, node_cap=40000):
                    mudou = True
                anchor(k)
            if mudou:
                continue
        if stall >= KICK_STALL:
            stall = 0
            src = rng.random()
            if shared is not None and src < 0.3 and shared.get("best") is not None \
                    and shared["best"][0] <= best_val:
                load(shared["best"][1])
            elif src < 0.55:
                load([list(s) for s in pxeo.construir_afinidade(E, rng, ruido=0.4).seqs])
            else:
                load([list(s) for s in best.seqs])
                for _ in range(3):
                    _kick(st, E, K, obj, rng, T, anchor)
            T = max(max(E.cost) - 1, best_val - 1)
        else:
            _kick(st, E, K, obj, rng, T, anchor)
        if shared is not None and it % 50 == 0:
            cs = shared.get("best")
            if cs is None or best_val < cs[0]:
                shared["best"] = (best_val, [list(x) for x in best.seqs])

    if log:
        log(f"[tt{wid}] fim {time.time()-t0:.1f}s it={it} -> {best_val}")
    return best_val, [list(s) for s in best.seqs]


def _kick(st, E, K, obj, rng, T, anchor):
    """Move jobs from machines above the target (or from the critical machine) to other machines."""
    cost = E.cost
    viol = [k for k in range(E.m) if cost[k] > T] or [max(range(E.m), key=lambda k: cost[k])]
    k = rng.choice(viol)
    if len(E.seqs[k]) < 2:
        return
    q = rng.randint(1, min(3, len(E.seqs[k]) - 1))
    jobs = sorted(E.seqs[k], key=lambda j: -E.marginal(k, j))
    chosen = []
    for _ in range(q):
        cand = [j for j in jobs if j not in chosen]
        if not cand:
            break
        chosen.append(cand[min(len(cand) - 1, int(len(cand) * (rng.random() ** 1.4)))])
    seq = [x for x in E.seqs[k] if x not in chosen]
    for j in chosen:
        st.rem(j)
    E.set_seq(k, seq)
    anchor(k)
    for j in chosen:
        opts = sorted(((st.c_add(j, k2), k2) for k2 in st.elig[j]))
        pick = opts[0][1] if rng.random() < 0.7 else opts[rng.randrange(min(3, len(opts)))][1]
        st.add(j, pick)
        c, pos = K.best_insertion(E.seqs[pick], pick, obj, j)
        s = list(E.seqs[pick])
        s.insert(pos, j)
        E.set_seq(pick, s)
        anchor(pick)


def hybrid_worker(args):
    """Hybrid worker: corrected set-guided phase for a fraction of the allowance, then tt_run."""
    path, obj, seed, time_limit, wid, shared, verbose, frac, alpha = args
    inst = parse(path)
    t0 = time.time()
    log = (lambda s: print(s, flush=True)) if (wid == 0 and verbose) else None
    K = Kernel(inst)
    v1, s1 = (None, None)
    if frac > 0.01:
        v1, s1 = pxeo2.tight_run(inst, obj, seed, time_limit * frac, K=K, log=log)
    rest = max(0.5, time_limit - (time.time() - t0))
    v2, s2 = tt_run(inst, obj, seed, rest, K=K, log=log, init_seqs=s1, alpha=alpha,
                    wid=wid, shared=shared)
    if v1 is None or v2 <= v1:
        return v2, s2, 0
    return v1, s1, 0
