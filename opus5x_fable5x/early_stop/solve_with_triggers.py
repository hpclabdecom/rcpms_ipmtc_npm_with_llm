"""Run BS-EO, BS-EO+CEM, PR-EO v2 or PX-EO on one instance with stopping criteria.

These versions were not used in the paper: the campaigns of the paper give every run
the full a priori budget (the PT group times for RCPMS and IPMTC, the fixed group
allowances for SSP-NPM-II). They are meant for new instances, for which no budget is
known in advance.

The campaign solvers run unchanged (see triggers.py for how the stop is obtained).
Each run can stop for one of three reasons:

* target: the shared incumbent reached the target, by default a lower bound of the
  instance (bounds.py); the schedule is then optimal;
* stagnation: no improvement for --stall seconds (or for --stall-frac of the
  budget), counted from the first value published by the workers;
* time: the budget ran out.

Output: one JSON record with the re-evaluated value, the schedule, the stop reason,
the stop time, the time at which the best value was first published, the bound, and
the improvement trajectory of the shared incumbent.

Examples (from the repository root):

  python opus5x_fable5x/early_stop/solve_with_triggers.py rcpms <instance> --budget 60 --workers 8
  python opus5x_fable5x/early_stop/solve_with_triggers.py rcpms <instance> --method cem --stall 10
  python opus5x_fable5x/early_stop/solve_with_triggers.py ipmtc <instance> --budget 120 --stall-frac 0.1
  python opus5x_fable5x/early_stop/solve_with_triggers.py npm <instance.csv> --obj tft --budget 60
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SOLVER_DIRS = {
    "rcpms": os.path.join(HERE, "..", "rcpms"),
    "ipmtc": os.path.join(HERE, "..", "ipmtc"),
    "npm": os.path.join(HERE, "..", "npm", "heuristic solver"),
}
ENV_PROBLEM = "SSP_TRIGGERS_PROBLEM"

sys.path.insert(0, HERE)
import triggers  # noqa: E402



def observe(problem: str) -> None:
    """Add the observations specific to a solver (IPMTC: the solution offered after each round)."""
    if problem == "ipmtc":
        import ipmtc_pool
        triggers.watch(ipmtc_pool.Hooks, "offer", lambda hooks, solution: solution.makespan)


if os.environ.get(ENV_PROBLEM) in SOLVER_DIRS:
    sys.path.insert(0, os.path.abspath(SOLVER_DIRS[os.environ[ENV_PROBLEM]]))
    if triggers.install_from_env():
        observe(os.environ[ENV_PROBLEM])

SEED = 20260801
NPM_SEED = 20260910


def _run_rcpms(args, run_seed):
    """Solve an RCPMS instance with bseo_par.solve_parallel and return (value, schedule)."""
    from bseo_par import solve_parallel
    from rcpms_core import load_instance, evaluate
    state, _ = solve_parallel(args.instance, args.budget, run_seed, args.workers,
                              args.method, verbose=False)
    inst = load_instance(args.instance)
    perm, cs, ce = state.compose()
    value = evaluate(perm, cs, ce, inst)
    return value, {"permutation": list(perm), "cut_start": list(cs), "cut_end": list(ce)}


def _run_ipmtc(args, run_seed):
    """Solve an IPMTC instance with ipmtc_pool.solve_pool and return (value, schedule)."""
    from ipmtc_pool import solve_pool
    from ipmtc_core import load_instance, machine_cost, validate_sequences
    result = solve_pool(args.instance, budget=args.budget, run_seed=run_seed,
                        workers=args.workers)
    inst = load_instance(args.instance)
    seqs = [list(entry["jobs"]) for entry in result["machine_schedules"]]
    validate_sequences(seqs, inst, require_nonempty=False)
    value = max(machine_cost(s, inst) for s in seqs)
    return value, {"machine_sequences": seqs}


def _run_npm(args, run_seed):
    """Solve an SSP-NPM instance with pxeo6.run_parallel and return (value, schedule)."""
    import pxeo6
    from fable_eval import parse, evaluate
    _, seqs, _ = pxeo6.run_parallel(args.instance, args.obj, args.budget, args.workers,
                                    seed=run_seed, verbose=False)
    value = evaluate(parse(args.instance), seqs)[args.obj]
    return value, {"machine_sequences": [list(s) for s in seqs]}


def _bound(args):
    """Return the lower bound of the instance for the chosen problem and objective."""
    import bounds
    if args.problem == "rcpms":
        return bounds.rcpms_bound(args.instance)
    if args.problem == "ipmtc":
        return bounds.ipmtc_bound(args.instance)
    return bounds.npm_bound(args.instance, args.obj)


def main(argv=None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("problem", choices=sorted(SOLVER_DIRS))
    ap.add_argument("instance")
    ap.add_argument("--method", default="bseo", choices=["bseo", "cem"],
                    help="RCPMS only: BS-EO (bseo) or BS-EO+CEM (cem)")
    ap.add_argument("--obj", default="tft", choices=["fmax", "tft"],
                    help="SSP-NPM only: makespan (fmax) or total flow time (tft)")
    ap.add_argument("--budget", type=float, default=60.0, help="wall-clock budget in seconds")
    ap.add_argument("--workers", type=int, default=os.cpu_count(),
                    help="cooperative workers (at least 2)")
    ap.add_argument("--run", type=int, default=1,
                    help="run number; the seed follows the campaign rule (master mod 100000 + run)")
    ap.add_argument("--target", default="bound",
                    help="'bound' (lower bound of the instance), 'none', or a number")
    ap.add_argument("--stall", type=float, default=None,
                    help="stop after this many seconds without improvement")
    ap.add_argument("--stall-frac", type=float, default=None,
                    help="stop after this fraction of the budget without improvement")
    ap.add_argument("--output", default=None, help="JSON file of the result")
    args = ap.parse_args(argv)
    if args.workers < 2:
        ap.error("the stopping criteria observe the shared incumbent: use --workers 2 or more")
    if args.stall is not None and args.stall_frac is not None:
        ap.error("give --stall or --stall-frac, not both")
    stall = args.stall if args.stall_frac is None else args.stall_frac * args.budget

    args.instance = os.path.abspath(args.instance)
    os.environ[ENV_PROBLEM] = args.problem
    sys.path.insert(0, os.path.abspath(SOLVER_DIRS[args.problem]))

    t_bound = triggers.real_time()
    lower_bound = _bound(args)
    bound_seconds = triggers.real_time() - t_bound
    if args.target == "bound":
        target = lower_bound
    elif args.target == "none":
        target = None
    else:
        target = float(args.target)

    master = NPM_SEED if args.problem == "npm" else SEED
    run_seed = master % 100000 + args.run
    run_dir = tempfile.mkdtemp(prefix="ssp_triggers_")
    triggers.prepare(run_dir, target, offset=args.budget + 3600.0)
    observe(args.problem)

    start = triggers.real_time()
    monitor = triggers.Monitor(run_dir, start, stall)
    monitor.start()
    runner = {"rcpms": _run_rcpms, "ipmtc": _run_ipmtc, "npm": _run_npm}[args.problem]
    try:
        value, schedule = runner(args, run_seed)
        end = triggers.real_time()
    finally:
        monitor.stop()

    record = {
        "problem": args.problem,
        "method": {"rcpms": {"bseo": "BS-EO", "cem": "BS-EO+CEM"}[args.method],
                   "ipmtc": "PR-EO v2", "npm": "PX-EO"}[args.problem],
        "objective": {"rcpms": "makespan", "ipmtc": "makespan", "npm": args.obj}[args.problem],
        "instance": args.instance,
        "value": value,
        "budget_seconds": args.budget,
        "workers": args.workers,
        "run": args.run,
        "seed": run_seed,
        "stall_seconds": stall,
        "bound_seconds": round(bound_seconds, 3),
    }
    try:
        record.update(triggers.summarize(run_dir, start, end, value, target, lower_bound))
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)
    record["schedule"] = schedule
    record["used_in_paper"] = False
    text = json.dumps(record, indent=1)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text)
    print(json.dumps({k: v for k, v in record.items() if k not in ("schedule", "trajectory")},
                     indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
