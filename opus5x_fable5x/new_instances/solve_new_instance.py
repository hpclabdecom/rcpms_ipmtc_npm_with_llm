"""Run BS-EO, BS-EO+CEM, PR-EO v2 or PX-EO on a new instance with a time set by its configuration.

These runs were not part of the paper. The campaigns of the paper gave every
instance the budget of its group, fixed in advance. This script applies the same
rule to instances outside the benchmarks: time_estimate.py reads the configuration of
the instance and returns the budget of its group, or the prediction of the time
model fitted on those budgets (time_model.json), capped at 3600 s. The solver of the
campaign then runs unchanged with that fixed time, and the returned schedule is
re-evaluated.

The record also gives the lower bound of the instance (bounds.py) and whether the
value reaches it, in which case the schedule is optimal.

  python solve_new_instance.py rcpms <instance> [--method cem]
  python solve_new_instance.py ipmtc <instance>
  python solve_new_instance.py npm <instance.csv> --obj fmax
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SOLVER_DIRS = {
    "rcpms": os.path.join(HERE, "..", "rcpms"),
    "ipmtc": os.path.join(HERE, "..", "ipmtc"),
    "npm": os.path.join(HERE, "..", "npm", "heuristic solver"),
}
SEED = 20260801
NPM_SEED = 20260910

sys.path.insert(0, HERE)


@contextlib.contextmanager
def _stdout_to_stderr():
    """Send the progress lines that solver processes print to stderr, so that stdout holds only the record."""
    sys.stdout.flush()
    saved = os.dup(1)
    os.dup2(2, 1)
    try:
        yield
    finally:
        sys.stdout.flush()
        os.dup2(saved, 1)
        os.close(saved)


def _run_rcpms(args, budget, run_seed):
    """Solve an RCPMS instance with bseo_par.solve_parallel and return (value, schedule)."""
    from bseo_par import solve_parallel
    from rcpms_core import load_instance, evaluate
    state, _ = solve_parallel(args.instance, budget, run_seed, args.workers, args.method, verbose=False)
    perm, cs, ce = state.compose()
    value = evaluate(perm, cs, ce, load_instance(args.instance))
    return value, {"permutation": list(perm), "cut_start": list(cs), "cut_end": list(ce)}


def _run_ipmtc(args, budget, run_seed):
    """Solve an IPMTC instance with ipmtc_pool.solve_pool and return (value, schedule)."""
    from ipmtc_pool import solve_pool
    from ipmtc_core import load_instance, machine_cost, validate_sequences
    result = solve_pool(args.instance, budget=budget, run_seed=run_seed, workers=args.workers)
    inst = load_instance(args.instance)
    seqs = [list(entry["jobs"]) for entry in result["machine_schedules"]]
    validate_sequences(seqs, inst, require_nonempty=False)
    return max(machine_cost(s, inst) for s in seqs), {"machine_sequences": seqs}


def _run_npm(args, budget, run_seed):
    """Solve an SSP-NPM instance with pxeo6.run_parallel and return (value, schedule)."""
    import pxeo6
    from fable_eval import parse, evaluate
    _, seqs, _ = pxeo6.run_parallel(args.instance, args.obj, budget, args.workers,
                                    seed=run_seed, verbose=False)
    value = evaluate(parse(args.instance), seqs)[args.obj]
    return value, {"machine_sequences": [list(s) for s in seqs]}


def main(argv=None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("problem", choices=sorted(SOLVER_DIRS))
    ap.add_argument("instance")
    ap.add_argument("--method", default="bseo", choices=["bseo", "cem"],
                    help="RCPMS only: BS-EO (bseo) or BS-EO+CEM (cem)")
    ap.add_argument("--obj", default="tft", choices=["fmax", "tft"],
                    help="SSP-NPM only: makespan (fmax) or total flow time (tft)")
    ap.add_argument("--workers", type=int, default=os.cpu_count(), help="cooperative workers")
    ap.add_argument("--run", type=int, default=1,
                    help="run number; the seed follows the campaign rule (master mod 100000 + run)")
    ap.add_argument("--seconds", type=float, default=None,
                    help="use this time instead of the estimate (capped at 3600 s)")
    ap.add_argument("--output", default=None, help="JSON file of the result")
    args = ap.parse_args(argv)

    import time_estimate
    import bounds
    args.instance = os.path.abspath(args.instance)
    sys.path.insert(0, os.path.abspath(SOLVER_DIRS[args.problem]))
    est = time_estimate.estimate(args.problem, args.instance, args.obj)
    budget = est["seconds"] if args.seconds is None else min(args.seconds, time_estimate.CAP_SECONDS)
    lower_bound = {"rcpms": lambda: bounds.rcpms_bound(args.instance),
                   "ipmtc": lambda: bounds.ipmtc_bound(args.instance),
                   "npm": lambda: bounds.npm_bound(args.instance, args.obj)}[args.problem]()

    run_seed = (NPM_SEED if args.problem == "npm" else SEED) % 100000 + args.run
    runner = {"rcpms": _run_rcpms, "ipmtc": _run_ipmtc, "npm": _run_npm}[args.problem]
    start = time.time()
    with _stdout_to_stderr():
        value, schedule = runner(args, budget, run_seed)
    wall = time.time() - start

    record = {
        "problem": args.problem,
        "method": {"rcpms": {"bseo": "BS-EO", "cem": "BS-EO+CEM"}[args.method],
                   "ipmtc": "PR-EO v2", "npm": "PX-EO"}[args.problem],
        "objective": {"rcpms": "makespan", "ipmtc": "makespan", "npm": args.obj}[args.problem],
        "instance": args.instance,
        "value": value,
        "lower_bound": lower_bound,
        "optimal_certified": lower_bound is not None and value <= lower_bound,
        "seconds": budget,
        "seconds_source": "given (--seconds)" if args.seconds is not None else est["source"],
        "time_estimate": est,
        "wall_seconds": round(wall, 3),
        "workers": args.workers,
        "run": args.run,
        "seed": run_seed,
        "schedule": schedule,
        "used_in_paper": False,
    }
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            json.dump(record, fh, indent=1)
    print(json.dumps({k: v for k, v in record.items() if k != "schedule"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
