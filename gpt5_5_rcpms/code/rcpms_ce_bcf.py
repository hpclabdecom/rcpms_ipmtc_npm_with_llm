#!/usr/bin/env python3
"""CE-BCF (GPT-5.5): cross-entropy search over block plans for RCPMS.

A block plan assigns blocks (a mold and a subset of its jobs) to machines. A
cross-entropy model of how often each mold is split and on which machines its blocks
are placed generates plans; plans are ordered by resource timing, decoded into the
PT representation, evaluated with mold exclusivity and improved by relocation,
exchange, fusion and split moves around the critical machine; elites update the
model. Configured with irace on the development subset.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import sys
import time
import zipfile
from collections import defaultdict, deque
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence


INF = 10**18


@dataclass(frozen=True)
class RCPMSInstance:
    """RCPMS instance data: jobs, machines, molds, setup time, job molds and processing times."""
    n_jobs: int
    n_machines: int
    n_tools: int
    setup: int
    job_tools: tuple[int, ...]
    job_times: tuple[int, ...]
    name: str = "instance"

    @property
    def total_processing(self) -> int:
        """Total processing time of all jobs."""
        return sum(self.job_times)


@dataclass(frozen=True)
class Diagnostics:
    """Structural statistics of an instance used to initialize the model."""
    mean_job_time: float
    rho_setup_over_mean_job: float
    gamma_tools_over_machines: float
    kappa_tool_concentration: float
    lower_bound_processing: float
    lower_bound_once_setup: float
    regime: str


@dataclass(frozen=True)
class Block:
    """A mold and the jobs processed together with it."""
    tool: int
    jobs: tuple[int, ...]

    def load(self, inst: RCPMSInstance) -> int:
        """Total processing time of the block."""
        return sum(inst.job_times[j] for j in self.jobs)


@dataclass(frozen=True)
class Plan:
    """Blocks placed on every machine, in order."""
    machines: tuple[tuple[Block, ...], ...]


@dataclass(frozen=True)
class Schedule:
    """PT representation of a plan: permutation and cut vectors."""
    sol: tuple[int, ...]
    cut_start: tuple[int, ...]
    cut_end: tuple[int, ...]
    block_pos: tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class JobEvent:
    """Start and end of a job in a decoded schedule."""
    position: int
    job: int
    tool: int
    processing: int
    ready_time: int
    idle: int
    setup: int
    start: int
    end: int


@dataclass(frozen=True)
class Evaluation:
    """Makespan, critical machine and optional job events of a schedule."""
    makespan: int
    critical_machine: int
    machine_completion: tuple[int, ...]
    events: tuple[tuple[JobEvent, ...], ...] = field(default_factory=tuple)


@dataclass
class CEModel:
    """Cross-entropy model: split, machine and pair-affinity probabilities of the molds.
    """
    split_probs: list[list[float]]
    machine_probs: list[list[float]]
    pair_affinity: list[list[float]]
    max_splits: list[int]
    smoothing: float = 0.25
    min_prob: float = 0.03


@dataclass(frozen=True)
class CEBCFParameters:
    """Parameters of CE-BCF: population, elite fraction, local passes, smoothing and probability floor."""
    population: int = 24
    elite_frac: float = 0.25
    local_passes: int = 2
    smoothing: float = 0.25
    min_prob: float = 0.03


@dataclass(frozen=True)
class Candidate:
    """An evaluated plan with its schedule."""
    makespan: int
    plan: Plan
    schedule: Schedule
    completion: tuple[int, ...]


def read_instance(path: str, zip_member: str | None = None) -> RCPMSInstance:
    """Read an instance file (or a member of a zip archive)."""
    source_name = Path(path).name
    if zip_member or path.lower().endswith(".zip"):
        if zip_member is None:
            raise ValueError("When --instance points to a zip, provide --zip-member.")
        with zipfile.ZipFile(path) as zf:
            raw = zf.read(zip_member).decode("utf-8", errors="replace")
        source_name = Path(zip_member).name
    else:
        raw = Path(path).read_text(encoding="utf-8", errors="replace")

    values = [int(tok) for tok in re.findall(r"-?\d+", raw)]
    if len(values) < 4:
        raise ValueError(f"Invalid instance: {path}")
    n_jobs, n_machines, n_tools = values[0], values[1], values[2]
    setup = values[3]
    expected = 4 + 2 * n_jobs
    if len(values) < expected:
        raise ValueError(
            f"Instance {path} has {len(values)} numeric tokens, expected {expected}."
        )
    job_tools = tuple(values[4 : 4 + n_jobs])
    job_times = tuple(values[4 + n_jobs : 4 + 2 * n_jobs])
    if any(t < 0 or t >= n_tools for t in job_tools):
        raise ValueError("At least one job references an invalid tool index.")
    return RCPMSInstance(
        n_jobs=n_jobs,
        n_machines=n_machines,
        n_tools=n_tools,
        setup=setup,
        job_tools=job_tools,
        job_times=job_times,
        name=source_name,
    )


def list_zip_members(path: str) -> list[str]:
    """List the files of a zip archive."""
    with zipfile.ZipFile(path) as zf:
        return [name for name in zf.namelist() if not name.endswith("/")]


def structural_diagnostics(inst: RCPMSInstance) -> Diagnostics:
    """Compute the structural statistics of an instance."""
    tool_loads = [0] * inst.n_tools
    for job, tool in enumerate(inst.job_tools):
        tool_loads[tool] += inst.job_times[job]

    mean_job = inst.total_processing / max(1, inst.n_jobs)
    mean_tool = inst.total_processing / max(1, inst.n_tools)
    rho = inst.setup / max(1e-9, mean_job)
    gamma = inst.n_tools / max(1, inst.n_machines)
    kappa = max(tool_loads) / max(1e-9, mean_tool)
    lb_proc = inst.total_processing / max(1, inst.n_machines)
    lb_once = (inst.total_processing + inst.setup * inst.n_tools) / max(
        1, inst.n_machines
    )
    if rho < 0.25:
        regime = "low_setup"
    elif rho < 1.25:
        regime = "moderate_setup"
    else:
        regime = "high_setup"
    return Diagnostics(
        mean_job_time=mean_job,
        rho_setup_over_mean_job=rho,
        gamma_tools_over_machines=gamma,
        kappa_tool_concentration=kappa,
        lower_bound_processing=lb_proc,
        lower_bound_once_setup=lb_once,
        regime=regime,
    )


def jobs_by_tool(inst: RCPMSInstance) -> list[list[int]]:
    """Group job indices by mold."""
    groups: list[list[int]] = [[] for _ in range(inst.n_tools)]
    for job, tool in enumerate(inst.job_tools):
        groups[tool].append(job)
    for tool in range(inst.n_tools):
        groups[tool].sort(key=lambda j: (-inst.job_times[j], j))
    return groups


def _softmax(scores: Sequence[float], min_prob: float = 0.0) -> list[float]:
    """Softmax of scores with a probability floor."""
    if not scores:
        return []
    peak = max(scores)
    raw = [math.exp(s - peak) for s in scores]
    total = sum(raw)
    probs = [x / total for x in raw]
    if min_prob > 0 and len(probs) > 1:
        floor = min(min_prob, 1.0 / len(probs) * 0.5)
        probs = [max(floor, p) for p in probs]
        total = sum(probs)
        probs = [p / total for p in probs]
    return probs


def initialize_model(
    inst: RCPMSInstance,
    diag: Diagnostics,
    smoothing: float = 0.25,
    min_prob: float = 0.03,
) -> CEModel:
    """Initialize the cross-entropy model from the structural statistics."""
    groups = jobs_by_tool(inst)
    tool_loads = [sum(inst.job_times[j] for j in groups[t]) for t in range(inst.n_tools)]
    target = max(1.0, diag.lower_bound_once_setup)

    split_probs: list[list[float]] = []
    max_splits: list[int] = []
    for tool, load in enumerate(tool_loads):
        count = len(groups[tool])
        if diag.regime == "high_setup":
            cap = 4
        elif diag.regime == "moderate_setup":
            cap = 4
        else:
            cap = min(inst.n_machines, 6)
        max_k = max(1, min(count, inst.n_machines, cap))
        max_splits.append(max_k)

        desired = max(1.0, load / target)
        if diag.regime == "low_setup":
            desired += 0.75
            split_penalty = 0.10
            width = 1.20
        elif diag.regime == "moderate_setup":
            split_penalty = 0.35
            width = 0.90
        else:
            split_penalty = 0.55
            width = 0.80
        scores = [
            -abs((k + 1) - desired) / width - split_penalty * k
            for k in range(max_k)
        ]
        split_probs.append(_softmax(scores, min_prob=min_prob))

    machine_probs = [
        [1.0 / inst.n_machines for _ in range(inst.n_machines)]
        for _ in range(inst.n_tools)
    ]
    pair_affinity = [
        [1.0 for _ in range(inst.n_tools)] for _ in range(inst.n_tools)
    ]
    return CEModel(
        split_probs=split_probs,
        machine_probs=machine_probs,
        pair_affinity=pair_affinity,
        max_splits=max_splits,
        smoothing=smoothing,
        min_prob=min_prob,
    )


def choose_weighted(rng: random.Random, weights: Sequence[float]) -> int:
    """Draw an index with probability proportional to non-negative weights."""
    total = sum(max(0.0, w) for w in weights)
    if total <= 0:
        return rng.randrange(len(weights))
    pick = rng.random() * total
    acc = 0.0
    for idx, weight in enumerate(weights):
        acc += max(0.0, weight)
        if pick <= acc:
            return idx
    return len(weights) - 1


def split_jobs_lpt(jobs: Sequence[int], k: int, inst: RCPMSInstance) -> list[tuple[int, ...]]:
    """Split the jobs of a mold into k blocks of balanced load by longest processing time."""
    if k <= 1 or len(jobs) <= 1:
        return [tuple(jobs)]
    k = min(k, len(jobs))
    loads = [0] * k
    chunks: list[list[int]] = [[] for _ in range(k)]
    for job in sorted(jobs, key=lambda j: (-inst.job_times[j], j)):
        idx = min(range(k), key=lambda c: (loads[c], c))
        chunks[idx].append(job)
        loads[idx] += inst.job_times[job]
    return [tuple(chunk) for chunk in chunks if chunk]


def sample_block_plan(
    inst: RCPMSInstance,
    diag: Diagnostics,
    model: CEModel,
    rng: random.Random,
) -> Plan:
    """Sample a block plan from the model."""
    groups = jobs_by_tool(inst)
    tool_loads = [sum(inst.job_times[j] for j in groups[t]) for t in range(inst.n_tools)]
    tool_order = list(range(inst.n_tools))
    tool_order.sort(key=lambda t: (-(tool_loads[t] + rng.random() * diag.mean_job_time), t))

    machine_blocks: list[list[Block]] = [[] for _ in range(inst.n_machines)]
    machine_load = [0.0] * inst.n_machines
    machine_tools: list[set[int]] = [set() for _ in range(inst.n_machines)]
    target = max(1.0, diag.lower_bound_once_setup)
    balance_scale = max(1.0, 0.35 * target)

    for tool in tool_order:
        if not groups[tool]:
            continue
        k_idx = choose_weighted(rng, model.split_probs[tool])
        chunks = split_jobs_lpt(groups[tool], k_idx + 1, inst)
        for chunk in chunks:
            chunk_load = sum(inst.job_times[j] for j in chunk)
            weights = []
            for machine in range(inst.n_machines):
                base = model.machine_probs[tool][machine]
                overload = max(0.0, machine_load[machine] + chunk_load - target)
                balance = math.exp(-overload / balance_scale)
                if not machine_blocks[machine]:
                    balance *= 1.15
                if machine_tools[machine]:
                    affinity = sum(
                        model.pair_affinity[tool][other]
                        for other in machine_tools[machine]
                    ) / len(machine_tools[machine])
                else:
                    affinity = 1.0
                weights.append(base * balance * max(0.15, affinity))
            machine = choose_weighted(rng, weights)
            machine_blocks[machine].append(Block(tool=tool, jobs=tuple(chunk)))
            machine_load[machine] += chunk_load + inst.setup
            machine_tools[machine].add(tool)

    return canonicalize_plan(Plan(tuple(tuple(b) for b in machine_blocks)), inst)


def greedy_block_plan(inst: RCPMSInstance, diag: Diagnostics) -> Plan:
    """Build a plan with one block per mold placed greedily on the least loaded machine."""
    groups = jobs_by_tool(inst)
    blocks = [
        Block(tool=t, jobs=tuple(groups[t]))
        for t in range(inst.n_tools)
        if groups[t]
    ]
    blocks.sort(key=lambda b: (-b.load(inst), b.tool))
    machines: list[list[Block]] = [[] for _ in range(inst.n_machines)]
    loads = [0] * inst.n_machines
    for block in blocks:
        machine = min(range(inst.n_machines), key=lambda m: (loads[m], m))
        machines[machine].append(block)
        loads[machine] += block.load(inst) + inst.setup
    return canonicalize_plan(Plan(tuple(tuple(b) for b in machines)), inst)


def target_balanced_block_plan(
    inst: RCPMSInstance,
    diag: Diagnostics,
    rng: random.Random,
    slack: float = 1.05,
) -> Plan:
    """Build a plan that splits heavy molds to approach a balanced target load."""
    groups = jobs_by_tool(inst)
    tool_loads = [sum(inst.job_times[j] for j in groups[t]) for t in range(inst.n_tools)]
    min_setup_count = max(0, inst.n_tools - inst.n_machines)
    target = max(
        diag.lower_bound_processing,
        (inst.total_processing + inst.setup * min_setup_count) / inst.n_machines,
    )
    soft_target = max(1.0, target * slack)

    tool_order = [t for t in range(inst.n_tools) if groups[t]]
    tool_order.sort(key=lambda t: (-(tool_loads[t] + rng.random() * diag.mean_job_time), t))
    machines: list[list[Block]] = [[] for _ in range(inst.n_machines)]
    approx_load = [0.0] * inst.n_machines

    for tool in tool_order:
        remaining = list(groups[tool])
        while remaining:
            machine = min(range(inst.n_machines), key=lambda m: (approx_load[m], m))
            setup_cost = 0 if not machines[machine] else inst.setup
            remaining_load = sum(inst.job_times[j] for j in remaining)
            residual = soft_target - approx_load[machine] - setup_cost

            if (
                remaining_load <= max(0.0, residual)
                or len(remaining) == 1
                or residual < min(inst.job_times[j] for j in remaining)
            ):
                chunk = tuple(remaining)
                remaining = []
            else:
                chunk_jobs: list[int] = []
                chunk_load = 0
                next_remaining: list[int] = []
                for job in remaining:
                    processing = inst.job_times[job]
                    if chunk_load + processing <= residual or not chunk_jobs:
                        chunk_jobs.append(job)
                        chunk_load += processing
                    else:
                        next_remaining.append(job)
                chunk = tuple(chunk_jobs)
                remaining = next_remaining

            machines[machine].append(Block(tool=tool, jobs=chunk))
            approx_load[machine] += sum(inst.job_times[j] for j in chunk) + setup_cost

    return canonicalize_plan(Plan(tuple(tuple(blocks) for blocks in machines)), inst)


def canonicalize_plan(plan: Plan, inst: RCPMSInstance) -> Plan:
    """Merge adjacent blocks of the same mold and remove empty blocks."""
    machines: list[list[Block]] = []
    for blocks in plan.machines:
        by_tool: dict[int, list[int]] = defaultdict(list)
        tool_order: list[int] = []
        for block in blocks:
            if not block.jobs:
                continue
            if block.tool not in by_tool:
                tool_order.append(block.tool)
            by_tool[block.tool].extend(block.jobs)
        merged = [
            Block(tool=t, jobs=tuple(by_tool[t]))
            for t in tool_order
            if by_tool[t]
        ]
        machines.append(merged)

    while any(len(blocks) == 0 for blocks in machines):
        empty = next(i for i, blocks in enumerate(machines) if not blocks)
        donor = max(
            range(inst.n_machines),
            key=lambda i: (
                len(machines[i]) > 1,
                sum(block.load(inst) for block in machines[i]),
                len(machines[i]),
            ),
        )
        if len(machines[donor]) > 1:
            move_idx = min(
                range(len(machines[donor])),
                key=lambda i: (machines[donor][i].load(inst), machines[donor][i].tool),
            )
            machines[empty].append(machines[donor].pop(move_idx))
        else:
            block = machines[donor][0]
            if len(block.jobs) <= 1:
                break
            chunks = split_jobs_lpt(block.jobs, 2, inst)
            machines[donor][0] = Block(block.tool, chunks[0])
            machines[empty].append(Block(block.tool, chunks[1]))

    ordered = order_blocks_by_resource_timing(
        Plan(tuple(tuple(blocks) for blocks in machines)), inst
    )
    assert_plan_integrity(ordered, inst)
    return ordered


def order_blocks_by_resource_timing(plan: Plan, inst: RCPMSInstance) -> Plan:
    """Order the blocks of every machine to reduce waiting for molds held elsewhere."""
    remaining: list[list[Block]] = [list(blocks) for blocks in plan.machines]
    ordered: list[list[Block]] = [[] for _ in range(inst.n_machines)]
    machine_time = [0] * inst.n_machines
    magazine: list[int | None] = [None] * inst.n_machines
    tool_start = [0] * inst.n_tools
    tool_end = [0] * inst.n_tools
    tool_owner = [-1] * inst.n_tools

    while any(remaining):
        candidates_m = [m for m, blocks in enumerate(remaining) if blocks]
        machine = min(candidates_m, key=lambda m: (machine_time[m], m))
        best_idx = 0
        best_key = (INF, INF, INF)
        for idx, block in enumerate(remaining[machine]):
            tool = block.tool
            ready = machine_time[machine]
            wait = 0
            if tool_start[tool] <= ready < tool_end[tool]:
                wait = tool_end[tool] - ready
                ready = tool_end[tool]
            setup = 0
            if magazine[machine] is not None and magazine[machine] != tool:
                setup = inst.setup
            elif tool_owner[tool] not in (-1, machine):
                setup = inst.setup
            finish = ready + setup + block.load(inst)
            key = (finish, wait + setup, block.load(inst))
            if key < best_key:
                best_key = key
                best_idx = idx

        block = remaining[machine].pop(best_idx)
        ready = machine_time[machine]
        if tool_start[block.tool] <= ready < tool_end[block.tool]:
            ready = tool_end[block.tool]
        setup = 0
        if magazine[machine] is not None and magazine[machine] != block.tool:
            setup = inst.setup
        elif tool_owner[block.tool] not in (-1, machine):
            setup = inst.setup
        tool_start[block.tool] = ready
        machine_time[machine] = ready + setup + block.load(inst)
        tool_end[block.tool] = machine_time[machine]
        tool_owner[block.tool] = machine
        magazine[machine] = block.tool
        ordered[machine].append(block)

    return Plan(tuple(tuple(blocks) for blocks in ordered))


def assert_plan_integrity(plan: Plan, inst: RCPMSInstance) -> None:
    """Check that every job appears exactly once in the plan."""
    seen: list[int] = []
    for machine in plan.machines:
        if not machine:
            raise ValueError("Internal error: empty machine in plan.")
        for block in machine:
            for job in block.jobs:
                if inst.job_tools[job] != block.tool:
                    raise ValueError("Internal error: block contains wrong tool.")
                seen.append(job)
    if sorted(seen) != list(range(inst.n_jobs)):
        raise ValueError("Internal error: plan does not schedule each job once.")


def plan_to_schedule(plan: Plan, inst: RCPMSInstance) -> Schedule:
    """Convert a plan into the permutation and cut vectors."""
    sol: list[int] = []
    cut_start: list[int] = []
    cut_end: list[int] = []
    block_pos: list[tuple[int, int]] = []
    for blocks in plan.machines:
        cut_start.append(len(sol))
        for block in blocks:
            start = len(sol)
            sol.extend(block.jobs)
            end = len(sol) - 1
            if start <= end:
                block_pos.append((start, end))
        cut_end.append(len(sol))
    return Schedule(
        sol=tuple(sol),
        cut_start=tuple(cut_start),
        cut_end=tuple(cut_end),
        block_pos=tuple(block_pos),
    )


def evaluate_schedule(
    inst: RCPMSInstance, schedule: Schedule, collect_events: bool = False
) -> Evaluation:
    """Decode a schedule with mold exclusivity and setups and return its makespan and critical machine.
    """
    n_machines = inst.n_machines
    n_tools = inst.n_tools
    sol = schedule.sol
    cut_start = schedule.cut_start
    cut_end = schedule.cut_end
    if len(sol) != inst.n_jobs:
        raise ValueError("Schedule does not contain n jobs.")
    if len(cut_start) != n_machines or len(cut_end) != n_machines:
        raise ValueError("Schedule has invalid cut vectors.")
    for m in range(n_machines):
        if not (0 <= cut_start[m] < cut_end[m] <= len(sol)):
            raise ValueError("Each machine must receive at least one job.")

    max_time = 0
    critical_machine = -1
    exec_queue: deque[int] = deque()
    machine_time = [0] * n_machines
    magazine = [0] * n_machines
    processed = [0] * n_machines
    tool_start = [0] * n_tools
    tool_end = [0] * n_tools
    tool_machine = [-1] * n_tools
    events: list[list[JobEvent]] = [[] for _ in range(n_machines)]

    for machine in range(n_machines):
        magazine[machine] = inst.job_tools[sol[cut_start[machine]]]
        exec_queue.append(machine)

    while exec_queue:
        machine = exec_queue.popleft()
        pos = cut_start[machine] + processed[machine]
        if pos < cut_end[machine]:
            job = sol[pos]
            tool = inst.job_tools[job]
            ready_before = machine_time[machine]
            idle = 0

            if tool_start[tool] <= machine_time[machine] < tool_end[tool]:
                idle = tool_end[tool] - machine_time[machine]
                machine_time[machine] = tool_end[tool]
            else:
                tool_start[tool] = machine_time[machine]

            setup = 0
            if magazine[machine] != tool or (
                tool_machine[tool] != machine and tool_machine[tool] != -1
            ):
                setup = inst.setup
                machine_time[machine] += inst.setup

            start = machine_time[machine]
            machine_time[machine] += inst.job_times[job]
            end = machine_time[machine]

            magazine[machine] = tool
            tool_end[tool] = machine_time[machine]
            tool_machine[tool] = machine

            if collect_events:
                events[machine].append(
                    JobEvent(
                        position=pos,
                        job=job,
                        tool=tool,
                        processing=inst.job_times[job],
                        ready_time=ready_before,
                        idle=idle,
                        setup=setup,
                        start=start,
                        end=end,
                    )
                )

        processed[machine] += 1

        if not exec_queue:
            min_time = INF
            next_machine = -1
            for idx in range(n_machines):
                if (
                    min_time >= machine_time[idx]
                    and cut_start[idx] + processed[idx] < cut_end[idx]
                ):
                    next_machine = idx
                    min_time = machine_time[idx]
                if max_time < machine_time[idx]:
                    max_time = machine_time[idx]
                    critical_machine = idx
            if next_machine != -1:
                exec_queue.append(next_machine)

    return Evaluation(
        makespan=int(max_time),
        critical_machine=critical_machine,
        machine_completion=tuple(machine_time),
        events=tuple(tuple(e) for e in events) if collect_events else tuple(),
    )


def evaluate_plan(inst: RCPMSInstance, plan: Plan) -> Candidate:
    """Canonicalize, order, decode and evaluate a plan."""
    plan = canonicalize_plan(plan, inst)
    schedule = plan_to_schedule(plan, inst)
    evaluation = evaluate_schedule(inst, schedule, collect_events=False)
    return Candidate(
        makespan=evaluation.makespan,
        plan=plan,
        schedule=schedule,
        completion=evaluation.machine_completion,
    )


def local_improvement(
    inst: RCPMSInstance,
    plan: Plan,
    max_passes: int = 2,
) -> Candidate:
    """Improve a plan by relocation, exchange, fusion and split moves for a number of passes."""
    best = evaluate_plan(inst, plan)
    for _ in range(max(0, max_passes)):
        improved = False
        alternatives: list[Candidate] = []

        critical = evaluate_schedule(inst, best.schedule).critical_machine
        machines = [list(blocks) for blocks in best.plan.machines]

        alternatives.extend(_relocation_moves(inst, machines, critical))
        alternatives.extend(_exchange_moves(inst, machines, critical))
        alternatives.extend(_fusion_moves(inst, machines))
        alternatives.extend(_split_moves(inst, machines, critical))

        if alternatives:
            candidate = min(alternatives, key=lambda c: (c.makespan, max(c.completion)))
            if candidate.makespan < best.makespan:
                best = candidate
                improved = True

        if not improved:
            break
    return best


def _relocation_moves(
    inst: RCPMSInstance, machines: list[list[Block]], critical: int
) -> list[Candidate]:
    """Candidates that move a block from the critical machine to another machine."""
    moves: list[Candidate] = []
    if critical < 0 or critical >= len(machines):
        return moves
    for block_idx, block in enumerate(list(machines[critical])):
        if len(machines[critical]) <= 1:
            continue
        for target in range(inst.n_machines):
            if target == critical:
                continue
            trial = [list(blocks) for blocks in machines]
            moved = trial[critical].pop(block_idx)
            trial[target].append(moved)
            try:
                moves.append(
                    evaluate_plan(inst, Plan(tuple(tuple(b) for b in trial)))
                )
            except ValueError:
                continue
    return moves


def _exchange_moves(
    inst: RCPMSInstance, machines: list[list[Block]], critical: int
) -> list[Candidate]:
    """Candidates that exchange a block of the critical machine with a block of another machine."""
    moves: list[Candidate] = []
    if critical < 0 or critical >= len(machines):
        return moves
    critical_blocks = list(enumerate(machines[critical]))
    for idx_c, _ in critical_blocks:
        for target in range(inst.n_machines):
            if target == critical:
                continue
            for idx_t, _ in enumerate(machines[target]):
                trial = [list(blocks) for blocks in machines]
                trial[critical][idx_c], trial[target][idx_t] = (
                    trial[target][idx_t],
                    trial[critical][idx_c],
                )
                try:
                    moves.append(
                        evaluate_plan(inst, Plan(tuple(tuple(b) for b in trial)))
                    )
                except ValueError:
                    continue
    return moves


def _fusion_moves(inst: RCPMSInstance, machines: list[list[Block]]) -> list[Candidate]:
    """Candidates that merge blocks of the same mold."""
    moves: list[Candidate] = []
    locations: dict[int, list[tuple[int, int, Block]]] = defaultdict(list)
    for machine, blocks in enumerate(machines):
        for idx, block in enumerate(blocks):
            locations[block.tool].append((machine, idx, block))

    for tool, locs in locations.items():
        if len(locs) <= 1:
            continue
        ordered = sorted(locs, key=lambda item: item[2].load(inst))
        source_machine, source_idx, _ = ordered[0]
        for target_machine, _, _ in ordered[1:]:
            if source_machine == target_machine or len(machines[source_machine]) <= 1:
                continue
            trial = [list(blocks) for blocks in machines]
            moved = trial[source_machine].pop(source_idx)
            trial[target_machine].append(moved)
            try:
                moves.append(
                    evaluate_plan(inst, Plan(tuple(tuple(b) for b in trial)))
                )
            except ValueError:
                continue
    return moves


def _split_moves(
    inst: RCPMSInstance, machines: list[list[Block]], critical: int
) -> list[Candidate]:
    """Candidates that split a block of the critical machine and move a part."""
    moves: list[Candidate] = []
    if critical < 0 or critical >= len(machines):
        return moves
    candidates = [
        (idx, block)
        for idx, block in enumerate(machines[critical])
        if len(block.jobs) >= 2
    ]
    candidates.sort(key=lambda x: -x[1].load(inst))
    for idx, block in candidates[:3]:
        chunks = split_jobs_lpt(block.jobs, 2, inst)
        if len(chunks) < 2:
            continue
        for target in range(inst.n_machines):
            if target == critical:
                continue
            trial = [list(blocks) for blocks in machines]
            trial[critical][idx] = Block(block.tool, chunks[0])
            trial[target].append(Block(block.tool, chunks[1]))
            try:
                moves.append(
                    evaluate_plan(inst, Plan(tuple(tuple(b) for b in trial)))
                )
            except ValueError:
                continue
    return moves


def update_model(inst: RCPMSInstance, model: CEModel, elites: Sequence[Candidate]) -> None:
    """Move the model towards the block statistics of the elite candidates."""
    if not elites:
        return
    alpha = model.smoothing
    min_prob = model.min_prob

    split_counts = [
        [min_prob for _ in range(model.max_splits[t])] for t in range(inst.n_tools)
    ]
    machine_counts = [
        [min_prob for _ in range(inst.n_machines)] for _ in range(inst.n_tools)
    ]
    pair_counts = [
        [0.0 for _ in range(inst.n_tools)] for _ in range(inst.n_tools)
    ]
    pair_total = [
        [0.0 for _ in range(inst.n_tools)] for _ in range(inst.n_tools)
    ]

    for cand in elites:
        tool_block_count = [0] * inst.n_tools
        for machine, blocks in enumerate(cand.plan.machines):
            tools_here = sorted({block.tool for block in blocks})
            for block in blocks:
                tool_block_count[block.tool] += 1
                machine_counts[block.tool][machine] += block.load(inst)
            for a in tools_here:
                for b in tools_here:
                    if a != b:
                        pair_counts[a][b] += 1.0
            for a in range(inst.n_tools):
                for b in range(inst.n_tools):
                    if a != b:
                        pair_total[a][b] += 1.0
        for tool, count in enumerate(tool_block_count):
            idx = min(max(1, count), model.max_splits[tool]) - 1
            split_counts[tool][idx] += 1.0

    for tool in range(inst.n_tools):
        total = sum(split_counts[tool])
        learned = [x / total for x in split_counts[tool]]
        model.split_probs[tool] = [
            (1 - alpha) * old + alpha * new
            for old, new in zip(model.split_probs[tool], learned)
        ]
        total = sum(model.split_probs[tool])
        model.split_probs[tool] = [p / total for p in model.split_probs[tool]]

        total = sum(machine_counts[tool])
        learned_m = [x / total for x in machine_counts[tool]]
        model.machine_probs[tool] = [
            (1 - alpha) * old + alpha * new
            for old, new in zip(model.machine_probs[tool], learned_m)
        ]
        total = sum(model.machine_probs[tool])
        model.machine_probs[tool] = [p / total for p in model.machine_probs[tool]]

    for a in range(inst.n_tools):
        for b in range(inst.n_tools):
            if a == b:
                model.pair_affinity[a][b] = 1.0
                continue
            if pair_total[a][b] <= 0:
                continue
            co_prob = pair_counts[a][b] / pair_total[a][b]
            learned_affinity = 0.55 + co_prob
            model.pair_affinity[a][b] = (
                (1 - alpha) * model.pair_affinity[a][b]
                + alpha * learned_affinity
            )


def _candidate_worker(payload: tuple[RCPMSInstance, Diagnostics, CEModel, int, int]) -> Candidate:
    """Sample and improve one plan in a worker process."""
    inst, diag, model, seed, local_passes = payload
    rng = random.Random(seed)
    plan = sample_block_plan(inst, diag, model, rng)
    return local_improvement(inst, plan, max_passes=local_passes)


def _plan_worker(payload: tuple[RCPMSInstance, Plan, int]) -> Candidate:
    """Improve a given plan in a worker process."""
    inst, plan, local_passes = payload
    return local_improvement(inst, plan, max_passes=local_passes)


def _shutdown_executor(executor: ProcessPoolExecutor | ThreadPoolExecutor | None) -> None:
    """Shut down a process or thread pool."""
    if executor is not None:
        executor.shutdown(wait=True, cancel_futures=True)


def run_ce_bcf(
    inst: RCPMSInstance,
    time_limit: float | None,
    iterations: int | None,
    seed: int,
    population: int,
    elite_frac: float,
    local_passes: int,
    workers: int,
    smoothing: float = 0.25,
    min_prob: float = 0.03,
) -> tuple[Candidate, dict[str, object]]:
    """Run CE-BCF within a time limit or number of iterations and return the best candidate."""
    if time_limit is None and iterations is None:
        time_limit = 10.0

    diag = structural_diagnostics(inst)
    model = initialize_model(inst, diag, smoothing=smoothing, min_prob=min_prob)
    rng = random.Random(seed)
    start_time = time.perf_counter()
    deadline = None if time_limit is None else start_time + max(0.0, time_limit)
    generation = 0
    evaluated = 0

    requested_workers = max(1, workers)
    effective_workers = min(requested_workers, max(1, population + 2))
    executor: ProcessPoolExecutor | ThreadPoolExecutor | None = None
    parallel_backend = "sequential"

    def start_executor() -> ProcessPoolExecutor | ThreadPoolExecutor | None:
        """Start the process pool, or a thread pool if processes are unavailable."""
        nonlocal parallel_backend
        if effective_workers <= 1:
            parallel_backend = "sequential"
            return None
        try:
            pool = ProcessPoolExecutor(max_workers=effective_workers)
            parallel_backend = "process-persistent"
            return pool
        except (OSError, PermissionError, RuntimeError):
            parallel_backend = "thread-fallback-persistent"
            return ThreadPoolExecutor(max_workers=effective_workers)

    def switch_to_thread_fallback() -> ThreadPoolExecutor:
        """Replace a failed process pool by a thread pool."""
        nonlocal executor, parallel_backend
        _shutdown_executor(executor)
        executor = ThreadPoolExecutor(max_workers=effective_workers)
        parallel_backend = "thread-fallback-persistent"
        return executor

    try:
        executor = start_executor()

        seed_plans = [greedy_block_plan(inst, diag)]
        for slack in (0.98, 1.05, 1.12):
            seed_plans.append(target_balanced_block_plan(inst, diag, rng, slack=slack))
        seed_payloads = [(inst, plan, local_passes) for plan in seed_plans]

        if executor is None:
            seed_candidates = [_plan_worker(payload) for payload in seed_payloads]
        else:
            try:
                seed_candidates = list(executor.map(_plan_worker, seed_payloads, chunksize=1))
            except (OSError, PermissionError, RuntimeError):
                fallback = switch_to_thread_fallback()
                seed_candidates = list(fallback.map(_plan_worker, seed_payloads))

        best = min(seed_candidates, key=lambda c: (c.makespan, max(c.completion)))

        while True:
            now = time.perf_counter()
            if deadline is not None and now >= deadline:
                break
            if iterations is not None and generation >= iterations:
                break

            batch_size = max(1, population)
            seeds = [rng.randrange(1, 2**31 - 1) for _ in range(batch_size)]
            sampled_payloads = [
                (inst, diag, model, candidate_seed, local_passes)
                for candidate_seed in seeds
            ]

            structured_plans = [
                target_balanced_block_plan(inst, diag, rng, slack=slack)
                for slack in (0.98, 1.08)
            ]
            structured_payloads = [
                (inst, plan, local_passes) for plan in structured_plans
            ]

            if executor is None:
                candidates = [
                    _candidate_worker(payload) for payload in sampled_payloads
                ]
                structured_candidates = [
                    _plan_worker(payload) for payload in structured_payloads
                ]
            else:
                try:
                    sampled_futures = [
                        executor.submit(_candidate_worker, payload)
                        for payload in sampled_payloads
                    ]
                    structured_futures = [
                        executor.submit(_plan_worker, payload)
                        for payload in structured_payloads
                    ]
                    candidates = [future.result() for future in sampled_futures]
                    structured_candidates = [
                        future.result() for future in structured_futures
                    ]
                except (OSError, PermissionError, RuntimeError):
                    fallback = switch_to_thread_fallback()
                    candidates = list(
                        fallback.map(_candidate_worker, sampled_payloads)
                    )
                    structured_candidates = list(
                        fallback.map(_plan_worker, structured_payloads)
                    )

            candidates.extend(structured_candidates)
            evaluated += len(candidates)
            generation += 1
            candidates.append(best)
            candidates.sort(key=lambda c: (c.makespan, max(c.completion)))
            if candidates[0].makespan < best.makespan:
                best = candidates[0]

            elite_size = max(1, int(math.ceil(elite_frac * len(candidates))))
            update_model(inst, model, candidates[:elite_size])

            if deadline is not None and time.perf_counter() >= deadline:
                break
    finally:
        _shutdown_executor(executor)

    elapsed = time.perf_counter() - start_time
    stats = {
        "elapsed_seconds": elapsed,
        "generations": generation,
        "evaluated_candidates": evaluated,
        "diagnostics": diag.__dict__,
        "seed": seed,
        "population": population,
        "elite_frac": elite_frac,
        "local_passes": local_passes,
        "smoothing": smoothing,
        "min_prob": min_prob,
        "workers": requested_workers,
        "effective_workers": effective_workers,
        "parallel_backend": parallel_backend,
    }
    return best, stats


def write_validator_output(
    path: str | os.PathLike[str],
    candidate: Candidate,
    elapsed_seconds: float,
    run_id: int = 0,
) -> None:
    """Write the best schedule in the input format of the PT evaluator."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sol = ", ".join(str(x) for x in candidate.schedule.sol)
    cut_start = ", ".join(str(x) for x in candidate.schedule.cut_start)
    cut_end = ", ".join(str(x) for x in candidate.schedule.cut_end)
    block_pos = ", ".join(f"{a}={b}" for a, b in candidate.schedule.block_pos)
    elapsed = int(round(elapsed_seconds))
    text = (
        f"simulation_run : {run_id} : elapsed_time : {elapsed} : "
        f"makespan : {candidate.makespan} : bestS : [{sol}]\n"
        f"cut start set: [{cut_start}]\n"
        f"cut end set: [{cut_end}]\n"
        f"block pos set: [{block_pos}]\n"
    )
    path.write_text(text, encoding="utf-8")


def format_machine_details(inst: RCPMSInstance, candidate: Candidate) -> str:
    """Return a readable description of the blocks and timing of every machine."""
    evaluation = evaluate_schedule(inst, candidate.schedule, collect_events=True)
    lines: list[str] = []
    lines.append("=== Final machine organization ===")
    lines.append(f"makespan: {evaluation.makespan}")
    lines.append(f"critical_machine: {evaluation.critical_machine}")
    lines.append(
        "machine_completion: ["
        + ", ".join(str(x) for x in evaluation.machine_completion)
        + "]"
    )
    for machine, events in enumerate(evaluation.events):
        lines.append("")
        lines.append(
            f"Machine {machine}: completion={evaluation.machine_completion[machine]}, "
            f"jobs={len(events)}"
        )
        current_tool = None
        block_jobs: list[str] = []
        block_load = 0
        block_start = None
        block_end = None

        def flush_block() -> None:
            """Append the current block to the description."""
            nonlocal block_jobs, block_load, block_start, block_end, current_tool
            if current_tool is None:
                return
            lines.append(
                f"  tool {current_tool}: load={block_load}, "
                f"interval={block_start}->{block_end}, jobs=["
                + ", ".join(block_jobs)
                + "]"
            )
            block_jobs = []
            block_load = 0
            block_start = None
            block_end = None

        for event in events:
            if current_tool is None or event.tool != current_tool:
                flush_block()
                current_tool = event.tool
                block_start = event.start
            if event.idle or event.setup:
                lines.append(
                    f"    before job {event.job}: idle={event.idle}, "
                    f"setup={event.setup}, ready={event.ready_time}"
                )
            block_jobs.append(f"{event.job}(p={event.processing})")
            block_load += event.processing
            block_end = event.end
        flush_block()
    return "\n".join(lines)


def default_output_path(inst: RCPMSInstance) -> Path:
    """Default output file of an instance."""
    stem = Path(inst.name).stem or "instance"
    return Path("results") / f"{stem}_ce_bcf_result.txt"


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Parse the command-line arguments."""
    parser = argparse.ArgumentParser(
        description="CE-BCF solver for RCPMS with validator-compatible output."
    )
    parser.add_argument(
        "instance",
        help="Path to an RCPMS instance file, or to a zip when --zip-member is used.",
    )
    parser.add_argument(
        "--zip-member",
        help="Member name inside the zip file passed as instance.",
    )
    parser.add_argument(
        "--list-zip",
        action="store_true",
        help="List instance files inside a zip and exit.",
    )
    parser.add_argument(
        "--time-limit",
        type=float,
        default=10.0,
        help="Maximum experiment time in seconds. Use 0 with --iterations for iteration-only.",
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=None,
        help="Maximum number of cross-entropy generations.",
    )
    parser.add_argument("--seed", type=int, default=13, help="Random seed.")
    parser.add_argument(
        "--population",
        type=int,
        default=24,
        help="Candidates sampled per generation.",
    )
    parser.add_argument(
        "--elite-frac",
        type=float,
        default=0.25,
        help="Fraction of candidates used to update the CE model.",
    )
    parser.add_argument(
        "--local-passes",
        type=int,
        default=2,
        help="Maximum passes of critical-block local improvement per candidate.",
    )
    parser.add_argument(
        "--smoothing",
        type=float,
        default=0.25,
        help="Cross-entropy learning rate used to update elite-derived probabilities.",
    )
    parser.add_argument(
        "--min-prob",
        type=float,
        default=0.03,
        help="Minimum probability floor used to preserve model diversity.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Number of worker processes for parallel candidate evaluation.",
    )
    parser.add_argument(
        "--output",
        help="Validator-compatible result file. Defaults to results/<instance>_ce_bcf_result.txt.",
    )
    parser.add_argument(
        "--json-summary",
        help="Optional path to write a JSON run summary.",
    )
    parser.add_argument(
        "--details-output",
        help="Optional path to write the final machine/job organization.",
    )
    parser.add_argument(
        "--no-details",
        action="store_true",
        help="Suppress final per-machine details on stdout.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Command-line entry point."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.list_zip:
        for member in list_zip_members(args.instance):
            print(member)
        return 0

    time_limit = args.time_limit
    if time_limit is not None and time_limit <= 0:
        time_limit = None
    inst = read_instance(args.instance, args.zip_member)
    best, stats = run_ce_bcf(
        inst=inst,
        time_limit=time_limit,
        iterations=args.iterations,
        seed=args.seed,
        population=max(1, args.population),
        elite_frac=min(0.9, max(0.05, args.elite_frac)),
        local_passes=max(0, args.local_passes),
        workers=max(1, args.workers),
        smoothing=min(0.9, max(0.01, args.smoothing)),
        min_prob=min(0.2, max(0.0, args.min_prob)),
    )
    recomputed = evaluate_schedule(inst, best.schedule, collect_events=False)
    if recomputed.makespan != best.makespan:
        raise RuntimeError(
            f"Internal validation mismatch: {best.makespan} != {recomputed.makespan}"
        )

    output = Path(args.output) if args.output else default_output_path(inst)
    write_validator_output(output, best, stats["elapsed_seconds"], run_id=args.seed)
    stats["best_makespan"] = best.makespan
    stats["output"] = str(output)

    print("=== CE-BCF RCPMS experiment ===")
    print(f"instance: {inst.name}")
    print(
        f"n={inst.n_jobs} m={inst.n_machines} l={inst.n_tools} setup={inst.setup}"
    )
    print(f"best_makespan: {best.makespan}")
    print(f"validator_compatible_recomputed: {recomputed.makespan}")
    print(f"elapsed_seconds: {stats['elapsed_seconds']:.3f}")
    print(f"generations: {stats['generations']}")
    print(f"evaluated_candidates: {stats['evaluated_candidates']}")
    print(
        "parameters: "
        f"population={stats['population']}, "
        f"elite_frac={stats['elite_frac']:.3f}, "
        f"local_passes={stats['local_passes']}, "
        f"smoothing={stats['smoothing']:.3f}, "
        f"min_prob={stats['min_prob']:.3f}, "
        f"workers={stats['workers']}"
    )
    print(f"parallel_backend: {stats['parallel_backend']}")
    print(f"output: {output}")
    diag = stats["diagnostics"]
    print(
        "diagnostics: "
        f"regime={diag['regime']}, "
        f"rho={diag['rho_setup_over_mean_job']:.3f}, "
        f"gamma={diag['gamma_tools_over_machines']:.3f}, "
        f"kappa={diag['kappa_tool_concentration']:.3f}"
    )

    if args.json_summary:
        Path(args.json_summary).write_text(
            json.dumps(stats, indent=2, sort_keys=True),
            encoding="utf-8",
        )
    details_text = format_machine_details(inst, best)
    if args.details_output:
        Path(args.details_output).write_text(details_text + "\n", encoding="utf-8")
        print(f"details_output: {args.details_output}")
    if not args.no_details:
        print()
        print(details_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
