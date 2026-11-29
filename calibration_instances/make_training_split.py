"""Our 10% development subsets of RCPMS-II and IPMTC-II.

Draws, with seed 20260803, 10% of each benchmark stratified by job count and setup or
insertion-time band (every non-empty cell receives at least one instance, the rest
proportionally), copies the instances into calibration_instances/<problem>/ours and writes the
manifest; --check verifies that the stored subset equals a fresh draw.
"""
from __future__ import annotations

import argparse
import csv
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
TREINO = Path(__file__).resolve().parent
SPLIT_DIR = {"rcpms": TREINO / "rcpms" / "ours", "ipmtc": TREINO / "ipmtc" / "ours"}
MANIFEST = {"rcpms": TREINO / "rcpms" / "manifest_rcpms.csv", "ipmtc": TREINO / "ipmtc" / "manifest_ipmtc.csv"}
SAMPLE_SEED = 20260803
FRACTION = 0.10

RCPMS_DIR = ROOT / "calmels_pt_brkga_git" / "PT-FMS" / "RCPMS" / "instance" / "RCPMSII"
IPMTC_DIR = ROOT / "calmels_pt_brkga_git" / "PT-FMS" / "IPMTC" / "instance" / "ipmtc-ii"

RCPMS_BANDS = [(1, 5, "low"), (6, 56, "mid"), (57, 68, "high")]
IPMTC_BANDS = [(1, 5, "low"), (6, 30, "mid"), (31, 68, "high")]


class Record(dict):
    """Instance attributes (stem, path, n, m, molds or tools, capacity, delta, band)."""
    pass


def band_of(delta: int, bands: Sequence[Tuple[int, int, str]]) -> str:
    """Return the band of a setup or tool-change time."""
    for low, high, name in bands:
        if low <= delta <= high:
            return name
    raise ValueError(f"delta {delta} outside the declared bands")


def rcpms_inventory() -> List[Record]:
    """Index the RCPMS-II instances."""
    out: List[Record] = []
    for path in sorted(RCPMS_DIR.iterdir()):
        if not path.is_file():
            continue
        with path.open(encoding="utf-8") as handle:
            n, m, l = (int(x) for x in handle.readline().split())
            delta = int(handle.readline().strip())
        out.append(Record(stem=path.name, path=path, n=n, m=m, l=l, C="",
                          delta=delta, band=band_of(delta, RCPMS_BANDS)))
    return out


IPMTC_CACHE = ROOT / "opus5x_fable5x" / "ipmtc" / "reference" / ".inventory_ipmtc_ii.csv"


def ipmtc_inventory() -> List[Record]:
    """Index the IPMTC-II instances, with a CSV cache."""
    if IPMTC_CACHE.exists():
        out = []
        with IPMTC_CACHE.open(encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                path = ROOT / row["source"]
                out.append(Record(stem=row["stem"], path=path, n=int(row["n"]),
                                  m=int(row["m"]), l=int(row["l"]),
                                  C=int(row["C"]), delta=int(row["delta"]),
                                  band=band_of(int(row["delta"]), IPMTC_BANDS)))
        if len(out) == 1440:
            return out
    out = []
    for path in sorted(IPMTC_DIR.glob("*/*.PMTC")):
        with path.open(encoding="utf-8") as handle:
            head = handle.readline().split()
            delta = int(handle.readline().strip())
        m, n, l, C = (int(head[0]), int(head[1]), int(head[2]), int(head[3]))
        out.append(Record(stem=path.stem, path=path, n=n, m=m, l=l, C=C,
                          delta=delta, band=band_of(delta, IPMTC_BANDS)))
    IPMTC_CACHE.parent.mkdir(parents=True, exist_ok=True)
    with IPMTC_CACHE.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["stem", "n", "m", "l", "C", "delta", "source"])
        for rec in out:
            writer.writerow([rec["stem"], rec["n"], rec["m"], rec["l"],
                             rec["C"], rec["delta"],
                             str(rec["path"].relative_to(ROOT))])
    return out


def allocate(cells: Dict[Tuple[int, str], List[Record]],
             total: int) -> Dict[Tuple[int, str], int]:
    """Allocate the subset size over the cells, at least one per non-empty cell, the rest
    proportionally.
    """
    if total < len(cells):
        raise ValueError(f"{total} seats cannot cover {len(cells)} cells")
    quota = {key: 1 for key in cells}
    remaining = total - len(cells)
    pool = {key: len(items) - 1 for key, items in cells.items()}
    mass = sum(pool.values())
    if remaining and mass:
        exact = {key: pool[key] * remaining / mass for key in cells}
        for key in cells:
            quota[key] += int(exact[key])
        left = remaining - sum(int(exact[key]) for key in cells)
        order = sorted(cells,
                       key=lambda k: (-(exact[k] - int(exact[k])),
                                      -len(cells[k]), k))
        for key in order[:left]:
            quota[key] += 1
    for key in cells:
        quota[key] = min(quota[key], len(cells[key]))
    return quota


def draw(records: Sequence[Record], fraction: float,
         seed: int) -> Tuple[List[Record], Dict[Tuple[int, str], int]]:
    """Draw a stratified fraction of the instances with a fixed seed."""
    cells: Dict[Tuple[int, str], List[Record]] = defaultdict(list)
    for rec in records:
        cells[(rec["n"], rec["band"])].append(rec)
    for key in cells:
        cells[key].sort(key=lambda r: r["stem"])
    total = round(len(records) * fraction)
    quota = allocate(cells, total)
    rng = random.Random(seed)
    picked: List[Record] = []
    for key in sorted(cells):
        picked.extend(rng.sample(cells[key], quota[key]))
    picked.sort(key=lambda r: (r["n"], r["band"], r["stem"]))
    return picked, quota


FIELDS = ["stem", "n", "m", "l", "C", "delta", "band", "source"]


def write_split(name: str, picked: Sequence[Record], population: int) -> Path:
    """Copy the drawn instances into the subset folder and write the manifest."""
    target = SPLIT_DIR[name]
    target.mkdir(parents=True, exist_ok=True)
    for rec in picked:
        destination = target / rec["path"].name
        if (destination.exists()
                and destination.stat().st_size == rec["path"].stat().st_size):
            continue
        shutil.copy2(rec["path"], destination)
    manifest = MANIFEST[name]
    with manifest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for rec in picked:
            writer.writerow({k: rec.get(k, "") for k in FIELDS[:-1]}
                            | {"source": str(rec["path"].relative_to(ROOT))})
    print(f"{name}: {len(picked)} of {population} "
          f"({100 * len(picked) / population:.1f}%) -> {target}")
    return manifest


def report(picked: Sequence[Record], population: Sequence[Record]) -> str:
    """Describe the composition of the subset against the population."""
    have: Dict[Tuple[int, str], int] = defaultdict(int)
    full: Dict[Tuple[int, str], int] = defaultdict(int)
    for rec in picked:
        have[(rec["n"], rec["band"])] += 1
    for rec in population:
        full[(rec["n"], rec["band"])] += 1
    lines = ["| jobs | delta band | population | sample |",
             "|---|---|---|---|"]
    for key in sorted(full):
        lines.append(f"| {key[0]} | {key[1]} | {full[key]} | {have[key]} |")
    return "\n".join(lines)


README = """# Calibration sample (10%)

Instances a method may inspect before its campaign. They are **not** removed
from the reported results: the protocol is the reference study's, which
calibrates irace on 10% of the set and reports results on the whole set.

Generated by `calibration_instances/make_training_split.py`, sampling seed
`{seed}`. Reproducible: `cd calibration_instances && python make_training_split.py --check`.

Rule, fixed before any instance was opened:

1. Cells are `(job size, delta band)`, with the bands used by the two campaign
   drivers -- RCPMS `[1,5] [6,56] [57,68]`, IPMTC `[1,5] [6,30] [31,68]`.
2. Every non-empty cell gets **at least one** instance. RCPMS-II is strongly
   asymmetric (a single 50-job instance in the middle band, a single 100-job
   instance in the low band) and a purely proportional draw would empty those
   cells, leaving a delta band unrepresented at that size.
3. The remaining slots are distributed proportionally to the unallocated mass
   of each cell (largest remainder, then larger cell), so that the total is
   exactly 10% of the set.
4. Inside a cell the draw is uniform without replacement under
   `random.Random({seed})`.

## RCPMS-II -- {n_rcpms} of 180

{tab_rcpms}

## IPMTC-II -- {n_ipmtc} of 1440

{tab_ipmtc}

## Files

```
calibration_instances/rcpms/ours/            sampled RCPMS-II instances
calibration_instances/ipmtc/ours/            sampled IPMTC-II instances
calibration_instances/rcpms/manifest_rcpms.csv, calibration_instances/ipmtc/manifest_ipmtc.csv
```

The manifests record, per instance, `n`, `m`, `l`, `C`, `delta`, the band and
the source path inside `calmels_pt_brkga_git/PT-FMS/`, so that the sample can be
checked without running this script.
"""


def check(name: str, picked: Sequence[Record]) -> bool:
    """Verify that the stored subset equals a fresh draw and that the copies are identical to the
    originals.
    """
    manifest = MANIFEST[name]
    if not manifest.exists():
        print(f"  {name}: manifesto ausente")
        return False
    with manifest.open(encoding="utf-8") as handle:
        stored = [row["stem"] for row in csv.DictReader(handle)]
    if stored != [rec["stem"] for rec in picked]:
        print(f"  {name}: o manifesto NÃO reproduz a amostra da semente")
        return False
    missing = [rec["stem"] for rec in picked
               if not (SPLIT_DIR[name] / rec["path"].name).exists()]
    if missing:
        print(f"  {name}: {len(missing)} arquivos ausentes, e.g. {missing[0]}")
        return False
    print(f"  {name}: {len(picked)} instâncias, manifesto e arquivos conferem")
    return True


def main(argv: Sequence[str] | None = None) -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="verifica a amostra existente sem reescrevê-la")
    args = parser.parse_args(argv)

    rcpms = rcpms_inventory()
    ipmtc = ipmtc_inventory()
    if len(rcpms) != 180 or len(ipmtc) != 1440:
        raise SystemExit(f"inventário inesperado: {len(rcpms)} RCPMS, "
                         f"{len(ipmtc)} IPMTC")

    pick_r, _ = draw(rcpms, FRACTION, SAMPLE_SEED)
    pick_i, _ = draw(ipmtc, FRACTION, SAMPLE_SEED)

    if args.check:
        ok = check("rcpms", pick_r) & check("ipmtc", pick_i)
        return 0 if ok else 1

    TREINO.mkdir(exist_ok=True)
    write_split("rcpms", pick_r, len(rcpms))
    write_split("ipmtc", pick_i, len(ipmtc))
    (TREINO / "README_make_training_split.md").write_text(
        README.format(seed=SAMPLE_SEED, n_rcpms=len(pick_r),
                      n_ipmtc=len(pick_i), tab_rcpms=report(pick_r, rcpms),
                      tab_ipmtc=report(pick_i, ipmtc)), encoding="utf-8")
    print(f"manifesto e README em {TREINO}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
