#!/usr/bin/env python3
"""irace target runner of CE-BCF: solve one instance with the candidate configuration and print the
makespan.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from rcpms_ce_bcf import evaluate_schedule, read_instance, run_ce_bcf


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    """Parse the instance, seed, time limit and candidate parameters passed by irace."""
    parser = argparse.ArgumentParser(description="CE-BCF target runner for IRACE.")
    parser.add_argument("--instance", required=True, help="RCPMS instance file.")
    parser.add_argument("--zip-member", help="Optional member when --instance is a zip.")
    parser.add_argument("--seed", type=int, required=True, help="IRACE random seed.")
    parser.add_argument(
        "--time-limit",
        type=float,
        default=300.0,
        help="Seconds allowed for one candidate evaluation.",
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=None,
        help="Optional generation limit. Omit for time-limited calibration.",
    )
    parser.add_argument("--population", type=int, default=24)
    parser.add_argument("--elite-frac", type=float, default=0.25)
    parser.add_argument("--local-passes", type=int, default=2)
    parser.add_argument("--smoothing", type=float, default=0.25)
    parser.add_argument("--min-prob", type=float, default=0.03)
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Workers inside one solver call. Keep 1 when IRACE itself is parallel.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run CE-BCF once and print the makespan for irace."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    instance_path = Path(args.instance)
    inst = read_instance(str(instance_path), zip_member=args.zip_member)
    time_limit = args.time_limit if args.time_limit > 0 else None
    best, _stats = run_ce_bcf(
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
        raise RuntimeError(f"internal validation mismatch: {best.makespan} != {recomputed.makespan}")
    print(f"{float(best.makespan):.6f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
