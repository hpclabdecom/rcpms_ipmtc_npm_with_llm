"""Fit the time model used to run the solvers on new instances.

The campaigns of the paper give every run a fixed budget per instance configuration:
* RCPMS-II, (n, m, l): the PT group times, from the PT execution logs
  (opus5x_fable5x/rcpms/reference/pt_reference_rcpms_ii.csv, per instance);
* IPMTC-II, (n, m, l, C): the PT group times, from the PT execution logs
  (opus5x_fable5x/ipmtc/reference/pt_reference_ipmtc_ii.csv, per instance);
* SSP-NPM, (m, j, t) and objective: the fixed group allowances of PX-EO for
  SSP-NPM-I and SSP-NPM-II (campanha_final.ALLOW_I_*, campanha_setII.GRUPO_*).

For each problem (and objective), this script writes the group statistics
(time_tables/*.csv: instances, mean, median, standard deviation, quartiles,
coefficient of variation) and fits ln(group mean time) = b0 + sum_i b_i ln(x_i) over
the configuration values x_i. The fit is checked by leaving one group out at a time:
the relative error of the prediction for the left-out group, and for each of its
instances. Coefficients, ranges and errors are stored in time_model.json.

  python fit_time_model.py           # write time_model.json and time_tables/
  python fit_time_model.py --check   # recompute and compare with the stored files
"""
from __future__ import annotations

import argparse
import ast
import csv
import io
import json
import math
import os
import statistics as st
import sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OURS = os.path.dirname(HERE)
MODEL = os.path.join(HERE, "time_model.json")
TABLES = os.path.join(HERE, "time_tables")

MACHINES = {
    "rcpms": "mini-PC, AMD Ryzen 7 5700, 16 workers (budgets: PT group times)",
    "ipmtc": "Xeon E5-2696 v4, 44 workers (budgets: PT group times)",
    "npm": "mini-PC, AMD Ryzen 7 5700, 16 workers (budgets: fixed PX-EO group allowances)",
}


def _literal(path: str, name: str):
    """Return the literal value assigned to a module-level name in a Python file, without importing it."""
    tree = ast.parse(open(path, encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise KeyError(f"{name} not found in {path}")


def _pt_instances(relpath: str, keys):
    """Return (configuration, PT mean time) per instance from a PT reference table."""
    rows = csv.DictReader(open(os.path.join(OURS, relpath), encoding="utf-8"))
    return [(tuple(int(r[k]) for k in keys), float(r["pt_time_mean"])) for r in rows]


def _npm_groups(obj: str):
    """Return (configuration, allowance, instances per group) of the SSP-NPM groups for an objective."""
    folder = os.path.join(OURS, "npm", "heuristic solver")
    set2 = _literal(os.path.join(folder, "campanha_setII.py"), "GRUPO_FMAX" if obj == "fmax" else "GRUPO_TFT")
    set1 = _literal(os.path.join(folder, "campanha_final.py"), "ALLOW_I_FMAX" if obj == "fmax" else "ALLOW_I_TFT")
    return ([(tuple(k), float(v[3]), 80) for k, v in sorted(set2.items())]
            + [(tuple(k), float(v), 20) for k, v in sorted(set1.items())])


def _stats(times):
    """Summary statistics of a list of times."""
    a = np.array(times)
    return {"instances": len(times), "mean": round(float(a.mean()), 3),
            "median": round(float(np.median(a)), 3),
            "sd": round(float(a.std(ddof=1)), 3) if len(times) > 1 else 0.0,
            "q1": round(float(np.quantile(a, 0.25)), 3), "q3": round(float(np.quantile(a, 0.75)), 3),
            "cv": round(float(a.std(ddof=1) / a.mean()), 4) if len(times) > 1 else 0.0}


def _fit(keys, groups, instances=None):
    """Fit the log-log model on the group means; return coefficients and leave-one-group-out errors."""
    configs = sorted(groups)
    X = np.array([[1.0] + [math.log(v) for v in c] for c in configs])
    y = np.array([math.log(groups[c]) for c in configs])
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    resid = y - X @ beta
    r2 = 1.0 - float((resid ** 2).sum() / ((y - y.mean()) ** 2).sum())
    g_err, i_err = [], []
    for i, c in enumerate(configs):
        keep = np.ones(len(configs), bool)
        keep[i] = False
        b = np.linalg.lstsq(X[keep], y[keep], rcond=None)[0]
        pred = math.exp(float(X[i] @ b))
        g_err.append(abs(pred / groups[c] - 1.0))
        if instances is not None:
            i_err += [abs(pred / t - 1.0) for k, t in instances if k == c]
    out = {
        "features": list(keys),
        "coefficients": [round(float(v), 6) for v in beta],
        "r2_groups": round(r2, 4),
        "range": {k: [min(c[j] for c in configs), max(c[j] for c in configs)] for j, k in enumerate(keys)},
        "leave_one_group_out": {"group_median_relerr": round(st.median(g_err), 4),
                                "group_max_relerr": round(max(g_err), 4)},
    }
    if instances is not None:
        out["leave_one_group_out"].update(
            instance_median_relerr=round(st.median(i_err), 4),
            instance_p90_relerr=round(float(np.quantile(np.array(i_err), 0.9)), 4))
    return out


def build():
    """Return the model dictionary and the group tables as CSV text."""
    model, tables = {}, {}
    for prob, rel, keys in (("rcpms", "rcpms/reference/pt_reference_rcpms_ii.csv", ("n", "m", "l")),
                            ("ipmtc", "ipmtc/reference/pt_reference_ipmtc_ii.csv", ("n", "m", "l", "C"))):
        inst = _pt_instances(rel, keys)
        per = defaultdict(list)
        for k, t in inst:
            per[k].append(t)
        rows = [dict(zip(keys, k), **_stats(v)) for k, v in sorted(per.items())]
        means = {k: st.mean(v) for k, v in per.items()}
        entry = _fit(keys, means, inst)
        entry.update(source=rel, machine=MACHINES[prob],
                     groups={"/".join(map(str, k)): round(v, 3) for k, v in sorted(means.items())})
        model[prob] = entry
        tables[prob] = rows
    for obj in ("fmax", "tft"):
        keys = ("m", "j", "t")
        data = _npm_groups(obj)
        means = {k: v for k, v, _ in data}
        entry = _fit(keys, means)
        entry.update(source="npm/heuristic solver: campanha_setII.GRUPO_* (SSP-NPM-II), "
                            "campanha_final.ALLOW_I_* (SSP-NPM-I)",
                     machine=MACHINES["npm"],
                     groups={"/".join(map(str, k)): v for k, v in sorted(means.items())})
        model[f"npm_{obj}"] = entry
        tables[f"npm_{obj}"] = [dict(zip(keys, k), instances=n, allowance=v) for k, v, n in data]
    texts = {}
    for name, rows in tables.items():
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        texts[name] = buf.getvalue()
    return model, texts


def main(argv=None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="compare with the stored files")
    args = ap.parse_args(argv)
    model, texts = build()
    model_text = json.dumps(model, indent=1) + "\n"
    if args.check:
        ok = open(MODEL, encoding="utf-8").read() == model_text
        for name, text in texts.items():
            ok &= open(os.path.join(TABLES, f"{name}.csv"), encoding="utf-8").read() == text
        print("time model and tables match the repository data" if ok else "MISMATCH")
        return 0 if ok else 1
    os.makedirs(TABLES, exist_ok=True)
    open(MODEL, "w", encoding="utf-8", newline="\n").write(model_text)
    for name, text in texts.items():
        open(os.path.join(TABLES, f"{name}.csv"), "w", encoding="utf-8", newline="\n").write(text)
    for name, entry in model.items():
        e = entry["leave_one_group_out"]
        print(f"{name:10s} groups {len(entry['groups']):3d}  R2 {entry['r2_groups']:.3f}  "
              f"left-out group error: median {e['group_median_relerr']:.3f}, max {e['group_max_relerr']:.3f}"
              + (f"; instance error: median {e['instance_median_relerr']:.3f}, p90 {e['instance_p90_relerr']:.3f}"
                 if "instance_median_relerr" in e else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
