#!/usr/bin/env python3
"""What the stored decoder states save: work and time with and without reuse of unchanged prefixes (PR-EO v2, IPMTC).

The decoder state after a prefix of jobs depends on that prefix alone, so a stored state can be extended instead of
decoding again from the first job. This script measures the saving on the two places where the solver evaluates many
sequences that share a prefix, on the best campaign schedule of each of the 48 instances of the ablation sample
(reference/ablation_sample_48.json):

  A. the table of segment costs c(h, j) of the repartitioning dynamic program (ipmtc_fast.exact_split): one decoding
     per starting position, extended job by job (as implemented), against one decoding from scratch per segment;
  B. one sweep of the within-machine neighborhood (relocation of blocks of one to three jobs and inversions, as in
     ipmtc_preo2.descend_sequence) with the Python decoder: continuation from the stored state of the unchanged
     prefix, against decoding every candidate in full;
  C. the same sweep made by the compiled kernel (ipmtc_kernel.c), which decodes every candidate in full and is
     what the campaign used for this neighborhood: one call of its descent on a sequence that is already a local
     optimum evaluates the whole neighborhood once.

Work is counted in job appends to a decoder state, which does not depend on the machine; times do. Every pair of
variants is checked to return the same costs. Output: results/ipmtc/opus5/ablation_44w_xeon/prefix_reuse.csv and a
summary by job count.

    python prefix_reuse_benchmark.py            # the 48 instances, about two minutes
    python prefix_reuse_benchmark.py --limit 6  # the first two instances of each job count
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
import time
from pathlib import Path
from typing import List, Sequence, Tuple

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import ablation_preo as A
import ipmtc_final_campaign as CF
from ipmtc_core import load_instance
from ipmtc_fast import GPCAState, prefix_costs, sequence_cost
from ipmtc_preo2 import cost_from, get_kernel, prefix_states

OUT = A.OUT / "prefix_reuse.csv"


def best_schedule(meta: dict, stem: str) -> List[List[int]]:
    """Return the best campaign schedule of an instance over its ten runs."""
    best = None
    for run in range(1, 11):
        rec = A.campaign_record(meta, stem, run)
        if rec is not None and (best is None or int(rec["makespan"]) < int(best["makespan"])):
            best = rec
    if best is None:
        raise SystemExit(f"no campaign run of {stem} under results/ipmtc/opus5/full_44w_xeon")
    return [list(entry["jobs"]) for entry in best["machine_schedules"]]


def table_incremental(perm: Sequence[int], inst, span: int) -> Tuple[List[List[int]], int]:
    """Segment-cost table of the repartitioning built by extending one decoder state per start
    position; returns the table and the job appends.
    """
    table, appends = [], 0
    for start in range(len(perm)):
        horizon = min(span, len(perm) - start)
        table.append(prefix_costs(perm[start:start + horizon], inst)[1:])
        appends += horizon
    return table, appends


def table_from_scratch(perm: Sequence[int], inst, span: int) -> Tuple[List[List[int]], int]:
    """Segment-cost table built by decoding every segment from the empty state; returns the table and
    the job appends.
    """
    table, appends = [], 0
    for start in range(len(perm)):
        horizon = min(span, len(perm) - start)
        row = []
        for k in range(1, horizon + 1):
            row.append(sequence_cost(perm[start:start + k], inst))
            appends += k
        table.append(row)
    return table, appends


def neighborhood(seq: Sequence[int], max_block: int = 3) -> List[Tuple[int, List[int]]]:
    """(first changed position, candidate sequence) for every relocation of a block of 1..max_block jobs and every
    inversion of a segment, the moves of descend_sequence."""
    n, out = len(seq), []
    for size in range(1, min(max_block, n - 1) + 1):
        for i in range(0, n - size + 1):
            block, rest = list(seq[i:i + size]), list(seq[:i]) + list(seq[i + size:])
            for k in range(0, len(rest) + 1):
                if k != i:
                    out.append((min(i, k), rest[:k] + block + rest[k:]))
    for i in range(0, n - 1):
        for k in range(i + 1, n):
            out.append((i, list(seq[:i]) + list(seq[i:k + 1][::-1]) + list(seq[k + 1:])))
    return out


def main(argv=None) -> int:
    """Measure job appends and time of both tables and of one neighborhood scan, with and without
    reuse, and write the CSV.
    """
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=0, help="instances to measure, taken evenly from the three job counts")
    a = ap.parse_args(argv)
    meta = CF.inventory()
    names = A.stems()
    if a.limit:
        per = max(1, a.limit // 3)
        names = [s for n in (50, 100, 200) for s in [x for x in names if meta[x][1] == n][:per]]
    rows = []
    for stem in names:
        path, n, m, l, C = meta[stem]
        inst = load_instance(path)
        seqs = best_schedule(meta, stem)
        perm = [j for s in seqs for j in s]
        span = int(3 * inst.jobs / inst.machines)

        t0 = time.perf_counter(); inc, a_inc = table_incremental(perm, inst, span); t_inc = time.perf_counter() - t0
        t0 = time.perf_counter(); scr, a_scr = table_from_scratch(perm, inst, span); t_scr = time.perf_counter() - t0
        if inc != scr:
            raise SystemExit(f"{stem}: the two segment-cost tables differ")

        cands = [(seq, neighborhood(seq)) for seq in seqs if len(seq) >= 3]
        total = sum(len(c) for _, c in cands)
        t0 = time.perf_counter(); full_costs, b_full = [], 0
        for seq, moves in cands:
            for _, cand in moves:
                full_costs.append(sequence_cost(cand, inst)); b_full += len(cand)
        t_full = time.perf_counter() - t0
        t0 = time.perf_counter(); pre_costs, b_pre = [], 0
        for seq, moves in cands:
            states = prefix_states(seq, inst); b_pre += len(seq)
            for t, cand in moves:
                pre_costs.append(cost_from(states, t, cand[t:])); b_pre += len(cand) - t
        t_pre = time.perf_counter() - t0
        if pre_costs != full_costs:
            raise SystemExit(f"{stem}: continuation from stored states and full decoding disagree")
        kernel = get_kernel(inst)
        t_ker = float("nan")
        if kernel is not None:
            for seq, _ in cands:
                if kernel.cost(seq) != sequence_cost(seq, inst):
                    raise SystemExit(f"{stem}: compiled kernel and Python decoder disagree")
            optima = [kernel.descend(seq)[0] for seq, _ in cands]
            t_ker = float("inf")
            for _ in range(5):
                t0 = time.perf_counter()
                for local in optima:
                    kernel.descend(local)
                t_ker = min(t_ker, time.perf_counter() - t0)
        rows.append(dict(
            instance=stem, n=n, m=m, l=l, C=C, max_segment=span,
            table_appends_incremental=a_inc, table_appends_scratch=a_scr, table_work_ratio=round(a_scr / a_inc, 2),
            table_seconds_incremental=round(t_inc, 4), table_seconds_scratch=round(t_scr, 4),
            table_time_ratio=round(t_scr / t_inc, 2),
            neighborhood_candidates=total, neighborhood_appends_prefix=b_pre, neighborhood_appends_full=b_full,
            neighborhood_work_ratio=round(b_full / b_pre, 3),
            neighborhood_seconds_prefix=round(t_pre, 4), neighborhood_seconds_full=round(t_full, 4),
            neighborhood_time_ratio=round(t_full / t_pre, 3),
            kernel_seconds_full=round(t_ker, 5) if kernel is not None else "",
            kernel_speedup_over_python_prefix=round(t_pre / t_ker, 1) if kernel is not None else "",
            machine=A.machine()))
        print(f"  {stem[:44]:44s} n={n:3d} m={m:2d}  table x{a_scr / a_inc:6.1f} work, x{t_scr / t_inc:6.1f} time | "
              f"neighborhood x{b_full / b_pre:5.2f} work, x{t_full / t_pre:5.2f} time | "
              f"kernel x{(t_pre / t_ker) if kernel is not None else float('nan'):6.1f} over Python with prefixes", flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader(); writer.writerows(rows)
    print(f"\n  {'jobs':>5s} {'inst':>5s} {'table: work':>12s} {'time':>8s} {'neighborhood: work':>19s} {'time':>8s} {'kernel/prefix':>14s}")
    for label, block in [(str(n), [r for r in rows if r["n"] == n]) for n in (50, 100, 200)] + [("all", rows)]:
        if not block:
            continue
        g = lambda key: statistics.geometric_mean(float(r[key]) for r in block)
        ker = [float(r["kernel_speedup_over_python_prefix"]) for r in block if r["kernel_speedup_over_python_prefix"] != ""]
        print(f"  {label:>5s} {len(block):5d} {g('table_work_ratio'):12.1f} {g('table_time_ratio'):8.1f} "
              f"{g('neighborhood_work_ratio'):19.2f} {g('neighborhood_time_ratio'):8.2f} "
              f"{(statistics.geometric_mean(ker) if ker else float('nan')):14.1f}")
    print("  ratios: without reuse over with reuse (geometric mean over instances); work in job appends, time in seconds")
    print("  on this machine; kernel/prefix: Python with stored prefixes over the compiled kernel decoding in full.")
    print(f"  written: {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
