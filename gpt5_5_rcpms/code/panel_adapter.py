"""Adapter that runs CE-BCF (GPT-5.5) under the common interface of the RCPMS panel driver."""
from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

DEFAULTS = {"population": 24, "elite_frac": 0.25, "local_passes": 2,
            "smoothing": 0.25, "min_prob": 0.03}
FLAGS = {"--population": ("population", int), "--elite-frac": ("elite_frac", float),
         "--local-passes": ("local_passes", int), "--smoothing": ("smoothing", float),
         "--min-prob": ("min_prob", float)}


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

    from rcpms_ce_bcf import read_instance, run_ce_bcf

    inst = read_instance(str(Path(args.instance).resolve()))
    best, _stats = run_ce_bcf(inst=inst, time_limit=args.time_limit,
                              iterations=None, seed=args.seed,
                              workers=max(1, args.workers),
                              **load_params(args.params_file))
    schedule = best.schedule
    print(json.dumps({"method": "cebcf",
                      "permutation": list(schedule.sol),
                      "cut_start": list(schedule.cut_start),
                      "cut_end": list(schedule.cut_end),
                      "makespan": int(best.makespan)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
