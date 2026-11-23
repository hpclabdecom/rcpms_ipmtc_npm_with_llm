from __future__ import annotations

import argparse
import csv
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Sequence, Set, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CALIB = ROOT / "calibration_instances"
sys.path.insert(0, str(CALIB))
from make_training_split import FIELDS, allocate, ipmtc_inventory, rcpms_inventory  # noqa: E402

SEED = 20261015
FRACTION = 0.10
POPULATION = {"rcpms": 180, "ipmtc": 1440}

TARGET = {"rcpms": HERE / "rcpms", "ipmtc": HERE / "ipmtc"}
MANIFEST = {"rcpms": TARGET["rcpms"] / "manifest_rcpms.csv",
            "ipmtc": TARGET["ipmtc"] / "manifest_ipmtc.csv"}
EXCLUDED = {
    "rcpms": [CALIB / "rcpms" / "manifest_rcpms.csv", CALIB / "rcpms" / "pt" / "manifest_rcpms.csv"],
    "ipmtc": [CALIB / "ipmtc" / "manifest_ipmtc.csv", CALIB / "ipmtc" / "pt" / "manifest_ipmtc.csv"],
}


def excluded(problem: str) -> Set[str]:
    out: Set[str] = set()
    for m in EXCLUDED[problem]:
        with m.open(encoding="utf-8") as handle:
            out |= {row["stem"] for row in csv.DictReader(handle)}
    return out


def draw_cells(records: Sequence[dict], total: int, seed: int) -> List[dict]:
    cells: Dict[Tuple[int, str], List[dict]] = defaultdict(list)
    for rec in records:
        cells[(rec["n"], rec["band"])].append(rec)
    for key in cells:
        cells[key].sort(key=lambda r: r["stem"])
    quota = allocate(cells, total)
    rng = random.Random(seed)
    picked: List[dict] = []
    for key in sorted(cells):
        picked.extend(rng.sample(cells[key], quota[key]))
    picked.sort(key=lambda r: (r["n"], r["band"], r["stem"]))
    return picked


def draw(problem: str) -> Tuple[List[dict], List[dict], Set[str]]:
    inv = rcpms_inventory() if problem == "rcpms" else ipmtc_inventory()
    if len(inv) != POPULATION[problem]:
        raise SystemExit(f"unexpected {problem} inventory: {len(inv)} instances")
    ex = excluded(problem)
    pool = [r for r in inv if r["stem"] not in ex]
    picked = draw_cells(pool, round(len(inv) * FRACTION), SEED)
    return picked, inv, ex


def row_of(problem: str, rec: dict) -> dict:
    source = rec["path"].relative_to(ROOT / "calmels_pt_git").as_posix()
    return {k: rec.get(k, "") for k in FIELDS[:-1]} | {"source": source, "role": "evaluation"}


def write(problem: str, picked: Sequence[dict]) -> None:
    target = TARGET[problem]
    target.mkdir(parents=True, exist_ok=True)
    keep = {r["path"].name for r in picked}
    for old in target.iterdir():
        if old.is_file() and old.name not in keep and old.suffix != ".md" and old.name != MANIFEST[problem].name:
            old.unlink()
    for r in picked:
        dst = target / r["path"].name
        if not dst.exists() or dst.stat().st_size != r["path"].stat().st_size:
            shutil.copy2(r["path"], dst)
    fields = FIELDS + ["role"]
    with MANIFEST[problem].open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for r in picked:
            writer.writerow(row_of(problem, r))
    print(f"{problem}: {len(picked)} of {POPULATION[problem]} -> {target.relative_to(ROOT)} and {MANIFEST[problem].name}")


def composition(problem: str, picked: Sequence[dict], inv: Sequence[dict], ex: Set[str]) -> str:
    key = lambda r: f"{r['n']} / {r['band']}"  # noqa: E731
    head = "| jobs / delta band | population | excluded (calibration samples) | evaluation |"
    full: Dict[str, int] = defaultdict(int)
    gone: Dict[str, int] = defaultdict(int)
    have: Dict[str, int] = defaultdict(int)
    for r in inv:
        full[key(r)] += 1
        if r["stem"] in ex:
            gone[key(r)] += 1
    for r in picked:
        have[key(r)] += 1
    lines = [head, "|---|---|---|---|"]
    for k in sorted(full, key=lambda s: (len(s), s)):
        lines.append(f"| {k} | {full[k]} | {gone[k]} | {have[k]} |")
    return "\n".join(lines)


def check(problem: str, picked: Sequence[dict]) -> bool:
    manifest = MANIFEST[problem]
    if not manifest.exists():
        print(f"  {problem}: manifest missing")
        return False
    with manifest.open(encoding="utf-8") as handle:
        stored = [row["stem"] for row in csv.DictReader(handle)]
    if stored != [r["stem"] for r in picked]:
        print(f"  {problem}: the manifest does NOT reproduce the draw of seed {SEED}")
        return False
    missing = [r["stem"] for r in picked if not (TARGET[problem] / r["path"].name).exists()]
    if missing:
        print(f"  {problem}: {len(missing)} instance files missing, e.g. {missing[0]}")
        return False
    overlap = set(stored) & excluded(problem)
    if overlap:
        print(f"  {problem}: {len(overlap)} instances also in a calibration sample, e.g. {sorted(overlap)[0]}")
        return False
    print(f"  {problem}: {len(picked)} instances; manifest, files and exclusion agree (seed {SEED})")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=f"Draws the 10 %% evaluation samples of the hardware campaign "
                                             f"(stratified like our calibration samples, seed {SEED}) from the instances "
                                             f"that belong to neither calibration sample; --check verifies them.")
    ap.add_argument("--problem", choices=("rcpms", "ipmtc", "all"), default="all")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    problems = ["rcpms", "ipmtc"] if args.problem == "all" else [args.problem]
    ok = True
    tables = {}
    for problem in problems:
        picked, inv, ex = draw(problem)
        if args.check:
            ok &= check(problem, picked)
            continue
        write(problem, picked)
        tables[problem] = composition(problem, picked, inv, ex)
    if not args.check and args.problem == "all":
        (HERE / "COMPOSITION.md").write_text(
            f"# Composition of the evaluation samples (seed {SEED})\n\nGenerated by `make_evaluation_split.py`; "
            f"cells as in `calibration_instances/README.md`.\n\n## RCPMS-II\n\n{tables['rcpms']}\n\n"
            f"## IPMTC-II\n\n{tables['ipmtc']}\n", encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
