#!/usr/bin/env python3
"""Structural bounds and certificates of the 180 RCPMS-II instances -> results/rcpms/fable5/full_16w_minipc/
structural_certificates_180.csv. Per instance: m, n, l (declared molds), used_molds (|F|), C0 (exact optimum of the
unfragmented regime, rcpms_aggregate.exact_unfragmented_optimum), L1 (fragmented floor), L_struct = min(C0, L1),
L_base = max(max_f W_f, ceil((sum_f W_f + Delta [|F| - m]_+) / m)) (the workload-and-mandatory-setup bound that uses
no partition), the best BS-EO makespan of the campaign, certified = best attains L_struct, gap = 100 (best / L_struct - 1),
certified_base = best attains L_base, and the wall-clock seconds of the C0 computation on this machine.

    python structural_certificates.py            # writes the CSV and prints the counts
"""
from __future__ import annotations

import csv
import glob
import math
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from rcpms_core import load_instance  # noqa: E402
from rcpms_aggregate import exact_unfragmented_optimum, fragmented_floor, mould_workloads  # noqa: E402

INSTANCES = ROOT / "calmels_pt_brkga_git" / "PT-FMS" / "RCPMS" / "instance" / "RCPMSII"
CAMPAIGN = ROOT / "results" / "rcpms" / "fable5" / "full_16w_minipc" / "rcpms_10runs" / "bseo_instance_summary.csv"
OUT = ROOT / "results" / "rcpms" / "fable5" / "full_16w_minipc" / "structural_certificates_180.csv"


def base_bound(inst) -> int:
    """Baseline lower bound L_base: the largest mold workload and the average load with the mandatory
    setups.
    """
    w = mould_workloads(inst)
    m, delta = int(inst["m"]), int(inst["change"])
    return max(max(w), math.ceil((sum(w) + delta * max(0, len(w) - m)) / m))


def main() -> int:
    """Compute C0, L1, L_struct and L_base for the 180 instances and count the certificates against the
    best campaign values.
    """
    best = {}
    with CAMPAIGN.open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            best[row["stem"] if "stem" in row else row["instance"]] = int(float(row["best"]))
    rows = []
    for path in sorted(glob.glob(str(INSTANCES / "*"))):
        stem = os.path.basename(path)
        inst = load_instance(path)
        t0 = time.perf_counter()
        c0 = exact_unfragmented_optimum(inst)
        c0_s = time.perf_counter() - t0
        l1 = fragmented_floor(inst)
        ls = min(c0, l1)
        lb = base_bound(inst)
        b = best[stem]
        num = int(stem.split("_")[2])
        rows.append(dict(stem=stem, num=num, m=int(inst["m"]), n=int(inst["n"]), l=int(inst["t"]),
                         used_molds=len(mould_workloads(inst)), c0=c0, l1=l1, lstruct=ls, lbase=lb, best=b,
                         certified=int(b == ls), gap=100.0 * (b / ls - 1), certified_base=int(b == lb),
                         c0_seconds=round(c0_s, 4)))
    rows.sort(key=lambda r: r["num"])
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        w = csv.DictWriter(handle, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    cert = [r for r in rows if r["certified"]]
    print(f"{len(rows)} instances; certified by L_struct {len(cert)} "
          f"({', '.join(f'{n}: {sum(1 for r in cert if r[chr(110)] == n)}' for n in (50, 100, 200))}); "
          f"certified by L_base {sum(r['certified_base'] for r in rows)}; L_struct > L_base on "
          f"{sum(1 for r in rows if r['lstruct'] > r['lbase'])} instances; "
          f"C0 < L1 {sum(1 for r in rows if r['c0'] < r['l1'])}, C0 = L1 {sum(1 for r in rows if r['c0'] == r['l1'])}, "
          f"best < C0 {sum(1 for r in rows if r['best'] < r['c0'])}; negative gaps {sum(1 for r in rows if r['gap'] < 0)}; "
          f"C0 time median {sorted(r['c0_seconds'] for r in rows)[len(rows)//2]:.4f} s, max {max(r['c0_seconds'] for r in rows):.3f} s "
          f"(used molds up to {max(r['used_molds'] for r in rows)})")
    print(f"written: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
