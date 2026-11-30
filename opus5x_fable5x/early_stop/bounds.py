"""Lower bounds passed as targets to the solvers with stopping criteria.

A run that reaches the lower bound of its instance holds an optimal schedule, so
continuing the search cannot improve it.

* RCPMS (makespan): L_struct = min(C0, L1) of the paper (rcpms_aggregate.structural_values).
  When an instance uses fewer molds than machines, C0 is undefined and the bound is the
  larger of the largest mold workload (a mold exists in one copy) and the average load.
* IPMTC (makespan): ipmtc_core.processing_lower_bound (largest job, average load and
  pigeonhole bounds over processing times).
* SSP-NPM, total flow time: the optimum of the problem without tool switches, which is
  a linear assignment of jobs to (machine, position from the end) slots with cost
  p_kj * r (the TFT bound of the exact method at the root of its search tree).
* SSP-NPM, makespan: the larger of the largest per-job minimum processing time and
  the average of these minima over the machines. Tool switches only add time, so both
  values bound the makespan from below.

Only machines whose magazine can hold the tools of a job are considered for that job.
"""
from __future__ import annotations

import math
from typing import Optional


def rcpms_bound(path: str) -> int:
    """Return the structural lower bound of an RCPMS instance."""
    from rcpms_core import load_instance
    from rcpms_aggregate import structural_values, mould_workloads
    inst = load_instance(path)
    try:
        return int(structural_values(inst)[2])
    except ValueError:
        workloads = mould_workloads(inst)
        return max(max(workloads), math.ceil(sum(workloads) / int(inst["m"])))


def ipmtc_bound(path: str) -> int:
    """Return the processing-time lower bound of an IPMTC instance."""
    from ipmtc_core import load_instance, processing_lower_bound
    return int(processing_lower_bound(load_instance(path)))


def _feasible_machines(inst, j: int):
    """Machines whose magazine can hold all the tools of job j."""
    return [k for k in range(inst["m"]) if len(inst["tools"][j]) <= inst["cap"][k]]


def npm_bound(path: str, obj: str) -> Optional[int]:
    """Return a lower bound of an SSP-NPM instance for makespan ("fmax") or total flow time ("tft")."""
    from fable_eval import parse
    inst = parse(path)
    n, m, proc = inst["j"], inst["m"], inst["proc"]
    mins = [min(proc[k][j] for k in _feasible_machines(inst, j)) for j in range(n)]
    if obj == "fmax":
        return max(max(mins), math.ceil(sum(mins) / m))
    if obj == "tft":
        import numpy as np
        from scipy.optimize import linear_sum_assignment
        big = 10 ** 9
        cost = np.full((n, m * n), big, dtype=np.int64)
        for j in range(n):
            for k in _feasible_machines(inst, j):
                cost[j, k * n:(k + 1) * n] = proc[k][j] * np.arange(1, n + 1)
        rows, cols = linear_sum_assignment(cost)
        return int(cost[rows, cols].sum())
    return None
