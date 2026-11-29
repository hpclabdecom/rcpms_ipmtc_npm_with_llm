"""Incremental GPCA decoder states and the exact segment repartitioning of PR-EO v2.

GPCAState stores the complete decoder state after a prefix of jobs (last use of each
tool, position occupancies, last full position, pipe and requirement counts).
Appending a job updates the state deterministically, so a state can be copied and
continued with a different suffix and returns exactly the cost of decoding the new
sequence from scratch (the prefix determinacy proposition of the paper).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from ipmtc_core import IPMTCInstance

_popcount = int.bit_count if hasattr(int, "bit_count") else lambda x: bin(x).count("1")


class GPCAState:
    """Complete GPCA decoder state after a prefix of jobs on one machine."""
    __slots__ = ("inst", "capacity", "last_seen", "sizes", "last_full",
                 "pipes", "requirements", "processing", "jobs")

    def __init__(self, inst: IPMTCInstance) -> None:
        """Create the empty state of a machine."""
        self.inst = inst
        self.capacity = inst.capacity
        self.last_seen = [-1] * inst.tools
        self.sizes: List[int] = []
        self.last_full = 0
        self.pipes = 0
        self.requirements = 0
        self.processing = 0
        self.jobs = 0

    def copy(self) -> "GPCAState":
        """Return an independent copy of the state."""
        clone = GPCAState.__new__(GPCAState)
        clone.inst = self.inst
        clone.capacity = self.capacity
        clone.last_seen = self.last_seen[:]
        clone.sizes = self.sizes[:]
        clone.last_full = self.last_full
        clone.pipes = self.pipes
        clone.requirements = self.requirements
        clone.processing = self.processing
        clone.jobs = self.jobs
        return clone

    def append(self, job: int) -> None:
        """Append a job to the prefix and update the pipes, occupancies and counts."""
        inst = self.inst
        required = inst.job_tools[job]
        pos = self.jobs
        self.processing += inst.processing[job]
        self.requirements += len(required)
        sizes = self.sizes
        sizes.append(len(required))
        last_seen = self.last_seen
        if pos:
            capacity = self.capacity
            last_full = self.last_full
            pipes = self.pipes
            for tool in required:
                seen = last_seen[tool]
                if last_full <= seen:
                    pipes += 1
                    for middle in range(seen + 1, pos):
                        sizes[middle] += 1
                        if sizes[middle] == capacity:
                            last_full = middle
                last_seen[tool] = pos
            if sizes[pos] == capacity:
                last_full = pos
            self.last_full = last_full
            self.pipes = pipes
        else:
            for tool in required:
                last_seen[tool] = 0
            if sizes[0] == self.capacity:
                self.last_full = 0
        self.jobs = pos + 1

    @property
    def switches(self) -> int:
        """Minimum number of tool insertions of the current prefix."""
        value = self.requirements - self.capacity - self.pipes
        return value if value > 0 else 0

    @property
    def completion(self) -> int:
        """Completion time of the current prefix: processing plus change time times insertions."""
        return self.processing + self.inst.change_cost * self.switches


def sequence_cost(sequence: Sequence[int], inst: IPMTCInstance) -> int:
    """Return the completion time of a job sequence by decoding it from the empty state."""
    if not sequence:
        return 0
    state = GPCAState(inst)
    for job in sequence:
        state.append(job)
    return state.completion


def prefix_costs(sequence: Sequence[int], inst: IPMTCInstance,
                 limit: Optional[int] = None) -> List[int]:
    """Return the completion time of every prefix of a sequence up to an optional limit."""
    state = GPCAState(inst)
    horizon = len(sequence) if limit is None else min(limit, len(sequence))
    out = [0] * (horizon + 1)
    for k in range(horizon):
        state.append(sequence[k])
        out[k + 1] = state.completion
    return out


def exact_split(permutation: Sequence[int], inst: IPMTCInstance,
                max_segment: Optional[int] = None
                ) -> Tuple[int, List[List[int]]]:
    """Cut a fixed permutation into machine segments of at most max_segment jobs minimizing the
    makespan (the repartitioning recurrence of the paper); segment costs are tabulated
    incrementally.
    """
    n = len(permutation)
    m = inst.machines
    if n < m:
        raise ValueError("fewer jobs than machines")
    span = n if max_segment is None else max(1, min(n, max_segment))
    cost: List[List[int]] = []
    for start in range(n):
        horizon = min(span, n - start)
        cost.append(prefix_costs(permutation[start:start + horizon], inst)[1:])

    infinity = float("inf")
    previous = [infinity] * (n + 1)
    previous[0] = 0.0
    choice: List[List[int]] = []
    for k in range(1, m + 1):
        current = [infinity] * (n + 1)
        back = [-1] * (n + 1)
        for j in range(k, n - (m - k) + 1):
            best = infinity
            best_h = -1
            low = max(k - 1, j - span)
            for h in range(j - 1, low - 1, -1):
                head = previous[h]
                if head == infinity:
                    continue
                segment = cost[h][j - h - 1]
                value = head if head > segment else segment
                if value < best:
                    best = value
                    best_h = h
                    if best == segment and head <= segment:
                        pass
            current[j] = best
            back[j] = best_h
        choice.append(back)
        previous = current

    if previous[n] == infinity:
        raise ValueError("no feasible split under the segment-length cap")

    cuts: List[int] = []
    j = n
    for k in range(m, 0, -1):
        h = choice[k - 1][j]
        cuts.append(h)
        j = h
    cuts.reverse()
    bounds = cuts + [n]
    segments = [list(permutation[bounds[i]:bounds[i + 1]]) for i in range(m)]
    return int(previous[n]), segments


@dataclass(frozen=True)
class ToolGeometry:
    """Precomputed tool relations between jobs: tools a job adds to another, overlaps and candidate
    neighbours.
    """
    added: Tuple[Tuple[int, ...], ...]
    overlap: Tuple[Tuple[int, ...], ...]
    neighbours: Tuple[Tuple[int, ...], ...]


def build_geometry(inst: IPMTCInstance, candidate_list: int = 24) -> ToolGeometry:
    """Precompute, for every job, the tool overlap with the other jobs and its nearest neighbours by
    overlap.
    """
    n = inst.jobs
    signatures = inst.signatures
    sizes = [len(t) for t in inst.job_tools]
    added: List[Tuple[int, ...]] = []
    overlap: List[Tuple[int, ...]] = []
    for a in range(n):
        sig_a = signatures[a]
        row_overlap = [_popcount(sig_a & signatures[b]) for b in range(n)]
        row_added = [sizes[b] - row_overlap[b] for b in range(n)]
        added.append(tuple(row_added))
        overlap.append(tuple(row_overlap))
    neighbours: List[Tuple[int, ...]] = []
    width = min(candidate_list, n - 1)
    for a in range(n):
        row = added[a]
        order = sorted((b for b in range(n) if b != a),
                       key=lambda b: (row[b], -overlap[a][b], b))
        neighbours.append(tuple(order[:width]))
    return ToolGeometry(tuple(added), tuple(overlap), tuple(neighbours))


def distinct_tool_floor(jobs: Sequence[int], inst: IPMTCInstance) -> int:
    """Lower bound on the insertions of a set of jobs: distinct tools required minus the capacity.
    """
    union = 0
    for job in jobs:
        union |= inst.signatures[job]
    return max(0, _popcount(union) - inst.capacity)


def machine_floor(jobs: Sequence[int], inst: IPMTCInstance) -> int:
    """Lower bound on the completion time of a machine processing a set of jobs."""
    processing = sum(inst.processing[j] for j in jobs)
    return processing + inst.change_cost * distinct_tool_floor(jobs, inst)
