"""Adapter that runs PA+VND (Gemini 3.1) under the common interface of the RCPMS panel driver."""
from __future__ import annotations

import argparse
import json
import multiprocessing
import shlex
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT))

DEFAULTS = {"population_size": 20, "t_initial": 100.0, "t_final": 0.1,
            "cooling_rate": 0.90, "mcmc_steps": 500, "vnd_share": 0.20}
FLAGS = {"--population-size": ("population_size", int),
         "--t-initial": ("t_initial", float), "--t-final": ("t_final", float),
         "--cooling-rate": ("cooling_rate", float),
         "--mcmc-steps": ("mcmc_steps", int), "--vnd-share": ("vnd_share", float)}


def load_params(path: str | None) -> dict:
    """Read the irace configuration from a parameters file in command-line form over the defaults.
    """
    params = dict(DEFAULTS)
    if not path:
        return params
    tokens = shlex.split(Path(path).read_text(encoding="utf-8").strip())
    for flag, value in zip(tokens[::2], tokens[1::2]):
        if flag in FLAGS:
            name, cast = FLAGS[flag]
            params[name] = cast(value)
    return params


def main() -> int:
    """Solve one instance with the given seed and time limit and print the schedule and makespan as
    JSON.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--time-limit", type=float, required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--params-file")
    args = parser.parse_args()

    from rcpms_pa_vnd import RCPMSInstance, population_annealing_rcpms

    instance = RCPMSInstance(str(Path(args.instance).resolve()))
    params = dict(load_params(args.params_file))
    params.update({"max_time": args.time_limit, "max_iterations": float("inf"),
                   "threads": max(1, args.workers), "seed": args.seed})
    solution, makespan, _iterations = population_annealing_rcpms(instance, params)
    print(json.dumps({"method": "pavnd",
                      "machines": [list(map(int, machine)) for machine in solution],
                      "makespan": int(makespan)}))
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
