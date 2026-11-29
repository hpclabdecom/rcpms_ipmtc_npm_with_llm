"""irace target runner of PA+VND: solve one instance with the candidate configuration and print the
makespan.
"""
from __future__ import annotations

import argparse
import multiprocessing
import sys
from pathlib import Path
from typing import Sequence

PROJECT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT))


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Parse the instance, seed, time limit and candidate parameters passed by irace."""
    parser = argparse.ArgumentParser(description="PA+VND target runner for IRACE.")
    parser.add_argument("--instance", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--population-size", type=int, default=20)
    parser.add_argument("--t-initial", type=float, default=100.0)
    parser.add_argument("--t-final", type=float, default=0.1)
    parser.add_argument("--cooling-rate", type=float, default=0.90)
    parser.add_argument("--mcmc-steps", type=int, default=500)
    parser.add_argument("--vnd-share", type=float, default=0.20)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run PA+VND once and print the makespan for irace."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    from rcpms_pa_vnd import (RCPMSInstance, population_annealing_rcpms,
                              evaluate_makespan)

    instance = RCPMSInstance(str(Path(args.instance).resolve()))
    params = {
        "max_time": args.time_limit,
        "max_iterations": float("inf"),
        "population_size": max(2, args.population_size),
        "t_initial": args.t_initial,
        "t_final": max(1e-6, min(args.t_final, args.t_initial / 2)),
        "cooling_rate": min(0.999, max(0.50, args.cooling_rate)),
        "mcmc_steps": max(1, args.mcmc_steps),
        "vnd_share": min(0.9, max(0.0, args.vnd_share)),
        "threads": max(1, args.workers),
        "seed": args.seed,
    }
    solution, makespan, _iterations = population_annealing_rcpms(instance, params)
    recomputed = evaluate_makespan(solution, instance)
    if recomputed != makespan:
        raise RuntimeError(f"internal validation mismatch: {makespan} != {recomputed}")
    print(f"{float(recomputed):.6f}")
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
