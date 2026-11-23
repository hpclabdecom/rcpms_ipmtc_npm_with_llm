
from __future__ import annotations

import itertools
import random

from rcpms_aggregate import _partition_feasible


def brute(weights: list[int], machines: int, target: int) -> bool:
    for assignment in itertools.product(range(machines), repeat=len(weights)):
        loads = [0] * machines
        for item, machine in zip(weights, assignment):
            loads[machine] += item
        if max(loads) <= target:
            return True
    return False


def main() -> None:
    rng = random.Random(20260801)
    checks = 0
    for _ in range(120):
        jobs = rng.randint(1, 8)
        machines = rng.randint(1, min(4, jobs))
        weights = [rng.randint(1, 30) for _ in range(jobs)]
        lower = max(max(weights), (sum(weights) + machines - 1) // machines)
        upper = sum(weights)
        for target in {lower - 1, lower, rng.randint(lower, upper), upper}:
            expected = brute(weights, machines, target)
            observed = _partition_feasible(weights, machines, target)
            if expected != observed:
                raise AssertionError((weights, machines, target, expected, observed))
            checks += 1
    print(f"RCPMS exact-partition property tests: OK ({checks} decisions)")


if __name__ == "__main__":
    main()
