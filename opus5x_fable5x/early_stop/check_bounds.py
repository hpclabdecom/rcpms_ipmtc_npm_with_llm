"""Check the lower bounds of bounds.py against the campaign records of the paper.

For every benchmark instance, the bound must not exceed the best value recorded in
results/ (for SSP-NPM-I, the optimum proved by the exact method). The script also
counts the instances whose best value equals the bound, that is, the runs that the
target criterion would have stopped with an optimal schedule.

  python opus5x_fable5x/early_stop/check_bounds.py
"""
from __future__ import annotations

import csv
import glob
import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
RES = os.path.join(ROOT, "results")
PT = os.path.join(ROOT, "calmels_pt_brkga_git", "PT-FMS")
NPM_INST = os.path.join(ROOT, "calmels_pt_brkga_git", "ILS_SSP-NPM", "Heuristics", "instances")
sys.path.insert(0, HERE)


def _report(name, rows):
    """Print the number of instances, the violations and the instances whose best equals the bound."""
    bad = [r for r in rows if r[1] > r[2]]
    tight = sum(1 for r in rows if r[1] == r[2])
    print(f"{name}: {len(rows)} instances, bound > best: {len(bad)}, best = bound: {tight}")
    for r in bad[:5]:
        print("   violation", r)
    return not bad


def check_rcpms():
    """RCPMS-II: bound against the best makespan of the BS-EO and BS-EO+CEM campaigns."""
    sys.path.insert(0, os.path.join(ROOT, "opus5x_fable5x", "rcpms"))
    import bounds
    table = os.path.join(RES, "rcpms", "fable5", "full_16w_minipc", "structural_certificates_180.csv")
    rows = []
    for r in csv.DictReader(open(table)):
        path = os.path.join(PT, "RCPMS", "instance", "RCPMSII", r["stem"])
        rows.append((r["stem"], bounds.rcpms_bound(path), int(r["best"])))
    return _report("RCPMS-II", rows)


def check_ipmtc():
    """IPMTC-II: bound against the best makespan over the ten PR-EO v2 runs of each instance."""
    sys.path.insert(0, os.path.join(ROOT, "opus5x_fable5x", "ipmtc"))
    import bounds
    best = defaultdict(lambda: float("inf"))
    for r in csv.DictReader(open(os.path.join(RES, "ipmtc", "opus5", "full_44w_xeon", "runs_index.csv"))):
        best[r["stem"]] = min(best[r["stem"]], int(r["verified"]))
    files = {os.path.splitext(os.path.basename(p))[0]: p for p in
             glob.glob(os.path.join(PT, "IPMTC", "instance", "ipmtc-ii", "*", "*.PMTC"))}
    rows = [(s, bounds.ipmtc_bound(files[s]), v) for s, v in sorted(best.items())]
    return _report("IPMTC-II", rows)


def check_npm():
    """SSP-NPM: bounds against the proved optima of SSP-NPM-I and the best PX-EO values of SSP-NPM-II."""
    sys.path.insert(0, os.path.join(ROOT, "opus5x_fable5x", "npm", "heuristic solver"))
    import bounds
    ok = True
    exact = os.path.join(RES, "npm", "ssp-npm-set-i", "full_16w_minipc", "w16_3600")
    names = {int(os.path.basename(p).split("_")[0][3:]): p
             for p in glob.glob(os.path.join(NPM_INST, "SSP-NPM-I", "ins*.csv"))}
    for obj in ("fmax", "tft"):
        rows = []
        for line in open(os.path.join(exact, f"setI_{obj}_final.jsonl")):
            r = json.loads(line)
            if r.get("status") == "OPT":
                rows.append((r["instance"], bounds.npm_bound(names[r["instance"]], obj), r["best"]))
        ok &= _report(f"SSP-NPM-I {obj} (proved optima)", rows)
    for obj, folder in (("fmax", "makespan"), ("tft", "tft")):
        best = defaultdict(lambda: float("inf"))
        for p in glob.glob(os.path.join(RES, "npm", "ssp-npm-set-ii", "full_16w_minipc", folder, "px-eo6_*.json")):
            r = json.load(open(p))
            best[r["instance"]] = min(best[r["instance"]], r["value"])
        rows = [(n, bounds.npm_bound(os.path.join(NPM_INST, "SSP-NPM-II", n), obj), v)
                for n, v in sorted(best.items())]
        ok &= _report(f"SSP-NPM-II {obj}", rows)
    return ok


def main() -> int:
    """Run the three checks; the exit code is 1 if any bound exceeds a recorded value."""
    which = sys.argv[1:] or ["rcpms", "ipmtc", "npm"]
    ok = True
    for name in which:
        ok &= {"rcpms": check_rcpms, "ipmtc": check_ipmtc, "npm": check_npm}[name]()
        sys.modules.pop("bounds", None)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
