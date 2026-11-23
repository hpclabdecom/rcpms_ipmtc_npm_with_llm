from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
ROOT = _HERE.parent.parent
_CAMPAIGN = ROOT / "results" / "ipmtc" / "opus5" / "full_44w_xeon"
# the 50/100-job runs and the 200-job runs of the same campaign (same protocol hash) live in two folders
RESULTS = [_CAMPAIGN / "ipmtc_10runs", _CAMPAIGN / "ipmtc_10runs_200jobs"]

Group = Tuple[int, int, int]

PUBLISHED: Dict[Group, Tuple[Tuple[float, float, float],
                             Tuple[float, float, float]]] = {
    (3, 50, 30):  ((1333.37, 1362.47, 61.11),   (1272.67, 1297.64, 108.77)),
    (3, 50, 40):  ((1512.57, 1531.90, 84.89),   (1447.43, 1472.86, 99.02)),
    (4, 50, 30):  ((994.83, 1017.15, 26.74),    (934.40, 956.75, 109.59)),
    (4, 50, 40):  ((1033.12, 1054.31, 36.10),   (984.40, 1005.38, 101.60)),
    (5, 50, 30):  ((808.52, 824.70, 13.85),     (750.62, 771.11, 103.13)),
    (5, 50, 40):  ((769.77, 788.42, 18.04),     (735.03, 754.83, 107.66)),
    (4, 100, 30): ((2179.80, 2208.43, 185.27),  (1869.80, 1898.28, 250.05)),
    (4, 100, 40): ((2698.33, 2733.59, 297.34),  (2341.12, 2370.29, 293.13)),
    (5, 100, 30): ((1743.83, 1766.46, 89.71),   (1487.97, 1511.23, 246.64)),
    (5, 100, 40): ((2237.43, 2269.39, 154.31),  (1922.27, 1949.18, 289.20)),
    (6, 100, 30): ((1497.82, 1520.69, 49.78),   (1247.28, 1268.84, 249.19)),
    (6, 100, 40): ((1930.17, 1958.68, 84.58),   (1627.33, 1653.40, 285.96)),
    (7, 100, 30): ((1237.33, 1257.34, 29.67),   (1039.35, 1056.75, 237.70)),
    (7, 100, 40): ((1749.20, 1779.50, 52.93),   (1466.90, 1488.83, 273.17)),
    (6, 200, 30): ((2932.23, 2961.92, 1780.59), (2386.22, 2416.86, 710.80)),
    (6, 200, 40): ((3539.23, 3574.86, 2524.16), (2894.43, 2925.74, 837.56)),
    (7, 200, 30): ((2410.75, 2438.57, 1078.50), (1945.93, 1970.65, 698.25)),
    (7, 200, 40): ((3178.30, 3217.27, 1711.91), (2598.27, 2626.08, 810.83)),
    (8, 200, 30): ((2245.20, 2273.57, 658.84),  (1789.12, 1812.00, 690.32)),
    (8, 200, 40): ((2752.63, 2788.63, 1011.76), (2226.25, 2252.77, 813.71)),
    (9, 200, 30): ((1880.13, 1902.56, 410.69),  (1508.60, 1527.72, 712.96)),
    (9, 200, 40): ((2346.20, 2373.00, 678.48),  (1887.85, 1911.22, 845.76)),
    (10, 200, 30): ((1827.12, 1849.48, 297.65), (1431.25, 1451.02, 716.91)),
    (10, 200, 40): ((2008.93, 2081.30, 466.01), (1632.55, 1651.54, 826.79)),
}

_STEM = re.compile(r"_m=(\d+)_n=(\d+)_l=(\d+)_")
RUNS = 10
PER_GROUP = 60


def collect() -> Tuple[Dict[Group, List[List[int]]], Dict[Group, List[float]]]:
    runs: Dict[str, List[int]] = defaultdict(list)
    usage: Dict[str, List[float]] = defaultdict(list)
    for folder in RESULTS:
      if not folder.is_dir():
        continue
      for name in os.listdir(folder):
        if not name.endswith(".json") or name.startswith("protocol"):
            continue
        data = json.loads((folder / name).read_text(encoding="utf-8"))
        stem = Path(data["instance"].replace("\\", "/")).stem
        runs[stem].append(int(data.get("verified_makespan", data["makespan"])))
        budget = data.get("pt_budget_seconds") or 0.0
        if budget:
            usage[stem].append(100.0 * data["wall_seconds"] / budget)
    grouped: Dict[Group, List[List[int]]] = defaultdict(list)
    used: Dict[Group, List[float]] = defaultdict(list)
    for stem, values in runs.items():
        match = _STEM.search(stem)
        key = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
        grouped[key].append(values)
        used[key].extend(usage.get(stem, []))
    return dict(grouped), dict(used)


def finished(grouped) -> List[Group]:
    return [g for g in sorted(PUBLISHED, key=lambda k: (k[1], k[0], k[2]))
            if len(grouped.get(g, [])) == PER_GROUP
            and all(len(v) == RUNS for v in grouped[g])]


def stats(grouped, group) -> Tuple[float, float]:
    members = grouped[group]
    return (statistics.mean(min(v) for v in members),
            statistics.mean(x for v in members for x in v))


def rows(grouped) -> List[dict]:
    out = []
    for group in finished(grouped):
        brkga, pt = PUBLISHED[group]
        s, mu = stats(grouped, group)
        out.append({"group": group, "brkga": brkga[:2], "pt": pt[:2],
                    "preo": (s, mu)})
    return out


def best_of(row, index) -> List[str]:
    present = {m: row[m][index] for m in ("brkga", "pt", "preo")}
    low = min(present.values())
    return [m for m, v in present.items() if abs(v - low) < 0.005]


LABEL = {"brkga": "BRKGA", "pt": "PT", "preo": "PR-EO v2"}
AUTHOR = {"brkga": r"\citet{soares2020}", "pt": r"\citet{almeida2025}",
          "preo": "Opus 5"}


def console() -> None:
    grouped, used = collect()
    table = rows(grouped)
    done = finished(grouped)
    print(f"\nIPMTC-II: {len(done)} of 24 groups complete "
          f"({len(done) * PER_GROUP} instances, {len(done) * PER_GROUP * RUNS} runs)")
    missing = [g for g in PUBLISHED if g not in done]
    if missing:
        sizes = sorted({g[1] for g in missing})
        print(f"  pending: {len(missing)} groups at n = {sizes}")
    allused = [x for g in done for x in used.get(g, [])]
    if allused:
        print(f"  budget usage {statistics.mean(allused):.1f}% "
              f"(min {min(allused):.1f}%, max {max(allused):.1f}%)")
    print(f"\n{'m':>3s}{'n':>5s}{'l':>4s} | {'BRKGA S*':>10s}{'mu':>10s}"
          f" | {'PT S*':>10s}{'mu':>10s} | {'PR-EO v2 S*':>12s}{'mu':>10s}")
    wins = defaultdict(lambda: [0, 0])
    for row in table:
        bs, bm = best_of(row, 0), best_of(row, 1)
        for m in bs:
            wins[m][0] += 1
        for m in bm:
            wins[m][1] += 1
        line = "{:>3d}{:>5d}{:>4d} ".format(*row["group"])
        for m in ("brkga", "pt", "preo"):
            s, mu = row[m]
            line += (f"| {('*' if m in bs else ' ')}{s:9.2f}"
                     f"{('*' if m in bm else ' ')}{mu:9.2f} ")
        print(line)
    print()
    for m in ("brkga", "pt", "preo"):
        print(f"  {LABEL[m]:9s} S* {wins[m][0]:2d}/{len(table)}   mu {wins[m][1]:2d}/{len(table)}")
    gaps = [100 * (r["preo"][0] - r["pt"][0]) / r["pt"][0] for r in table]
    gmu = [100 * (r["preo"][1] - r["pt"][1]) / r["pt"][1] for r in table]
    print(f"\n  PR-EO v2 vs PT: S* {statistics.mean(gaps):+.2f}% "
          f"(best {min(gaps):+.2f}%), mu {statistics.mean(gmu):+.2f}%")
    for n in sorted({g[1] for g in done}):
        sub = [r for r in table if r["group"][1] == n]
        g = [100 * (r["preo"][0] - r["pt"][0]) / r["pt"][0] for r in sub]
        print(f"    n={n:3d}: {statistics.mean(g):+.2f}% over {len(sub)} groups")


def main(argv: Optional[Sequence[str]] = None) -> int:
    argparse.ArgumentParser(description="S* and mu per (m, n, l) group of IPMTC-II against the published PT values.").parse_args(argv)
    console()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
