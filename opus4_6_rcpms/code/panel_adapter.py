"""Adapter that runs GRASP-PT/AC (Opus 4.6) under the common interface of the RCPMS panel driver."""
from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

DEFAULTS = {"n_replicas": 20, "mcl": 500, "ptl": 400,
            "temp_init": 0.1, "temp_fim": 0.5, "vnd_delta": 10}
FLAGS = {"--n_replicas": ("n_replicas", int), "--mcl": ("mcl", int),
         "--ptl": ("ptl", int), "--temp_init": ("temp_init", float),
         "--temp_fim": ("temp_fim", float), "--vnd_delta": ("vnd_delta", int)}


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

    import grasp_pt_rcpms as g

    loader = getattr(g, "load_instance", None) or getattr(g, "read_instance")
    inst = loader(str(Path(args.instance).resolve()))
    best_sol, best_ms = g.parallel_tempering(inst, max_time=args.time_limit,
                                             max_iter=None, seed=args.seed,
                                             verbose=False,
                                             workers=max(1, args.workers),
                                             **load_params(args.params_file))
    print(json.dumps({"method": "grasppt",
                      "machines": [list(map(int, machine)) for machine in best_sol],
                      "makespan": int(best_ms)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
