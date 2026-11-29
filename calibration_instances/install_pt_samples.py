"""The PT authors' 10% calibration subsets of RCPMS-II and IPMTC-II.

--from-list installs a list of instance names (pt_lists/) as calibration_instances/<problem>/pt with
a
manifest; --check (the default) verifies that the manifests and the copied files match the benchmark
originals.
"""
from __future__ import annotations

import argparse
import csv
import filecmp
import random
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Sequence

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from make_training_split import FIELDS, ROOT, ipmtc_inventory, rcpms_inventory  # noqa: E402

PLACEHOLDER_SEED = 20260928
SIZE = {"rcpms": 18, "ipmtc": 144}
POPULATION = {"rcpms": 180, "ipmtc": 1440}
PT_DIR = {"rcpms": HERE / "rcpms" / "pt", "ipmtc": HERE / "ipmtc" / "pt"}
PT_MANIFEST = {"rcpms": HERE / "rcpms" / "pt" / "manifest_rcpms.csv",
               "ipmtc": HERE / "ipmtc" / "pt" / "manifest_ipmtc.csv"}
SOURCE_BASE = ROOT / "calmels_pt_brkga_git"


def inventory(problem: str) -> Dict[str, dict]:
    """Index the instances of a problem with their attributes."""
    records = rcpms_inventory() if problem == "rcpms" else ipmtc_inventory()
    if len(records) != POPULATION[problem]:
        raise SystemExit(f"unexpected {problem} inventory: {len(records)} instances")
    return {rec["stem"]: rec for rec in records}


def placeholder_draw(problem: str, inv: Dict[str, dict]) -> List[str]:
    """Uniform draw of the subset size with a fixed seed."""
    return sorted(random.Random(PLACEHOLDER_SEED).sample(sorted(inv), SIZE[problem]))


def row_of(rec: dict) -> dict:
    """Manifest row of an instance."""
    return {k: rec.get(k, "") for k in FIELDS[:-1]} | {
        "source": rec["path"].relative_to(SOURCE_BASE).as_posix()}


def ordered(stems: Sequence[str], inv: Dict[str, dict]) -> List[str]:
    """Order stems by job count, band and name."""
    return sorted(stems, key=lambda s: (inv[s]["n"], inv[s]["band"], s))


def write(problem: str, stems: Sequence[str], inv: Dict[str, dict]) -> None:
    """Copy the instances of a subset into its folder and write the manifest."""
    target = PT_DIR[problem]
    target.mkdir(parents=True, exist_ok=True)
    keep = {inv[s]["path"].name for s in stems}
    for old in target.iterdir():
        if old.is_file() and old.name not in keep and old.name not in ("README.md", PT_MANIFEST[problem].name):
            old.unlink()
    for s in stems:
        src = inv[s]["path"]
        dst = target / src.name
        if not (dst.exists() and filecmp.cmp(src, dst, shallow=False)):
            shutil.copy2(src, dst)
    with PT_MANIFEST[problem].open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for s in ordered(stems, inv):
            writer.writerow(row_of(inv[s]))
    print(f"{problem}: {len(stems)} of {len(inv)} -> {target} and {PT_MANIFEST[problem].name}")


def check(problem: str, inv: Dict[str, dict]) -> bool:
    """Verify the manifest and the byte identity of every copied file."""
    manifest = PT_MANIFEST[problem]
    if not manifest.exists():
        print(f"  {problem}: manifest missing ({manifest})")
        return False
    with manifest.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    ok = True
    stems = [r["stem"] for r in rows]
    unknown = [s for s in stems if s not in inv]
    if unknown:
        print(f"  {problem}: {len(unknown)} stems not in the instance set, e.g. {unknown[0]}")
        return False
    if len(set(stems)) != len(stems):
        print(f"  {problem}: duplicated stems in the manifest")
        ok = False
    for r in rows:
        expected = {k: str(v) for k, v in row_of(inv[r["stem"]]).items()}
        if {k: r.get(k, "") for k in FIELDS} != expected:
            print(f"  {problem}: manifest row of {r['stem']} differs from the instance file")
            ok = False
            break
    bad = [s for s in stems if not (PT_DIR[problem] / inv[s]["path"].name).exists()
           or not filecmp.cmp(inv[s]["path"], PT_DIR[problem] / inv[s]["path"].name, shallow=False)]
    if bad:
        print(f"  {problem}: {len(bad)} instance files missing or different, e.g. {bad[0]}")
        ok = False
    extra = [p.name for p in PT_DIR[problem].iterdir() if p.is_file()
             and p.name not in ("README.md", manifest.name) and p.name not in {inv[s]["path"].name for s in stems}]
    if extra:
        print(f"  {problem}: {len(extra)} files not in the manifest, e.g. {extra[0]}")
        ok = False
    is_placeholder = sorted(stems) == placeholder_draw(problem, inv)
    print(f"  {problem}: {len(stems)} instances; manifest and files {'agree' if ok else 'DO NOT agree'}; "
          f"{'uniform draw, not the authors list (seed ' + str(PLACEHOLDER_SEED) + ')' if is_placeholder else 'the list supplied with --from-list'}")
    return ok


def main(argv: Sequence[str] | None = None) -> int:
    """Command-line entry point."""
    ap = argparse.ArgumentParser(description="The PT authors' 10 % calibration samples of RCPMS-II and IPMTC-II: "
                                             "--from-list installs a list (pt_lists/); --check (the default) verifies the folders.")
    ap.add_argument("--problem", choices=("rcpms", "ipmtc", "both"), default="both")
    ap.add_argument("--check", action="store_true", help="verify manifests and copies; rewrite nothing")
    ap.add_argument("--from-list", type=Path, default=None,
                    help="text file with the instance names sent by the PT authors (one per line, with or "
                         "without .PMTC); replaces the placeholder of --problem")
    args = ap.parse_args(argv)
    problems = ["rcpms", "ipmtc"] if args.problem == "both" else [args.problem]
    if not args.check and args.from_list is None:
        args.check = True
    if args.from_list and len(problems) != 1:
        raise SystemExit("--from-list needs --problem rcpms or --problem ipmtc")
    ok = True
    for problem in problems:
        inv = inventory(problem)
        if args.check:
            ok &= check(problem, inv)
            continue
        if args.from_list:
            names = [x.strip() for x in args.from_list.read_text(encoding="utf-8").splitlines() if x.strip()]
            stems = [n[:-5] if n.endswith(".PMTC") else n for n in names]
            unknown = [s for s in stems if s not in inv]
            if unknown:
                raise SystemExit(f"{len(unknown)} names not found in the {problem} instance set, e.g. {unknown[0]}")
            if len(stems) != SIZE[problem]:
                print(f"warning: {len(stems)} instances in the list, the PT rule gives {SIZE[problem]}")
        else:
            stems = placeholder_draw(problem, inv)
        write(problem, stems, inv)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
