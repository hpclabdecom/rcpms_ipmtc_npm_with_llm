"""Wall-clock time of a run on a new instance, from its configuration.

The configuration is read from the instance file: (n, m, l) for RCPMS, (n, m, l, C)
for IPMTC, (m, j, t) for SSP-NPM. If it is one of the benchmark configurations, the
time is the budget of that group in the paper's campaigns. Otherwise the time is the
prediction of the fitted model of time_model.json; a configuration outside the range of
the benchmark groups is marked as an extrapolation. Every time is capped at 3600 s.

  python time_estimate.py rcpms <instance>
  python time_estimate.py npm <instance.csv> --obj fmax
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CAP_SECONDS = 3600.0
FEATURES = {"rcpms": ("n", "m", "l"), "ipmtc": ("n", "m", "l", "C"), "npm": ("m", "j", "t")}


def configuration(problem: str, path: str) -> dict:
    """Read the configuration values of an instance from the header of its file."""
    if problem == "rcpms":
        with open(path) as fh:
            n, m, l = (int(x) for x in fh.readline().split()[:3])
        return {"n": n, "m": m, "l": l}
    if problem == "ipmtc":
        with open(path) as fh:
            m, n, l, c = (int(x) for x in fh.readline().split()[:4])
        return {"n": n, "m": m, "l": l, "C": c}
    sys.path.insert(0, os.path.join(HERE, "..", "npm", "heuristic solver"))
    from fable_eval import parse
    inst = parse(path)
    return {"m": inst["m"], "j": inst["j"], "t": inst["t"]}


def estimate(problem: str, path: str, obj: str = "tft") -> dict:
    """Return the time of a run on the instance, with its source and the model's validation errors."""
    entry = json.load(open(os.path.join(HERE, "time_model.json"), encoding="utf-8"))[
        problem if problem != "npm" else f"npm_{obj}"]
    config = configuration(problem, path)
    values = [config[k] for k in FEATURES[problem]]
    key = "/".join(map(str, values))
    outside = [k for k, v in zip(FEATURES[problem], values)
               if not entry["range"][k][0] <= v <= entry["range"][k][1]]
    if key in entry["groups"]:
        seconds, source = float(entry["groups"][key]), "benchmark group"
    else:
        b = entry["coefficients"]
        seconds = math.exp(b[0] + sum(bi * math.log(v) for bi, v in zip(b[1:], values)))
        source = "model, extrapolated in " + ", ".join(outside) if outside else "model"
    return {
        "configuration": config,
        "seconds": round(min(seconds, CAP_SECONDS), 3),
        "uncapped_seconds": round(seconds, 3),
        "capped": seconds > CAP_SECONDS,
        "source": source,
        "reference_machine": entry["machine"],
        "model_leave_one_group_out": entry["leave_one_group_out"],
    }


def main(argv=None) -> int:
    """Command-line entry point: print the estimate for one instance."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("problem", choices=sorted(FEATURES))
    ap.add_argument("instance")
    ap.add_argument("--obj", default="tft", choices=["fmax", "tft"], help="SSP-NPM objective")
    args = ap.parse_args(argv)
    print(json.dumps(estimate(args.problem, args.instance, args.obj), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
