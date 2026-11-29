"""Exact branch-and-bound over job assignments for SSP-NPM (base version).

Machine costs are separable given the assignment: the optimal cost of a machine
depends only on its job set. The search assigns jobs to machines in decreasing order
of tool count, bounds partial assignments with per-machine relaxations (union of
tools minus capacity, spanning-tree bound of Crama et al., assignment bound for TFT,
minimum-union bound) and memoizes the optimum of every (machine, job set) pair.
"""
from __future__ import annotations
import argparse, glob, json, os, sys, time
from typing import Dict, FrozenSet, List, Optional, Tuple

try:
    from scipy.optimize import linear_sum_assignment as _lsa
    import numpy as _np
    _TEM_SCIPY = True
except Exception:
    _TEM_SCIPY = False
    import sys as _sys
    print("AVISO: scipy/numpy ausentes -- a cota de TFT por atribuicao esta desligada e a busca "
          "vai usar a cota fraca (mais lenta para provar). Instale com: pip install scipy",
          file=_sys.stderr, flush=True)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fable_eval import parse
from npmx import Kernel

from paths import INST_I, INST_II, NPM_DIR, inst_file


class Particao:
    """Branch-and-bound over assignments of jobs to machines with memoized machine optima."""
    def __init__(self, inst, obj: str, kernel_time: float = 2.0, log=None, exact_bound: int = 0):
        """Prepare the instance data, kernel, memo tables and statistics for one objective."""
        self.inst = inst; self.obj = obj; self.K = Kernel(inst)
        self.exact_bound = exact_bound
        self.lbmemo: Dict[Tuple[int, FrozenSet[int]], int] = {}
        self.m = inst["m"]; self.n = inst["j"]; self.cap = inst["cap"]; self.sw = inst["sw"]
        self.tools = inst["tools"]; self.proc = inst["proc"]
        self.memo: Dict[Tuple[int, FrozenSet[int]], Tuple[int, list, bool]] = {}
        self.kernel_time = kernel_time
        self.nodes = 0; self.leaves = 0; self.timed_out = False; self.unproven_leaf = False
        self.log = log
        self.w = [[[max(0, len(self.tools[a] | self.tools[b]) - self.cap[k]) for b in range(self.n)] for a in range(self.n)] for k in range(self.m)]

    def lb_machine(self, k: int, S: List[int], U: set) -> int:
        """Lower bound on the tool insertions of a job set on machine k: distinct tools minus capacity
        and the spanning-tree bound.
        """
        lb = max(0, len(U) - self.cap[k])
        if len(S) >= 2:
            w = self.w[k]; inT = [S[0]]; key = {v: w[S[0]][v] for v in S[1:]}; tot = 0
            while key:
                v = min(key, key=key.get); tot += key[v]; del key[v]
                for u in key:
                    if w[v][u] < key[u]: key[u] = w[v][u]
            lb = max(lb, tot)
        return lb

    def zstar(self, k: int, S: List[int]) -> Tuple[int, list, bool]:
        """Return the optimal tool-switch value of a job set on machine k (memoized), its sequence and
        whether it is proved.
        """
        key = (k, frozenset(S))
        r = self.memo.get(key)
        if r is None:
            seq = self.greedy_seq(k, S)
            z, sq, proven, nodes = self.K.ssp_exact(S, k, time_limit=self.kernel_time, seq0=seq)
            r = (z, sq, proven); self.memo[key] = r
            if not proven: self.unproven_leaf = True
        return r

    def greedy_seq(self, k: int, S: List[int]) -> List[int]:
        """Order a job set greedily by tool overlap, used as initial sequence of the exact machine
        solver.
        """
        if not S: return []
        rem = set(S); cur = max(rem, key=lambda j: len(self.tools[j])); seq = [cur]; rem.remove(cur)
        while rem:
            nxt = max(rem, key=lambda j: (len(self.tools[j] & self.tools[cur]), -len(self.tools[j])))
            seq.append(nxt); rem.remove(nxt); cur = nxt
        return seq

    def tftstar(self, k: int, S: List[int]) -> Tuple[int, list, bool]:
        """Return the optimal total flow time of a job set on machine k (memoized), its sequence and
        whether it is proved.
        """
        key = (k, frozenset(S))
        r = self.memo.get(key)
        if r is None:
            seq = sorted(S, key=lambda j: self.proc[k][j])
            g = self.greedy_seq(k, S)
            if S and self.K.cost(g, k)[2] < self.K.cost(seq, k)[2]:
                seq = g
            c, sq, proven, nodes = self.K.tft_exact(S, k, time_limit=self.kernel_time, seq0=seq)
            r = (c, sq, proven); self.memo[key] = r
            if not proven: self.unproven_leaf = True
        return r

    def lb_tft(self, k: int, S: List[int], U: set) -> int:
        """Lower bound on the total flow time of a job set on machine k: shortest-processing-time order
        plus switch bound.
        """
        if not S: return 0
        ps = sorted(self.proc[k][j] for j in S); n = len(ps)
        lb = sum((n - i) * ps[i] for i in range(n))
        mins = self.lb_machine(k, S, U)
        cap = max(1, self.cap[k])
        lb += self.sw[k] * sum(1 + i // cap for i in range(mins))
        return lb

    def leaf_cost(self, parts: List[List[int]]) -> int:
        """Return the objective of a complete assignment from the machine optima."""
        if self.obj == "ts":
            return sum(self.zstar(k, parts[k])[0] for k in range(self.m))
        if self.obj == "tft":
            return sum(self.tftstar(k, parts[k])[0] for k in range(self.m))
        tot = 0
        for k in range(self.m):
            z = self.zstar(k, parts[k])[0]
            tot = max(tot, sum(self.proc[k][j] for j in parts[k]) + self.sw[k] * z)
        return tot

    def lb_exact_or_weak(self, k, S, U) -> int:
        """Return the exact machine optimum for small job sets and the relaxation bound otherwise.
        """
        if self.obj == "tft": weak = self.lb_tft(k, S, U)
        else: weak = self.lb_machine(k, S, U) * (self.sw[k] if self.obj == "fmax" else 1) + (sum(self.proc[k][j] for j in S) if self.obj == "fmax" else 0)
        if len(S) < 2 or len(S) > self.exact_bound: return weak
        key = (k, frozenset(S)); v = self.lbmemo.get(key)
        if v is None:
            if self.obj == "tft":
                seq = sorted(S, key=lambda j: self.proc[k][j]); c, sq, proven, _ = self.K.tft_exact(S, k, time_limit=0.2, seq0=seq, node_limit=20000)
                v = c if proven else weak
            else:
                seq = self.greedy_seq(k, S); z, sq, proven, _ = self.K.ssp_exact(S, k, time_limit=0.2, seq0=seq, node_limit=20000)
                v = (z * self.sw[k] + sum(self.proc[k][j] for j in S) if self.obj == "fmax" else z) if proven else weak
                if proven: self.memo.setdefault((k, frozenset(S)), (z, sq, True))
            v = max(v, weak); self.lbmemo[key] = v
        return v

    def _min_union_tables(self):
        """Precompute, for every machine, the minimum number of distinct tools of any i jobs
        (minimum-union table).
        """
        import numpy as np
        if hasattr(self, "_g"): return self._g
        self._g = []
        for k in range(self.m):
            jobs = [j for j in range(self.n) if len(self.tools[j]) <= self.cap[k]]
            n = len(jobs)
            if n > 22:
                self._g.append(None); continue
            R = [sum(1 << t for t in self.tools[j]) for j in jobs]
            Um = np.zeros(1 << n, dtype=np.int64)
            pc = np.zeros(1 << n, dtype=np.int16)
            for b in range(n):
                lo, hi = 1 << b, 1 << (b + 1)
                Um[lo:hi] = Um[:lo] | R[b]; pc[lo:hi] = pc[:lo] + 1
            x = Um.copy(); cnt = np.zeros_like(x)
            while x.any():
                cnt += x & 1; x >>= 1
            g = [0] * (n + 1)
            for i in range(1, n + 1):
                sel = cnt[pc == i]; g[i] = int(sel.min()) if sel.size else 0
            self._g.append(g)
        return self._g

    def lb_switch_abel(self, k, S) -> int:
        """Switch lower bound of a job set from the minimum-union table (positional bound)."""
        g = self._min_union_tables()[k]
        if g is None: return 0
        return self.sw[k] * sum(max(0, g[i] - self.cap[k]) for i in range(1, len(S) + 1))

    def lb_tft_assign(self, parts, U) -> int:
        """Total-flow-time lower bound of a partial assignment by a linear assignment of jobs to
        machine positions.
        """
        import numpy as np
        from scipy.optimize import linear_sum_assignment
        n, m = self.n, self.m
        where = [-1] * n
        for k in range(m):
            for j in parts[k]: where[j] = k
        BIG = 10 ** 6
        cost = np.full((n, m * n), BIG, dtype=np.int64)
        for j in range(n):
            for k in range(m):
                if where[j] not in (-1, k) or len(self.tools[j]) > self.cap[k]: continue
                for r in range(1, n + 1):
                    cost[j, k * n + r - 1] = self.proc[k][j] * r
        rows, cols = linear_sum_assignment(cost)
        lb = int(cost[rows, cols].sum())
        if lb >= BIG: return BIG
        for k in range(m):
            mins = self.lb_machine(k, parts[k], U[k]); cap = max(1, self.cap[k])
            weak = self.sw[k] * sum(1 + i // cap for i in range(mins))
            lb += max(weak, self.lb_switch_abel(k, parts[k]))
        return lb

    def bound(self, parts, U, P) -> int:
        """Lower bound of a partial assignment under the current objective."""
        if self.obj == "tft" and getattr(self, "assign_bound", True) and _TEM_SCIPY:
            return self.lb_tft_assign(parts, U)
        if self.exact_bound:
            vals = [self.lb_exact_or_weak(k, parts[k], U[k]) for k in range(self.m)]
            return max(vals) if self.obj == "fmax" else sum(vals)
        if self.obj == "ts":
            return sum(self.lb_machine(k, parts[k], U[k]) for k in range(self.m))
        if self.obj == "tft":
            return sum(self.lb_tft(k, parts[k], U[k]) for k in range(self.m))
        return max(P[k] + self.sw[k] * self.lb_machine(k, parts[k], U[k]) for k in range(self.m))

    def solve(self, ub: int, time_limit: float, ub_solution=None):
        """Run the branch-and-bound from an upper bound within a time limit."""
        order = sorted(range(self.n), key=lambda j: -len(self.tools[j]))
        self.deadline = time.time() + time_limit
        self.best = ub; self.best_parts = ub_solution; self.root_lb = None
        parts = [[] for _ in range(self.m)]; U = [set() for _ in range(self.m)]; P = [0] * self.m
        self._rec(0, order, parts, U, P)
        return self.best, self.best_parts

    def _rec(self, d, order, parts, U, P):
        """Assign the job at depth d to every machine in turn, pruning by the bound."""
        if self.timed_out: return
        self.nodes += 1
        if (self.nodes & 4095) == 0 and time.time() > self.deadline:
            self.timed_out = True; return
        lb = self.bound(parts, U, P)
        if lb >= self.best: return
        if d == self.n:
            self.leaves += 1
            c = self.leaf_cost(parts)
            if c < self.best:
                self.best = c; self.best_parts = [list(p) for p in parts]
                if self.log: self.log(f"    incumbente {c} apos {self.nodes} nos, {self.leaves} folhas")
            return
        j = order[d]
        cands = [k for k in range(self.m) if len(self.tools[j]) <= self.cap[k]]
        cands.sort(key=lambda k: -(len(self.tools[j] & U[k]) - (0 if self.obj == "ts" else P[k] * 0.0)))
        for k in cands:
            addU = self.tools[j] - U[k]
            parts[k].append(j); U[k] |= addU; P[k] += self.proc[k][j]
            self._rec(d + 1, order, parts, U, P)
            parts[k].pop(); U[k] -= addU; P[k] -= self.proc[k][j]
            if self.timed_out: return


def main(argv=None):
    """Command-line entry point of the base search."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--obj", default="ts"); ap.add_argument("--ids", default="1-160")
    ap.add_argument("--time", type=float, default=300.0); ap.add_argument("--kernel-time", type=float, default=2.0)
    ap.add_argument("--ub-dir", default=__import__("paths").RESULTS)
    ap.add_argument("--out", default="particao_I.jsonl"); ap.add_argument("--exact-bound", type=int, default=0)
    a = ap.parse_args(argv)
    lo, hi = (int(x) for x in a.ids.split("-"))
    for i in range(lo, hi + 1):
        path = glob.glob(f"{INST_I}/ins{i}_*.csv")[0]; inst = parse(path)
        ref = json.load(open(f"{a.ub_dir}/{a.obj}_{i}.json"))
        ub = ref["value"] + 1
        t0 = time.time(); Pz = Particao(inst, a.obj, a.kernel_time, log=lambda s: print(s, flush=True), exact_bound=a.exact_bound)
        best, parts = Pz.solve(ub, a.time)
        status = "TIMEOUT" if Pz.timed_out else ("OPT" if not Pz.unproven_leaf else "OPT?(folha nao provada)")
        rec = dict(instance=i, obj=a.obj, ref=ref["value"], ref_status=ref["status"], best=best if best < ub else None,
                   status=status, nodes=Pz.nodes, leaves=Pz.leaves, memo=len(Pz.memo), seconds=round(time.time() - t0, 2),
                   parts=parts)
        print(json.dumps({k: v for k, v in rec.items() if k != "parts"}), flush=True)
        with open(a.out, "a") as fh: fh.write(json.dumps(rec) + "\n")


if __name__ == "__main__":
    main()
