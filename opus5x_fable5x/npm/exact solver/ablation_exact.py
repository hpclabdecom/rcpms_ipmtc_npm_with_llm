#!/usr/bin/env python3
"""Ablation of the exact SSP-NPM-I search (exato16.ParticaoRapida): the same branch-and-bound over job-to-machine
assignments run with its mechanisms switched off one at a time, on a representative subset of instances, in a single
process with the proven optimum + 1 as initial bound (the protocol of the campaign, without the prefix parallelism).
Arms:
  full        the campaign search (memoized per-machine optima and bounds, assignment bound for TFT, Abel bound)
  no-memo     per-machine optima and lower bounds recomputed at every node (memo tables disabled)
  weak-bound  no assignment bound (TFT) and no Abel bound: only the workload/union bounds of Particao
  no-bound    no pruning except the incumbent test at the leaves (enumeration)
Each arm records nodes, leaves, seconds, the value found and whether the search finished (proved) within --time.
Output: results/npm/ssp-npm-set-i/ablation_exact/ablation_exact.csv and a printed summary.

    python ablation_exact.py [--obj fmax,tft,ts] [--ids 1,2,21,22,...] [--arms full,no-memo,weak-bound,no-bound] [--time 300]
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI); sys.path.insert(0, os.path.dirname(AQUI))
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
from paths import RESULTS, inst_file  # noqa: E402
from fable_eval import parse  # noqa: E402
from particao_exata import Particao  # noqa: E402
import exato16  # noqa: E402

ROOT = Path(AQUI).resolve().parents[2]
OUT = ROOT / "results" / "npm" / "ssp-npm-set-i" / "ablation_exact"
FINAL = {o: ROOT / "results" / "npm" / "ssp-npm-set-i" / "full_16w_minipc" / "w16_3600" / f"setI_{o}_final.jsonl"
         for o in ("fmax", "tft", "ts")}
DEFAULT_IDS = "1,2,21,22,41,42,61,62,81,82,101,102,121,122,141,142"   # two per (m, j, t) group


class Ablacao(exato16.ParticaoRapida):
    """Exact search with one mechanism switched off according to arm."""
    arm = "full"

    def zstar(self, k, S):
        """Machine tool-switch optimum, without memoization in the no-memo arm."""
        if self.arm == "no-memo":
            self.memo.pop((k, frozenset(S)), None)
        return exato16.ParticaoRapida.zstar(self, k, S)

    def tftstar(self, k, S):
        """Machine total-flow-time optimum, without memoization in the no-memo arm."""
        if self.arm == "no-memo":
            self.memo.pop((k, frozenset(S)), None)
        return exato16.ParticaoRapida.tftstar(self, k, S)

    def _lbm(self, k, S, U):
        """Machine bound, without memoization in the no-memo arm."""
        if self.arm == "no-memo":
            return self.lb_machine(k, S, U)
        return exato16.ParticaoRapida._lbm(self, k, S, U)

    def _abel(self, k, nS):
        """Positional switch bound, without memoization in the no-memo arm."""
        if self.arm == "no-memo":
            return self.lb_switch_abel(k, list(range(nS)))
        return exato16.ParticaoRapida._abel(self, k, nS)

    def prepara(self):
        """Initialize the search; the bound arms drop the assignment bound."""
        exato16.ParticaoRapida.prepara(self)
        if self.arm in ("weak-bound", "no-bound"):
            self._C0 = None; self._W = None          # no assignment bound
            self.assign_bound = False

    def bound(self, parts, U, P):
        """Lower bound of the arm: none, workload and union bounds only, or the full bound."""
        if self.arm == "no-bound":
            return 0
        if self.arm == "weak-bound":
            return Particao.bound(self, parts, U, P)   # workload / union bounds only
        return exato16.ParticaoRapida.bound(self, parts, U, P)


def optima(obj):
    """Read the proven optima and proof flags of an objective."""
    out = {}
    for line in FINAL[obj].open(encoding="utf-8"):
        if line.strip():
            r = json.loads(line)
            out[int(r["instance"])] = (int(r["best"]), r["status"] == "OPT")
    return out


def run_one(i, obj, arm, limit, kernel_time):
    """Run one arm on one instance from the optimum plus one and return proof, time and nodes."""
    inst = parse(inst_file("I", i))
    opt, proved = optima(obj)[i]
    P = Ablacao(inst, obj, kernel_time)
    P.arm = arm
    P.cota_trocas = False
    t0 = time.perf_counter()
    best, parts, nodes = P.resolve_prefixo(opt + 1, limit, [])
    secs = time.perf_counter() - t0
    finished = not P.timed_out and not P.unproven_leaf
    return dict(instance=i, objective=obj, arm=arm, optimum=opt, campaign_proved=int(proved), found=best if best <= opt else "",
                attained=int(best == opt), proved=int(finished and best == opt), timed_out=int(P.timed_out),
                nodes=P.nodes, leaves=P.leaves, seconds=round(secs, 2), time_limit=limit)


def main() -> int:
    """Command-line entry point: run the arms on the selected instances and write the CSV."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--obj", default="fmax,tft,ts")
    ap.add_argument("--ids", default=DEFAULT_IDS)
    ap.add_argument("--arms", default="full,no-memo,weak-bound,no-bound")
    ap.add_argument("--time", type=float, default=300.0, help="seconds per run (single process)")
    ap.add_argument("--kernel-time", type=float, default=2.0)
    ap.add_argument("--out", type=Path, default=OUT / "ablation_exact.csv")
    a = ap.parse_args()
    ids = [int(x) for x in a.ids.split(",") if x]
    arms = a.arms.split(","); objs = a.obj.split(",")
    done = {}
    if a.out.is_file():
        for r in csv.DictReader(a.out.open(encoding="utf-8")):
            done[(int(r["instance"]), r["objective"], r["arm"])] = r
    rows = list(done.values())
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fields = ["instance", "objective", "arm", "optimum", "campaign_proved", "found", "attained", "proved", "timed_out",
              "nodes", "leaves", "seconds", "time_limit"]
    for obj in objs:
        for i in ids:
            for arm in arms:
                if (i, obj, arm) in done:
                    continue
                r = run_one(i, obj, arm, a.time, a.kernel_time)
                rows.append(r); done[(i, obj, arm)] = r
                print(f"ins{i:<4} {obj:<4} {arm:<11} opt {r['optimum']:<7} found {r['found']!s:<7} proved {r['proved']} "
                      f"nodes {r['nodes']:<10} {r['seconds']:>8.2f} s{'  TIMEOUT' if r['timed_out'] else ''}", flush=True)
                with a.out.open("w", newline="", encoding="utf-8") as h:
                    w = csv.DictWriter(h, fieldnames=fields); w.writeheader(); w.writerows(rows)
    # summary: per objective and arm, proofs within the limit, median nodes and seconds ratio to full
    print("\nsummary (per objective and arm): proved / runs, median seconds, median nodes, median ratio to the full arm")
    import statistics
    for obj in objs:
        full = {int(r["instance"]): r for r in rows if r["objective"] == obj and r["arm"] == "full"}
        for arm in arms:
            L = [r for r in rows if r["objective"] == obj and r["arm"] == arm]
            if not L:
                continue
            secs = [float(r["seconds"]) for r in L]; nodes = [int(r["nodes"]) for r in L]
            rs = [float(r["seconds"]) / max(1e-3, float(full[int(r["instance"])]["seconds"])) for r in L if int(r["instance"]) in full]
            rn = [int(r["nodes"]) / max(1, int(full[int(r["instance"])]["nodes"])) for r in L if int(r["instance"]) in full]
            print(f"  {obj:<4} {arm:<11} proved {sum(int(r['proved']) for r in L):>2}/{len(L):<2} median s {statistics.median(secs):>9.2f} "
                  f"median nodes {statistics.median(nodes):>10.0f} ratio s {statistics.median(rs) if rs else float('nan'):>8.2f} ratio nodes {statistics.median(rn) if rn else float('nan'):>8.2f}")
    print(f"written: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
