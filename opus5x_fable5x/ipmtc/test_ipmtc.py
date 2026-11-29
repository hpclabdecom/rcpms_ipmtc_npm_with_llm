"""Unit checks of the IPMTC evaluation, canonical forms and exact cuts on a synthetic instance."""

from __future__ import annotations

import random
import sys
from pathlib import Path

from ipmtc_core import (
    IPMTCInstance, canonicalize_sequences, evaluate_sequences, flatten,
    gpca_switches, machine_cost, optimal_contiguous_cuts, segment_cost_table,
)


def synthetic_instance() -> IPMTCInstance:
    """Return a six-job, two-machine instance small enough to check by hand."""
    job_tools = ((0, 1), (0, 1), (1, 2), (0,), (2,), (0, 2))
    signatures = tuple(sum(1 << tool for tool in tools) for tools in job_tools)
    return IPMTCInstance(
        path="synthetic", machines=2, jobs=6, tools=3, capacity=2,
        change_cost=5, processing=(3, 11, 2, 7, 5, 13),
        job_tools=job_tools, signatures=signatures,
    )


def run() -> None:
    """Check GPCA costs, invariance under exchange of identical jobs and the optimality of the exact
    cuts against enumeration.
    """
    inst = synthetic_instance()
    sequences = [[0, 2, 1], [3, 4, 5]]

    swapped = [[1, 2, 0], [3, 4, 5]]
    assert evaluate_sequences(sequences, inst) == evaluate_sequences(swapped, inst)

    assert evaluate_sequences(sequences, inst) == evaluate_sequences(sequences[::-1], inst)
    reversed_machine = [list(reversed(sequences[0])), sequences[1]]
    assert evaluate_sequences(sequences, inst) == evaluate_sequences(reversed_machine, inst)
    canonical = canonicalize_sequences(sequences, inst)
    assert evaluate_sequences(canonical, inst) == evaluate_sequences(sequences, inst)

    permutation = [0, 2, 1, 3, 4, 5]
    table = segment_cost_table(permutation, inst)
    for start in range(inst.jobs):
        for end in range(start + 1, inst.jobs + 1):
            assert table[start][end] == machine_cost(permutation[start:end], inst)

    optimum, decoded = optimal_contiguous_cuts(permutation, inst)
    brute = min(max(machine_cost(permutation[:cut], inst),
                    machine_cost(permutation[cut:], inst))
                for cut in range(1, inst.jobs))
    assert optimum == brute == evaluate_sequences(decoded, inst)

    rng = random.Random(20260801)
    for _ in range(100):
        rng.shuffle(permutation)
        table = segment_cost_table(permutation, inst)
        start = rng.randrange(inst.jobs)
        end = rng.randrange(start + 1, inst.jobs + 1)
        assert table[start][end] == machine_cost(permutation[start:end], inst)
        assert gpca_switches(permutation, inst) == gpca_switches(permutation[::-1], inst)


if __name__ == "__main__":
    run()
    print("IPMTC property tests: OK")
