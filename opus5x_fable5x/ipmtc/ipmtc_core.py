"""IPMTC instance reader, GPCA evaluation and exact building blocks.

A schedule assigns each machine a job sequence; the cost of a machine is its total
processing time plus the tool-change time multiplied by the minimum number of tool
insertions of its sequence, computed by GPCA (Greedy Pipe Construction Algorithm).
The makespan is the largest machine cost. The module also provides the conversion
to the PT representation (permutation and cut vectors), the exact dynamic program
that cuts a fixed permutation into machine segments, and a processing lower bound.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
from typing import Iterable, List, Sequence, Tuple


@dataclass(frozen=True)
class IPMTCInstance:
    """IPMTC instance: machines, jobs, tools, magazine capacity, tool-change time, job tools,
    processing times and tool bit signatures.
    """
    path: str
    machines: int
    jobs: int
    tools: int
    capacity: int
    change_cost: int
    processing: Tuple[int, ...]
    job_tools: Tuple[Tuple[int, ...], ...]
    signatures: Tuple[int, ...]


def load_instance(path: str | Path) -> IPMTCInstance:
    """Read an IPMTC instance file (PT format) into an IPMTCInstance."""
    source = Path(path)
    lines = [line.strip() for line in source.read_text(encoding="utf-8").splitlines()
             if line.strip()]
    if len(lines) < 3:
        raise ValueError(f"incomplete IPMTC instance: {source}")
    machines, jobs, tools, capacity = map(int, lines[0].split())
    change_cost = int(lines[1])
    processing = tuple(map(int, lines[2].split()))
    if len(processing) != jobs:
        raise ValueError(f"expected {jobs} processing times, found {len(processing)}")
    matrix = [tuple(map(int, line.split())) for line in lines[3:]]
    if len(matrix) != tools:
        raise ValueError(f"expected {tools} tool rows, found {len(matrix)}")
    if any(len(row) != jobs for row in matrix):
        raise ValueError("tool--job matrix has an invalid row length")
    if any(value not in (0, 1) for row in matrix for value in row):
        raise ValueError("tool--job matrix must be binary")

    per_job: List[List[int]] = [[] for _ in range(jobs)]
    signatures = [0] * jobs
    for tool, row in enumerate(matrix):
        bit = 1 << tool
        for job, required in enumerate(row):
            if required:
                per_job[job].append(tool)
                signatures[job] |= bit
    if any(len(required) > capacity for required in per_job):
        raise ValueError("a job requires more tools than magazine capacity")

    return IPMTCInstance(
        path=str(source.resolve()), machines=machines, jobs=jobs, tools=tools,
        capacity=capacity, change_cost=change_cost, processing=processing,
        job_tools=tuple(tuple(x) for x in per_job),
        signatures=tuple(signatures),
    )


def gpca_switches(sequence: Sequence[int], inst: IPMTCInstance) -> int:
    """Return the minimum number of tool insertions of a job sequence under the magazine capacity
    (GPCA).
    """
    if not sequence:
        return 0
    last_seen = [-1] * inst.tools
    first_tools = inst.job_tools[sequence[0]]
    for tool in first_tools:
        last_seen[tool] = 0
    magazine_sizes = [len(first_tools)]
    last_full = 0
    pipes = 0
    requirement_count = len(first_tools)

    for pos, job in enumerate(sequence[1:], start=1):
        required = inst.job_tools[job]
        requirement_count += len(required)
        magazine_sizes.append(len(required))
        for tool in required:
            if last_full <= last_seen[tool]:
                pipes += 1
                for middle in range(last_seen[tool] + 1, pos):
                    magazine_sizes[middle] += 1
                    if magazine_sizes[middle] == inst.capacity:
                        last_full = middle
            last_seen[tool] = pos
        if magazine_sizes[pos] == inst.capacity:
            last_full = pos

    return max(0, requirement_count - inst.capacity - pipes)


def machine_cost(sequence: Sequence[int], inst: IPMTCInstance) -> int:
    """Return processing time plus change time times insertions of one machine sequence."""
    if not sequence:
        return 0
    processing = sum(inst.processing[job] for job in sequence)
    return processing + inst.change_cost * gpca_switches(sequence, inst)


def evaluate_sequences(sequences: Sequence[Sequence[int]],
                       inst: IPMTCInstance) -> int:
    """Validate a schedule and return its makespan."""
    validate_sequences(sequences, inst)
    return max((machine_cost(sequence, inst) for sequence in sequences), default=0)


def validate_sequences(sequences: Sequence[Sequence[int]],
                       inst: IPMTCInstance, *, require_nonempty: bool = True) -> None:
    """Check that the sequences form a partition of the jobs over the machines, optionally with no
    empty machine.
    """
    if len(sequences) != inst.machines:
        raise ValueError(f"expected {inst.machines} machine sequences")
    if require_nonempty and any(not sequence for sequence in sequences):
        raise ValueError("the reference representation requires non-empty segments")
    flat = [job for sequence in sequences for job in sequence]
    if len(flat) != inst.jobs or sorted(flat) != list(range(inst.jobs)):
        raise ValueError("solution must contain every job exactly once")


def flatten(sequences: Sequence[Sequence[int]], inst: IPMTCInstance
            ) -> Tuple[List[int], List[int], List[int]]:
    """Convert machine sequences into the PT representation (permutation, cut start, cut end)."""
    validate_sequences(sequences, inst)
    permutation: List[int] = []
    cut_start: List[int] = []
    cut_end: List[int] = []
    for sequence in sequences:
        cut_start.append(len(permutation))
        permutation.extend(sequence)
        cut_end.append(len(permutation))
    return permutation, cut_start, cut_end


def unflatten(permutation: Sequence[int], cut_start: Sequence[int],
              cut_end: Sequence[int], inst: IPMTCInstance) -> List[List[int]]:
    """Convert the PT representation back into machine sequences."""
    if len(cut_start) != inst.machines or len(cut_end) != inst.machines:
        raise ValueError("invalid number of cuts")
    sequences = [list(permutation[a:b]) for a, b in zip(cut_start, cut_end)]
    validate_sequences(sequences, inst)
    return sequences


def canonicalize_sequences(sequences: Sequence[Sequence[int]],
                           inst: IPMTCInstance) -> List[List[int]]:
    """Return a canonical form of a schedule in which jobs with identical tool sets are relabeled in a
    fixed order.
    """
    def normalize_identities(original: Sequence[int]) -> List[int]:
        """Relabel the jobs of one sequence so that jobs with the same tool set appear in increasing
        index order.
        """
        sequence = list(original)
        by_signature: dict[int, List[int]] = defaultdict(list)
        for job in sequence:
            by_signature[inst.signatures[job]].append(job)
        for jobs in by_signature.values():
            jobs.sort()
        next_index = defaultdict(int)
        for pos, job in enumerate(sequence):
            signature = inst.signatures[job]
            sequence[pos] = by_signature[signature][next_index[signature]]
            next_index[signature] += 1
        return sequence

    normalized: List[List[int]] = []
    for original in sequences:
        forward = normalize_identities(original)
        reverse = normalize_identities(list(reversed(original)))
        key = lambda seq: tuple((inst.signatures[job], job) for job in seq)
        normalized.append(min((forward, reverse), key=key))
    normalized.sort(key=lambda seq: tuple((inst.signatures[j], j) for j in seq))
    return normalized


def exact_orbit_size(sequences: Sequence[Sequence[int]],
                     inst: IPMTCInstance) -> int:
    """Count the schedules equivalent to this one under exchanges of identical jobs and identical
    machines.
    """
    within = 1
    canonical_machine_keys = []
    for sequence in sequences:
        counts = Counter(inst.signatures[job] for job in sequence)
        for count in counts.values():
            within *= math.factorial(count)
        signature_trace = tuple(inst.signatures[job] for job in sequence)
        if len(sequence) > 1 and signature_trace != signature_trace[::-1]:
            within *= 2
        canonical_machine_keys.append(tuple(inst.signatures[job]
                                            for job in sequence))
    machine_multiplicity = Counter(canonical_machine_keys)
    machine_orbit = math.factorial(len(sequences))
    for count in machine_multiplicity.values():
        machine_orbit //= math.factorial(count)
    return within * machine_orbit


def cut_search_space_size(inst: IPMTCInstance) -> int:
    """Return the number of ways to cut a permutation into the machine segments."""
    return math.comb(inst.jobs - 1, inst.machines - 1)


def segment_cost_table(permutation: Sequence[int], inst: IPMTCInstance
                       ) -> List[List[int]]:
    """Return the cost of every contiguous segment of a permutation, decoding each segment
    incrementally from its start.
    """
    if len(permutation) != inst.jobs or sorted(permutation) != list(range(inst.jobs)):
        raise ValueError("permutation must contain every job exactly once")
    n = len(permutation)
    table = [[0] * (n + 1) for _ in range(n)]
    for start in range(n):
        last_seen = [-1] * inst.tools
        magazine_sizes: List[int] = []
        last_full = 0
        pipes = 0
        requirement_count = 0
        processing = 0
        for rel, job in enumerate(permutation[start:]):
            required = inst.job_tools[job]
            processing += inst.processing[job]
            requirement_count += len(required)
            magazine_sizes.append(len(required))
            if rel == 0:
                for tool in required:
                    last_seen[tool] = 0
            else:
                for tool in required:
                    if last_full <= last_seen[tool]:
                        pipes += 1
                        for middle in range(last_seen[tool] + 1, rel):
                            magazine_sizes[middle] += 1
                            if magazine_sizes[middle] == inst.capacity:
                                last_full = middle
                    last_seen[tool] = rel
                if magazine_sizes[rel] == inst.capacity:
                    last_full = rel
            switches = max(0, requirement_count - inst.capacity - pipes)
            table[start][start + rel + 1] = processing + inst.change_cost * switches
    return table


def optimal_contiguous_cuts(permutation: Sequence[int], inst: IPMTCInstance
                            ) -> Tuple[int, List[List[int]]]:
    """Return the least makespan over all cuts of a fixed permutation into non-empty machine segments
    (dynamic program) and the segments.
    """
    n, m = inst.jobs, inst.machines
    if m > n:
        raise ValueError("non-empty reference segments require machines <= jobs")
    costs = segment_cost_table(permutation, inst)
    infinity = 10 ** 30
    dp = [[infinity] * (n + 1) for _ in range(m + 1)]
    predecessor = [[-1] * (n + 1) for _ in range(m + 1)]
    dp[0][0] = 0
    for machines in range(1, m + 1):
        for end in range(machines, n + 1):
            best = infinity
            best_start = -1
            for start in range(machines - 1, end):
                value = max(dp[machines - 1][start], costs[start][end])
                if value < best:
                    best = value
                    best_start = start
            dp[machines][end] = best
            predecessor[machines][end] = best_start

    cuts = [n]
    end = n
    for machines in range(m, 0, -1):
        end = predecessor[machines][end]
        if end < 0:
            raise RuntimeError("cut dynamic program did not find a predecessor")
        cuts.append(end)
    cuts.reverse()
    sequences = [list(permutation[cuts[i]:cuts[i + 1]]) for i in range(m)]
    validate_sequences(sequences, inst)
    return dp[m][n], sequences


def processing_lower_bound(inst: IPMTCInstance) -> int:
    """Lower bound on the makespan from processing times only (largest job, average load and pigeonhole
    bounds).
    """
    ordered = sorted(inst.processing, reverse=True)
    bounds = [ordered[0], math.ceil(sum(ordered) / inst.machines)]
    q = 1
    while q * inst.machines < inst.jobs:
        prefix_end = q * inst.machines + 1
        prefix = ordered[:prefix_end]
        bounds.append(sum(prefix[-(q + 1):]))
        q += 1
    return max(bounds)


def solution_record(sequences: Sequence[Sequence[int]], inst: IPMTCInstance,
                    *, runtime: float = 0.0, seed: int = 0,
                    evaluations: int = 0) -> dict:
    """Build the JSON record of a schedule with per-machine sequences, insertions and costs."""
    validate_sequences(sequences, inst)
    details = []
    for machine, sequence in enumerate(sequences):
        switches = gpca_switches(sequence, inst)
        processing = sum(inst.processing[job] for job in sequence)
        details.append({
            "machine": machine,
            "jobs": list(sequence),
            "processing": processing,
            "switches": switches,
            "completion": processing + inst.change_cost * switches,
        })
    return {
        "format": "ipmtc-solution-v1",
        "instance": inst.path,
        "machines": inst.machines,
        "jobs": inst.jobs,
        "makespan": max(item["completion"] for item in details),
        "processing_lower_bound": processing_lower_bound(inst),
        "runtime_seconds": runtime,
        "seed": seed,
        "evaluations": evaluations,
        "machine_schedules": details,
    }


def write_solution(path: str | Path, sequences: Sequence[Sequence[int]],
                   inst: IPMTCInstance, **metadata: object) -> None:
    """Write the JSON record of a schedule to a file."""
    record = solution_record(sequences, inst, **metadata)
    Path(path).write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def write_oracle_input(path: str | Path, sequences: Sequence[Sequence[int]],
                       inst: IPMTCInstance) -> None:
    """Write a schedule in the three-line input format of the PT evaluator (harness2)."""
    permutation, cut_start, cut_end = flatten(sequences, inst)
    text = "\n".join(
        " ".join(map(str, values)) for values in (permutation, cut_start, cut_end)
    ) + "\n"
    Path(path).write_text(text, encoding="utf-8")
