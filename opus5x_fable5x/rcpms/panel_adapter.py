"""Adapter that runs BS-EO or BS-EO+CEM under the common interface of the RCPMS panel driver."""
from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

FLAGS = {"--tau": ("tau", float), "--stall": ("stall", int),
         "--lpt-noise": ("lpt_noise", float),
         "--restart-incumbent": ("restart_incumbent", float),
         "--restart-pool": ("restart_pool", float),
         "--pool-cap": ("pool_cap", int), "--beta": ("beta", float),
         "--rho": ("rho", float), "--elite-cap": ("elite_cap", int),
         "--model-update-every": ("model_update_every", int)}


def load_params(path: str | None) -> dict:
    """Read solver constants from a parameters file in command-line form."""
    if not path:
        return {}
    tokens = shlex.split(Path(path).read_text(encoding="utf-8").strip())
    config = {}
    for flag, value in zip(tokens[::2], tokens[1::2]):
        if flag in FLAGS:
            name, cast = FLAGS[flag]
            config[name] = cast(value)
    return config


def main() -> int:
    """Solve one instance with the given seed and time limit and print the schedule and makespan as
    JSON.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--time-limit", type=float, required=True)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--method", choices=("bseo", "cem"), default="bseo")
    parser.add_argument("--params-file")
    args = parser.parse_args()

    from bseo_par import solve_parallel

    path = str(Path(args.instance).resolve())
    state, makespan = solve_parallel(path, args.time_limit, args.seed,
                                     max(1, args.workers), args.method,
                                     verbose=False,
                                     config=load_params(args.params_file) or None)
    machines = [[job for block in state.mseq[machine] for job in state.jobs[block]]
                for machine in range(len(state.mseq))]
    print(json.dumps({"method": args.method,
                      "machines": machines,
                      "makespan": int(makespan)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
