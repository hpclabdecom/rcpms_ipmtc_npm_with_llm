"""PR-EO v2: cooperative extremal optimization with incremental GPCA evaluation for IPMTC.

One worker of the cooperative solver. Initial solutions come from three
constructions: regret insertion, a tool-overlap path cover and the exact cut of a
tool-overlap tour into machine segments. The search alternates within-machine
descent (compiled kernel when available), migration and reassignment of jobs from
the critical machine, an exact repartitioning of the current permutation every
resplit_period kicks, and extremal-optimization kicks that select the perturbed
machine by completion-time rank (exponent tau). After stall_restart non-improving
rounds a UCB1 bandit selects the restart source among the incumbent, the shared pool
and the combined solver.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from ipmtc_core import IPMTCInstance, load_instance, gpca_switches
from ipmtc_fast import (GPCAState, build_geometry, exact_split, machine_floor,
                        sequence_cost)

try:
    import ipmtc_ckernel as _kernel_module
except Exception:
    _kernel_module = None

_KERNELS: Dict[str, object] = {}
_KERNEL_CHECKED: Dict[str, bool] = {}


def get_kernel(inst: IPMTCInstance):
    """Return the compiled kernel for an instance after a one-time self-test, or None if it is
    unavailable.
    """
    if _kernel_module is None or not getattr(_kernel_module, "AVAILABLE", False):
        return None
    key = inst.path
    if key not in _KERNEL_CHECKED:
        try:
            _KERNEL_CHECKED[key] = _kernel_module.selftest(inst, trials=120)
            if _KERNEL_CHECKED[key]:
                _KERNELS[key] = _kernel_module.Kernel(inst)
        except Exception:
            _KERNEL_CHECKED[key] = False
    return _KERNELS.get(key) if _KERNEL_CHECKED.get(key) else None

ARMS = ("regret", "cover", "tour", "incumbent", "pool")

DEFAULTS = {
    "stall_restart": 40,
    "tau": 1.4,
    "seed_box": 0.04,
    "round_box": 0.015,
    "resplit_period": 6,
    "regret_noise": 0.35,
    "bandit_c": 1.4142135623730951,
}

PRIOR_STRENGTH = 3.0


class Bandit:
    """UCB1 bandit over the restart sources."""
    __slots__ = ("counts", "rewards", "c")

    def __init__(self, c: float = 1.4142135623730951,
                 prior: Optional[Dict[str, Sequence[float]]] = None) -> None:
        """Initialize counts and rewards, optionally from prior statistics."""
        self.counts = {a: 0 for a in ARMS}
        self.rewards = {a: 0.0 for a in ARMS}
        self.c = c
        if prior:
            mass = sum(max(0.0, float(prior.get(a, (0, 0))[0])) for a in ARMS)
            if mass > 0:
                scale = PRIOR_STRENGTH / mass
                for arm in ARMS:
                    count, reward = prior.get(arm, (0, 0.0))
                    self.counts[arm] = max(1, round(float(count) * scale))
                    rate = (float(reward) / float(count)) if count else 0.0
                    self.rewards[arm] = self.counts[arm] * rate

    def select(self, rng: random.Random,
               available: Sequence[str] = ARMS) -> str:
        """Return an untried source, otherwise the source with the largest upper confidence bound.
        """
        untried = [a for a in available if self.counts[a] == 0]
        if untried:
            return rng.choice(untried)
        total = sum(self.counts[a] for a in available)
        log_total = math.log(max(2, total))
        return max(available, key=lambda a: (
            self.rewards[a] / self.counts[a]
            + self.c * math.sqrt(log_total / self.counts[a])))

    def update(self, arm: str, reward: float) -> None:
        """Record the reward obtained by a source."""
        self.counts[arm] += 1
        self.rewards[arm] += reward

    def snapshot(self) -> Dict[str, Tuple[int, float]]:
        """Return the counts and accumulated rewards of all sources."""
        return {a: (self.counts[a], self.rewards[a]) for a in ARMS}

    def absorb(self, other: Dict[str, Tuple[int, float]]) -> None:
        """Merge statistics shared by other workers."""
        for a, (n, r) in other.items():
            if a in self.counts:
                self.counts[a] = max(self.counts[a], n)
                self.rewards[a] = max(self.rewards[a], r)




@dataclass
class Stats:
    """Counters of decodes, restarts, kicks and repartitionings of a run."""
    decodes: int = 0
    restarts: int = 0
    kicks: int = 0
    resplits: int = 0
    accepted: int = 0


class Solution:
    """Schedule as machine sequences with their completion times."""
    __slots__ = ("inst", "seqs", "costs")

    def __init__(self, inst: IPMTCInstance, seqs: Sequence[Sequence[int]],
                 costs: Optional[Sequence[int]] = None) -> None:
        """Create a solution, computing machine costs unless they are given."""
        self.inst = inst
        self.seqs = [list(s) for s in seqs]
        if costs is not None:
            self.costs = list(costs)
        else:
            kernel = get_kernel(inst)
            self.costs = [(kernel.cost(s) if kernel else sequence_cost(s, inst))
                          for s in self.seqs]

    def clone(self) -> "Solution":
        """Return an independent copy."""
        return Solution(self.inst, self.seqs, self.costs)

    @property
    def makespan(self) -> int:
        """Largest machine completion time."""
        return max(self.costs)

    @property
    def critical(self) -> int:
        """Index of a machine with the largest completion time."""
        return max(range(len(self.costs)), key=lambda i: (self.costs[i], i))

    def key(self) -> Tuple[int, ...]:
        """Completion times in decreasing order, used for lexicographic comparison on makespan
        plateaus.
        """
        return tuple(sorted(self.costs, reverse=True))

    def permutation(self) -> List[int]:
        """Concatenation of the machine sequences."""
        return [job for seq in self.seqs for job in seq]

    def valid(self) -> bool:
        """Tell whether every job appears once and no machine is empty."""
        jobs = self.permutation()
        return (len(jobs) == self.inst.jobs and len(set(jobs)) == self.inst.jobs
                and all(self.seqs))


def prefix_states(seq: Sequence[int], inst: IPMTCInstance) -> List[GPCAState]:
    """Return the decoder state after every prefix of a sequence."""
    state = GPCAState(inst)
    out = [state.copy()]
    for job in seq:
        state.append(job)
        out.append(state.copy())
    return out


def cost_from(states: List[GPCAState], t: int, tail: Sequence[int]) -> int:
    """Return the cost of a sequence that keeps the first t jobs and continues with tail, from the
    stored prefix state.
    """
    state = states[t].copy()
    for job in tail:
        state.append(job)
    return state.completion


class Builder:
    """Constructions of initial solutions."""
    def __init__(self, inst: IPMTCInstance, rng: random.Random) -> None:
        """Precompute tool geometry and job requirements for an instance."""
        self.inst = inst
        self.rng = rng
        self.geo = build_geometry(inst, candidate_list=24)
        self.req = [len(t) for t in inst.job_tools]
        self.rho = 0.90

    def weight(self, job: int) -> float:
        """Estimated machine load of a job: processing plus expected insertions."""
        inst = self.inst
        return inst.processing[job] + inst.change_cost * (1.0 - self.rho) * self.req[job]

    def seed_partition(self, greedy: float = 0.0) -> List[List[int]]:
        """Partition the jobs among the machines by noisy longest-processing-time on the estimated
        weights.
        """
        inst = self.inst
        m = inst.machines
        rng = self.rng
        order = sorted(range(inst.jobs), key=lambda j: -self.weight(j))
        if greedy:
            for idx in range(len(order) - 1):
                if rng.random() < greedy:
                    swap = min(len(order) - 1, idx + rng.randint(1, 4))
                    order[idx], order[swap] = order[swap], order[idx]
        loads = [0.0] * m
        profile = [0] * m
        counts = [0] * m
        sets: List[List[int]] = [[] for _ in range(m)]
        cap = math.ceil(inst.jobs / m) + 2
        scale = inst.change_cost * (1.0 - self.rho)
        for job in order:
            sig = inst.signatures[job]
            best_i, best_v = -1, float("inf")
            for i in range(m):
                if counts[i] >= cap:
                    continue
                misfit = bin(sig & ~profile[i]).count("1")
                value = loads[i] + scale * misfit
                if value < best_v:
                    best_v, best_i = value, i
            sets[best_i].append(job)
            loads[best_i] += self.weight(job)
            profile[best_i] |= sig
            counts[best_i] += 1
        return sets

    def order_machine(self, jobs: Sequence[int]) -> List[int]:
        """Order the jobs of one machine greedily by tool overlap with the previous job."""
        inst = self.inst
        remaining = list(jobs)
        if not remaining:
            return []
        remaining.sort(key=lambda j: (-self.req[j], -inst.processing[j]))
        seq = [remaining.pop(0)]
        window = inst.signatures[seq[0]]
        while remaining:
            best_j, best_v = None, None
            for job in remaining:
                sig = inst.signatures[job]
                gain = bin(window & sig).count("1") - 0.35 * self.req[job]
                if best_v is None or gain > best_v:
                    best_v, best_j = gain, job
            seq.append(best_j)
            remaining.remove(best_j)
            window = ((window | inst.signatures[best_j])
                      if len(seq) < 2 else
                      (inst.signatures[seq[-2]] | inst.signatures[best_j]))
        return seq

    def tour(self, noise: float = 0.0) -> List[int]:
        """Build a tour over all jobs by joining pairs of large tool overlap (greedy matching with
        degree and cycle checks).
        """
        inst = self.inst
        n = inst.jobs
        overlap = self.geo.overlap
        rng = self.rng
        edges: List[Tuple[float, int, int]] = []
        for a in range(n):
            for b in self.geo.neighbours[a]:
                if a < b:
                    jitter = noise * rng.random() if noise else 0.0
                    edges.append((-overlap[a][b] + jitter, a, b))
        edges.sort()
        degree = [0] * n
        parent = list(range(n))
        adjacency: List[List[int]] = [[] for _ in range(n)]

        def find(x: int) -> int:
            """Union-find root with path halving."""
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        used = 0
        for _, a, b in edges:
            if degree[a] >= 2 or degree[b] >= 2:
                continue
            ra, rb = find(a), find(b)
            if ra == rb:
                continue
            parent[ra] = rb
            degree[a] += 1
            degree[b] += 1
            adjacency[a].append(b)
            adjacency[b].append(a)
            used += 1
        while used < n - 1:
            open_ends = [i for i in range(n) if degree[i] < 2]
            best = None
            for a in open_ends:
                if degree[a] >= 2:
                    continue
                for b in open_ends:
                    if b == a or degree[b] >= 2 or find(a) == find(b):
                        continue
                    value = overlap[a][b]
                    if best is None or value > best[0]:
                        best = (value, a, b)
            if best is None:
                break
            _, a, b = best
            parent[find(a)] = find(b)
            degree[a] += 1
            degree[b] += 1
            adjacency[a].append(b)
            adjacency[b].append(a)
            used += 1
        start = next(i for i in range(n) if degree[i] <= 1)
        path = [start]
        previous, current = -1, start
        while len(path) < n:
            nxt = [x for x in adjacency[current] if x != previous]
            if not nxt:
                break
            path.append(nxt[0])
            previous, current = current, nxt[0]
        seen = set(path)
        path.extend(j for j in range(n) if j not in seen)
        return path

    def path_cover(self, noise: float = 0.0, slack: float = 0.70
                   ) -> List[List[int]]:
        """Cover the jobs by machine paths of large tool overlap under count and load caps."""
        inst = self.inst
        n, m = inst.jobs, inst.machines
        overlap = self.geo.overlap
        rng = self.rng
        weights = [self.weight(j) for j in range(n)]
        count_cap = max(2, int(slack * n / m) + 1)
        load_cap = slack * sum(weights) / m

        parent = list(range(n))
        degree = [0] * n
        size = [1] * n
        load = list(weights)
        adjacency: List[List[int]] = [[] for _ in range(n)]

        def find(x: int) -> int:
            """Union-find root with path halving."""
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        edges: List[Tuple[float, int, int]] = []
        for a in range(n):
            for b in self.geo.neighbours[a]:
                if a < b:
                    edges.append((-overlap[a][b] + (noise * rng.random()
                                                    if noise else 0.0), a, b))
        edges.sort()
        components = n
        for _, a, b in edges:
            if components <= m:
                break
            if degree[a] >= 2 or degree[b] >= 2:
                continue
            ra, rb = find(a), find(b)
            if ra == rb:
                continue
            if size[ra] + size[rb] > count_cap:
                continue
            if load[ra] + load[rb] > load_cap:
                continue
            parent[ra] = rb
            size[rb] += size[ra]
            load[rb] += load[ra]
            degree[a] += 1
            degree[b] += 1
            adjacency[a].append(b)
            adjacency[b].append(a)
            components -= 1
        groups: Dict[int, List[int]] = {}
        for job in range(n):
            groups.setdefault(find(job), []).append(job)
        fragments: List[List[int]] = []
        for members in groups.values():
            start = next((j for j in members if degree[j] <= 1), members[0])
            path = [start]
            previous, current = -1, start
            while True:
                nxt = [x for x in adjacency[current] if x != previous]
                if not nxt:
                    break
                path.append(nxt[0])
                previous, current = current, nxt[0]
            seen = set(path)
            path.extend(j for j in members if j not in seen)
            fragments.append(path)

        fragments.sort(key=lambda f: -sum(weights[j] for j in f))
        machines: List[List[List[int]]] = [[] for _ in range(m)]
        loads = [0.0] * m
        profile = [0] * m
        for fragment in fragments:
            signature = 0
            for job in fragment:
                signature |= inst.signatures[job]
            best_i, best_v = 0, None
            for i in range(m):
                fit = bin(signature & ~profile[i]).count("1")
                value = loads[i] + inst.change_cost * (1.0 - self.rho) * fit
                if best_v is None or value < best_v:
                    best_v, best_i = value, i
            machines[best_i].append(fragment)
            loads[best_i] += sum(weights[j] for j in fragment)
            profile[best_i] |= signature

        paths: List[List[int]] = []
        for parts in machines:
            if not parts:
                paths.append([])
                continue
            parts.sort(key=len, reverse=True)
            chain = list(parts[0])
            pool = parts[1:]
            while pool:
                tail = chain[-1]
                best_k, best_rev, best_v = 0, False, None
                for k, part in enumerate(pool):
                    for reverse in (False, True):
                        head = part[-1] if reverse else part[0]
                        value = overlap[tail][head]
                        if best_v is None or value > best_v:
                            best_v, best_k, best_rev = value, k, reverse
                part = pool.pop(best_k)
                chain.extend(reversed(part) if best_rev else part)
            paths.append(chain)
        for index, path in enumerate(paths):
            if path:
                continue
            donor = max(range(m), key=lambda i: len(paths[i]))
            paths[index] = [paths[donor].pop()]
        return paths

    def build_regret(self, k: int = 3, sample: int = 40,
                     noise: float = 0.0) -> Solution:
        """Build a schedule by regret insertion: insert next the job whose best and k-th best insertion
        costs differ most.
        """
        inst = self.inst
        kernel = get_kernel(inst)
        rng = self.rng
        m = inst.machines
        order = sorted(range(inst.jobs),
                       key=lambda j: -(inst.processing[j]
                                       + inst.change_cost * self.req[j]))
        seqs: List[List[int]] = [[order[i]] for i in range(m)]
        costs = [(kernel.cost(s) if kernel else sequence_cost(s, inst))
                 for s in seqs]
        remaining = set(order[m:])
        while remaining:
            pool = (remaining if len(remaining) <= sample
                    else set(rng.sample(sorted(remaining), sample)))
            best = None
            for job in pool:
                options = []
                for i in range(m):
                    if kernel is not None:
                        pos, value = kernel.best_insertion(seqs[i], job)
                    else:
                        pos, value = _best_insertion(seqs[i], job, inst)
                    options.append((value, i, pos))
                options.sort()
                regret = sum(options[t][0] - options[0][0]
                             for t in range(1, min(k, len(options))))
                score = regret - (noise * rng.random() * options[0][0]
                                  if noise else 0.0)
                if best is None or score > best[0]:
                    best = (score, job, options[0])
            _, job, (value, i, pos) = best
            seqs[i].insert(pos, job)
            costs[i] = value
            remaining.discard(job)
        return Solution(inst, seqs, costs)

    def build_from_cover(self, noise: float = 0.0) -> Solution:
        """Build a schedule from the tool-overlap path cover."""
        return Solution(self.inst, self.path_cover(noise))

    def build_from_tour(self, noise: float = 0.0) -> Solution:
        """Cut the tool-overlap tour into machine segments exactly."""
        inst = self.inst
        span = int(1.6 * inst.jobs / inst.machines)
        _, segments = exact_split(self.tour(noise), inst, max_segment=span)
        return Solution(inst, segments)

    def build(self, greedy: float = 0.0) -> Solution:
        """Build a schedule from a seed partition and greedy machine orders."""
        sets = self.seed_partition(greedy)
        seqs = [self.order_machine(s) for s in sets]
        seqs = [s for s in seqs if s]
        while len(seqs) < self.inst.machines:
            donor = max(range(len(seqs)), key=lambda i: len(seqs[i]))
            seqs.append([seqs[donor].pop()])
        return Solution(self.inst, seqs)

    def calibrate(self, solution: Solution) -> None:
        """Update the estimated fraction of tool requirements absorbed by pipes from a decoded
        solution.
        """
        inst = self.inst
        total_req = 0
        total_pipes = 0
        for seq in solution.seqs:
            state = GPCAState(inst)
            for job in seq:
                state.append(job)
            total_req += state.requirements
            total_pipes += state.pipes
        if total_req:
            self.rho = 0.5 * self.rho + 0.5 * (total_pipes / total_req)


def descend_sequence(seq: List[int], inst: IPMTCInstance, stats: Stats,
                     deadline: float, max_or_block: int = 3,
                     start_cost: Optional[int] = None) -> Tuple[List[int], int]:
    """Improve one machine sequence by relocations of blocks of one to three jobs and inversions until
    no move improves.
    """
    best = list(seq)
    kernel = get_kernel(inst)
    if kernel is not None:
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            return best, (start_cost if start_cost is not None
                          else kernel.cost(best))
        cap = int(max(2000.0, 1.8e5 * remaining))
        improved, value = kernel.descend(best, max_block=max_or_block,
                                         max_evals=cap)
        stats.decodes += cap // 4
        return improved, value
    best_cost = start_cost if start_cost is not None else sequence_cost(best, inst)
    n = len(best)
    if n < 3:
        return best, best_cost
    improving = True
    while improving and time.perf_counter() < deadline:
        improving = False
        states = prefix_states(best, inst)
        stats.decodes += n
        for size in range(1, min(max_or_block, n - 1) + 1):
            i = 0
            while i <= n - size:
                if time.perf_counter() > deadline:
                    return best, best_cost
                block = best[i:i + size]
                rest = best[:i] + best[i + size:]
                moved = False
                for k in range(0, len(rest) + 1):
                    if k == i:
                        continue
                    t = i if k > i else k
                    cost = cost_from(states, t, rest[t:k] + block + rest[k:])
                    stats.decodes += 1
                    if cost < best_cost:
                        best = rest[:k] + block + rest[k:]
                        best_cost = cost
                        states = prefix_states(best, inst)
                        stats.decodes += n
                        improving = moved = True
                        break
                i += 1
        i = 0
        while i < n - 1:
            if time.perf_counter() > deadline:
                return best, best_cost
            moved = False
            for k in range(i + 1, n):
                cost = cost_from(states, i, best[i:k + 1][::-1] + best[k + 1:])
                stats.decodes += 1
                if cost < best_cost:
                    best = best[:i] + best[i:k + 1][::-1] + best[k + 1:]
                    best_cost = cost
                    states = prefix_states(best, inst)
                    stats.decodes += n
                    improving = moved = True
                    break
            i += 1
    return best, best_cost


def intra_descent(solution: Solution, machine: int, stats: Stats,
                  deadline: float, max_or_block: int = 3) -> bool:
    """Apply descend_sequence to one machine of a solution and keep the result if it improves."""
    seq, cost = descend_sequence(solution.seqs[machine], solution.inst, stats,
                                 deadline, max_or_block,
                                 solution.costs[machine])
    if cost < solution.costs[machine]:
        solution.seqs[machine] = seq
        solution.costs[machine] = cost
        return True
    return False


def _best_insertion(seq: Sequence[int], job: int, inst: IPMTCInstance,
                    states: Optional[List[GPCAState]] = None
                    ) -> Tuple[int, int]:
    """Return the best position and cost of inserting a job into a sequence."""
    kernel = get_kernel(inst)
    if kernel is not None and states is None:
        return kernel.best_insertion(seq, job)
    if states is None:
        states = prefix_states(seq, inst)
    best_cost, best_pos = None, 0
    for k in range(len(seq) + 1):
        cost = cost_from(states, k, [job] + list(seq[k:]))
        if best_cost is None or cost < best_cost:
            best_cost, best_pos = cost, k
    return best_pos, int(best_cost)


def migrate(solution: Solution, stats: Stats, deadline: float,
            rng: random.Random, receivers: int = 3) -> bool:
    """Move one job from the critical machine to one of the least loaded machines when this lowers the
    makespan.
    """
    inst = solution.inst
    m = inst.machines
    src = solution.critical
    seq_src = solution.seqs[src]
    if len(seq_src) <= 1:
        return False
    base_key = solution.key()
    kernel = get_kernel(inst)
    src_states = None if kernel is not None else prefix_states(seq_src, inst)
    stats.decodes += len(seq_src)
    targets = sorted((i for i in range(m) if i != src),
                     key=lambda i: solution.costs[i])[:receivers]
    best = None
    best_key = base_key
    for i in range(len(seq_src)):
        if time.perf_counter() > deadline:
            break
        job = seq_src[i]
        src_cost = (kernel.cost(seq_src[:i] + seq_src[i + 1:]) if kernel
                    else cost_from(src_states, i, seq_src[i + 1:]))
        stats.decodes += 1
        if src_cost >= solution.costs[src]:
            continue
        for dst in targets:
            pos, dst_cost = _best_insertion(solution.seqs[dst], job, inst)
            stats.decodes += len(solution.seqs[dst]) + 1
            trial = list(solution.costs)
            trial[src] = src_cost
            trial[dst] = dst_cost
            trial_key = tuple(sorted(trial, reverse=True))
            if trial_key < best_key:
                best_key = trial_key
                best = (i, src_cost, dst, pos, dst_cost, job)
    if best is None:
        return False
    i, src_cost, dst, pos, dst_cost, job = best
    solution.seqs[src] = seq_src[:i] + seq_src[i + 1:]
    solution.costs[src] = src_cost
    solution.seqs[dst] = (solution.seqs[dst][:pos] + [job]
                          + solution.seqs[dst][pos:])
    solution.costs[dst] = dst_cost
    stats.accepted += 1
    intra_descent(solution, dst, stats, deadline)
    intra_descent(solution, src, stats, deadline)
    return True


def reassign(solution: Solution, stats: Stats, deadline: float,
             rng: random.Random, candidates: int = 6,
             descent_share: float = 0.25) -> bool:
    """Exchange jobs between the critical machine and other machines, with a short descent on the
    changed machines.
    """
    inst = solution.inst
    m = inst.machines
    src = solution.critical
    seq_src = solution.seqs[src]
    if len(seq_src) <= 2:
        return False
    kernel = get_kernel(inst)
    src_states = None if kernel is not None else prefix_states(seq_src, inst)
    stats.decodes += len(seq_src)
    targets = sorted((i for i in range(m) if i != src),
                     key=lambda i: solution.costs[i])[:max(2, m // 2)]
    proposals: List[Tuple[Tuple[int, ...], int, int, int, int, int]] = []
    for i in range(len(seq_src)):
        if time.perf_counter() > deadline:
            break
        job = seq_src[i]
        src_cost = (kernel.cost(seq_src[:i] + seq_src[i + 1:]) if kernel
                    else cost_from(src_states, i, seq_src[i + 1:]))
        stats.decodes += 1
        for dst in targets:
            pos, dst_cost = _best_insertion(solution.seqs[dst], job, inst)
            stats.decodes += len(solution.seqs[dst]) + 1
            trial = list(solution.costs)
            trial[src] = src_cost
            trial[dst] = dst_cost
            proposals.append((tuple(sorted(trial, reverse=True)),
                              i, src_cost, dst, pos, job))
    if not proposals:
        return False
    proposals.sort(key=lambda p: p[0])
    base_key = solution.key()
    best_solution = None
    best_key = base_key
    budget = max(0.05, descent_share * (deadline - time.perf_counter()))
    per_move = budget / max(1, min(candidates, len(proposals)))
    for _, i, _, dst, pos, job in proposals[:candidates]:
        if time.perf_counter() > deadline:
            break
        trial = solution.clone()
        trial.seqs[src] = trial.seqs[src][:i] + trial.seqs[src][i + 1:]
        trial.seqs[dst] = (trial.seqs[dst][:pos] + [job]
                           + trial.seqs[dst][pos:])
        stop = min(deadline, time.perf_counter() + per_move)
        for machine in (src, dst):
            seq, cost = descend_sequence(trial.seqs[machine], inst, stats, stop)
            trial.seqs[machine] = seq
            trial.costs[machine] = cost
        if trial.key() < best_key:
            best_key = trial.key()
            best_solution = trial
    if best_solution is None:
        return False
    solution.seqs = best_solution.seqs
    solution.costs = best_solution.costs
    stats.accepted += 1
    return True


def exact_resplit(solution: Solution, stats: Stats,
                  max_segment: Optional[int] = None,
                  force: bool = False) -> bool:
    """Cut the current permutation into machine segments exactly (exact_split) and keep the result if
    it is not worse.
    """
    inst = solution.inst
    permutation = solution.permutation()
    span = max_segment or int(3 * inst.jobs / inst.machines)
    try:
        value, segments = exact_split(permutation, inst, max_segment=span)
    except ValueError:
        return False
    stats.resplits += 1
    if not all(segments):
        return False
    candidate = Solution(inst, segments)
    if force or candidate.key() < solution.key():
        solution.seqs = candidate.seqs
        solution.costs = candidate.costs
        return True
    return False


def eo_kick(solution: Solution, rng: random.Random, tau: float,
            stats: Stats) -> None:
    """Extremal-optimization kick: choose a machine by completion-time rank with exponent tau, remove a
    random subset of its jobs and reinsert them into less loaded machines.
    """
    inst = solution.inst
    stats.kicks += 1
    order = sorted(range(inst.machines), key=lambda i: -solution.costs[i])
    ranks = len(order)
    pick = min(ranks - 1, int(ranks * (rng.random() ** tau)))
    src = order[pick]
    seq = solution.seqs[src]
    if len(seq) <= 2:
        src = order[0]
        seq = solution.seqs[src]
    strength = rng.randint(2, max(3, len(seq) // 3))
    removed: List[int] = []
    for _ in range(min(strength, len(seq) - 1)):
        idx = rng.randrange(len(seq))
        removed.append(seq.pop(idx))
    solution.costs[src] = sequence_cost(seq, inst)
    stats.decodes += 1
    rng.shuffle(removed)
    for job in removed:
        targets = sorted(range(inst.machines), key=lambda i: solution.costs[i])
        dst = targets[0] if rng.random() < 0.7 else rng.choice(targets[:3])
        pos, cost = _best_insertion(solution.seqs[dst], job, inst)
        stats.decodes += len(solution.seqs[dst]) + 1
        solution.seqs[dst].insert(pos, job)
        solution.costs[dst] = cost


def signature(solution: "Solution") -> Tuple[Tuple[int, ...], ...]:
    """Canonical signature of the job sets of the machines."""
    return tuple(sorted(tuple(sorted(seq)) for seq in solution.seqs))


def solve(instance: str | Path | IPMTCInstance, budget: float = 60.0,
          seed: int = 0, verbose: bool = False,
          stall_restart: Optional[int] = None,
          hooks: Optional["Hooks"] = None,
          config: Optional[Dict[str, float]] = None,
          prior: Optional[Dict[str, Sequence[float]]] = None) -> Dict[str, object]:
    """Run one PR-EO v2 worker on an instance within the budget and return the best schedule with
    statistics.
    """
    inst = (instance if isinstance(instance, IPMTCInstance)
            else load_instance(instance))
    cfg = dict(DEFAULTS) if not config else dict(DEFAULTS, **config)
    if stall_restart is not None:
        cfg["stall_restart"] = stall_restart
    stall_restart = int(cfg["stall_restart"])
    rng = random.Random(seed)
    stats = Stats()
    start = time.perf_counter()
    deadline = start + budget
    builder = Builder(inst, rng)

    def polish(solution: Solution, limit: float) -> Solution:
        """Apply intra-machine descent, migration and reassignment until no move improves or the time
        limit passes.
        """
        moved = True
        while moved and time.perf_counter() < min(limit, deadline):
            moved = False
            for machine in sorted(range(inst.machines),
                                  key=lambda i: -solution.costs[i]):
                if intra_descent(solution, machine, stats,
                                 min(limit, deadline)):
                    moved = True
                if time.perf_counter() > min(limit, deadline):
                    break
            if migrate(solution, stats, min(limit, deadline), rng):
                moved = True
            elif reassign(solution, stats, min(limit, deadline), rng):
                moved = True
        return solution

    fast = get_kernel(inst) is not None
    seed_box = max(0.5, (float(cfg["seed_box"]) if fast
                         else 4.5 * float(cfg["seed_box"])) * budget)
    round_box = max(0.25, (float(cfg["round_box"]) if fast
                          else 5.3 * float(cfg["round_box"])) * budget)
    best: Optional[Solution] = None
    seeds: List[Solution] = [builder.build_regret(),
                            builder.build_from_cover(),
                            builder.build_from_tour()]
    for candidate in seeds:
        builder.calibrate(candidate)
        polish(candidate, time.perf_counter() + seed_box)
        if best is None or candidate.key() < best.key():
            best = candidate
    assert best is not None
    builder.calibrate(best)
    current = best.clone()

    stall = 0
    tau = float(cfg["tau"])
    bandit = Bandit(float(cfg["bandit_c"]), prior)
    pending_arm: Optional[str] = None
    while time.perf_counter() < deadline:
        polish(current, time.perf_counter() + round_box)
        alternative = current.clone()
        if stats.kicks % int(cfg["resplit_period"]) == 0 and exact_resplit(alternative, stats, force=True):
            polish(alternative, time.perf_counter() + round_box)
            if alternative.key() < current.key():
                current = alternative
        if current.key() < best.key():
            best = current.clone()
            stall = 0
            if pending_arm is not None:
                bandit.update(pending_arm, 1.0)
                if hooks is not None:
                    hooks.share_bandit(bandit)
                pending_arm = None
            if hooks is not None:
                hooks.publish(best)
        else:
            stall += 1
        if hooks is not None:
            hooks.offer(current)
            shared = hooks.incumbent(inst)
            if shared is not None and shared.key() < best.key():
                best = shared
                stall = 0
        if stall >= stall_restart:
            builder.calibrate(best)
            if pending_arm is not None:
                bandit.update(pending_arm, 0.0)
                pending_arm = None
            if hooks is not None:
                bandit.absorb(hooks.bandit_state())
            available = (ARMS if hooks is not None
                         else tuple(a for a in ARMS
                                    if a not in ("incumbent", "pool")))
            arm = bandit.select(rng, available)
            drawn = (hooks.restart_source(inst, rng, arm)
                     if hooks is not None else None)
            if drawn is not None:
                current = drawn
            elif arm == "regret":
                current = builder.build_regret(noise=float(cfg["regret_noise"]))
            elif arm == "cover":
                current = builder.build_from_cover(noise=1.2)
            else:
                current = builder.build_from_tour(noise=1.2)
            pending_arm = arm
            stats.restarts += 1
            stall = 0
        else:
            current = best.clone()
            eo_kick(current, rng, tau, stats)

    elapsed = time.perf_counter() - start
    assert best.valid(), "solver produced an invalid job partition"
    verified = []
    for seq in best.seqs:
        switches = gpca_switches(seq, inst)
        verified.append(sum(inst.processing[j] for j in seq)
                        + inst.change_cost * switches)
    assert verified == best.costs, "fast decoder disagrees with the reference"

    floor_proc = math.ceil(sum(inst.processing) / inst.machines)
    floor_tool = max(machine_floor(seq, inst) for seq in best.seqs)
    return {
        "format": "ipmtc-solution-v2",
        "instance": inst.path,
        "machines": inst.machines,
        "jobs": inst.jobs,
        "makespan": best.makespan,
        "processing_lower_bound": floor_proc,
        "assignment_floor": floor_tool,
        "runtime_seconds": elapsed,
        "seed": seed,
        "decode_budget": stats.decodes,
        "restarts": stats.restarts,
        "kicks": stats.kicks,
        "resplits": stats.resplits,
        "retention": builder.rho,
        "bandit": {a: [bandit.counts[a], round(bandit.rewards[a], 2)]
                   for a in ARMS},
        "machine_schedules": [
            {"machine": i, "jobs": seq,
             "processing": sum(inst.processing[j] for j in seq),
             "switches": gpca_switches(seq, inst),
             "completion": best.costs[i]}
            for i, seq in enumerate(best.seqs)
        ],
    }


def _worker(payload: Tuple[str, float, int]) -> Dict[str, object]:
    """Process entry point of the independent-run mode."""
    path, budget, seed = payload
    return solve(path, budget=budget, seed=seed)


def solve_parallel(instance: str | Path, budget: float = 60.0, seed: int = 0,
                   threads: int = 1) -> Dict[str, object]:
    """Run independent workers in separate processes and return the best result."""
    if threads <= 1:
        return solve(instance, budget=budget, seed=seed)
    import multiprocessing as mp

    payloads = [(str(instance), budget, seed * 1000 + w) for w in range(threads)]
    with mp.Pool(threads) as pool:
        results = pool.map(_worker, payloads)
    best = min(results, key=lambda r: int(r["makespan"]))
    best["threads"] = threads
    best["stream_makespans"] = [int(r["makespan"]) for r in results]
    return best


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Command-line entry point for a single instance."""
    parser = argparse.ArgumentParser(description="PR-EO v2 IPMTC solver")
    parser.add_argument("instance")
    parser.add_argument("--budget", type=float, default=60.0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--output", default=None)
    args = parser.parse_args(argv)
    result = solve_parallel(args.instance, budget=args.budget,
                            seed=args.seed, threads=args.threads)
    text = json.dumps(result, indent=2)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items()
                      if k != "machine_schedules"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
