#!/usr/bin/env python3
"""Ablation of the exact SSP-NPM-I search (exato16.ParticaoRapida): the same branch-and-bound over job-to-machine
assignments run with its mechanisms switched off one at a time, on a representative subset of instances, in a single
process with the proven optimum + 1 as initial bound (the protocol of the campaign, without the prefix parallelism).
Arms:
  full        the campaign search (memoized per-machine optima and bounds, assignment bound for TFT, Abel bound)
  no-memo     per-machine optima and lower bounds recomputed at every node (memo tables disabled)
  weak-bound  TFT only: at the assignment nodes, no minimum-cost assignment of jobs to weighted machine positions and
              no Abel bound; each machine keeps the shortest-processing-time order of its assigned jobs and the
              insertion cost of the larger of the union and spanning-tree bounds (Particao.lb_tft, lb_machine)
  no-bound    no bound at the assignment nodes: only the incumbent test at the leaves (enumeration)
The machine kernels that evaluate the leaves are the same in every arm.
Each arm records nodes, leaves, seconds (to 0.01 s), the value found and whether the search finished (proved) within
--time. Output: results/npm/ssp-npm-set-i/ablation_exact/ablation_exact.csv, ablation_exact_summary.csv next to it,
and a printed summary. The summary reports, per objective and arm: the runs proved within the limit; the pairs
closed by the arm and by the full arm, with the median and maximum of the per-instance node ratio to the full arm
over those pairs; the same for the time ratio over the pairs whose full-arm time is at least 0.01 s; and the runs
stopped at the limit, with the median number of nodes visited by then.

A file holds one configuration (time limit and kernel time). The script resumes a file only under the time limit
stored in it; start another configuration in a new file with --out.

    python ablation_exact.py --report                                   # summarize the stored 300-second file
    python ablation_exact.py --report --out <file.csv>                  # summarize another file
    python ablation_exact.py                                            # resume the stored file (runs what is missing)
    python ablation_exact.py --out results/smoke/ablation_new.csv --time 60 --ids 1,2 --obj tft   # new configuration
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


TIMER_RESOLUTION = 0.01   # seconds are stored with two decimals


def summarize(rows):
    """Per objective and arm: proofs, node and time ratios to the full arm over the pairs both arms close, and the
    work done by the runs stopped at the limit.
    """
    import statistics
    out = []
    objectives = [o for o in ("fmax", "tft", "ts") if any(r["objective"] == o for r in rows)]
    for obj in objectives:
        full = {int(r["instance"]): r for r in rows if r["objective"] == obj and r["arm"] == "full"}
        for arm in ("full", "no-memo", "weak-bound", "no-bound"):
            runs = [r for r in rows if r["objective"] == obj and r["arm"] == arm]
            if not runs:
                continue
            proved = [r for r in runs if int(r["proved"])]
            both = [r for r in proved if int(r["instance"]) in full and int(full[int(r["instance"])]["proved"])]
            nodes = [int(r["nodes"]) / int(full[int(r["instance"])]["nodes"]) for r in both]
            timed = [r for r in both if float(full[int(r["instance"])]["seconds"]) >= TIMER_RESOLUTION]
            times = [float(r["seconds"]) / float(full[int(r["instance"])]["seconds"]) for r in timed]
            capped = [int(r["nodes"]) for r in runs if not int(r["proved"])]
            out.append(dict(objective=obj, arm=arm, runs=len(runs), proved=len(proved), closed_by_both=len(both),
                            node_ratio_median=round(statistics.median(nodes), 2) if nodes else "",
                            node_ratio_max=round(max(nodes), 1) if nodes else "",
                            timed_pairs=len(timed),
                            time_ratio_median=round(statistics.median(times), 2) if times else "",
                            time_ratio_max=round(max(times), 1) if times else "",
                            capped_runs=len(capped),
                            capped_nodes_median=int(statistics.median(capped)) if capped else ""))
    return out


def report(rows, path):
    """Print the summary of a result file and write it next to the file as <name>_summary.csv."""
    table = summarize(rows)
    print("\nsummary: proved / runs; pairs closed by the arm and by the full arm, node ratio median (max); "
          "pairs with a full-arm time of at least 0.01 s, time ratio median (max); runs at the limit, median nodes")
    for r in table:
        print(f"  {r['objective']:<4} {r['arm']:<11} proved {r['proved']:>2}/{r['runs']:<2}  both {r['closed_by_both']:>2}  "
              f"nodes {r['node_ratio_median']!s:>8} ({r['node_ratio_max']!s:>8})  timed {r['timed_pairs']:>2}  "
              f"time {r['time_ratio_median']!s:>8} ({r['time_ratio_max']!s:>8})  at the limit {r['capped_runs']:>2}  "
              f"median nodes {r['capped_nodes_median']!s:>9}")
    if table:
        target = path.with_name(path.stem + "_summary.csv")
        with target.open("w", newline="", encoding="utf-8") as h:
            w = csv.DictWriter(h, fieldnames=list(table[0]), lineterminator="\n"); w.writeheader(); w.writerows(table)
        print(f"written: {target}")


def main() -> int:
    """Command-line entry point: run the arms on the selected instances, write the CSV and report the summary."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--obj", default="fmax,tft,ts")
    ap.add_argument("--ids", default=DEFAULT_IDS)
    ap.add_argument("--arms", default="full,no-memo,weak-bound,no-bound")
    ap.add_argument("--time", type=float, default=300.0, help="seconds per run (single process)")
    ap.add_argument("--kernel-time", type=float, default=2.0)
    ap.add_argument("--out", type=Path, default=OUT / "ablation_exact.csv",
                    help="result file; one file per configuration (time limit and kernel time)")
    ap.add_argument("--report", action="store_true", help="summarize the result file without running anything")
    a = ap.parse_args()
    ids = [int(x) for x in a.ids.split(",") if x]
    arms = a.arms.split(","); objs = a.obj.split(",")
    done = {}
    if a.out.is_file():
        for r in csv.DictReader(a.out.open(encoding="utf-8")):
            done[(int(r["instance"]), r["objective"], r["arm"])] = r
    rows = list(done.values())
    if a.report:
        if not rows:
            raise SystemExit(f"{a.out}: no stored runs to summarize")
        report(rows, a.out)
        return 0
    stored = sorted({float(r["time_limit"]) for r in rows})
    if stored and stored != [a.time]:
        raise SystemExit(f"{a.out} holds runs with --time {', '.join(f'{t:g}' for t in stored)}; this call asks for "
                         f"--time {a.time:g}. Use --report to summarize the file, repeat the stored time limit to "
                         f"resume it, or give a new file with --out for another configuration.")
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
    report(rows, a.out)
    print(f"written: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
