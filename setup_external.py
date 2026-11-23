"""Fetch and check the third-party repositories this repository reads (see calmels_pt_git/README.md).

    python setup_external.py            # clone what is missing at the pinned commits, arrange, check; ends with GO or NO-GO
    python setup_external.py --check    # check only: nothing is cloned, copied or written

The benchmark instances, the published runs of the reference method and its sources belong to their authors and are
not redistributed here. This script clones the two public repositories into calmels_pt_git/ at the commits used in the
study, groups the IPMTC instance folders the way the scripts of this repository address them (a copy inside the clone),
deletes the macOS metadata file `.DS_Store` from the RCPMS-II instance folder (the scripts take every file of that
folder as an instance) and compares every instance set with the fingerprint recorded below. No instance, result or
source file of the clones is changed.
"""
from __future__ import annotations

import argparse, hashlib, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXT = ROOT / "calmels_pt_git"

REPOSITORIES = [
    ("PT-FMS", "https://github.com/ALBA-CODES/FMS", "4aa5e57d12bd3d3a045111e45015115994cc3b50"),
    ("ILS_SSP-NPM", "https://github.com/TerhiS/ILS_SSP-NPM", "b1a9f7b58c214e53ba7c4ee9fb89b70d830521c5"),
]

# IPMTC: the repository keeps one folder per number of jobs; the scripts here read IPMTC-II from instance/ipmtc-ii
IPMTC_GROUPS = {"ipmtc-ii": ("50jobs", "100jobs", "200jobs")}

# folder (relative to calmels_pt_git), file prefix, file suffix, recursive, number of files, fingerprint
INSTANCE_SETS = [
    ("RCPMS-II", "PT-FMS/RCPMS/instance/RCPMSII", "RCPMS_Instance_", "", False, 180, "72be5eeca621d880"),
    ("IPMTC-II", "PT-FMS/IPMTC/instance/ipmtc-ii", "instance", ".PMTC", True, 1440, "c5376a690974fb84"),
    ("SSP-NPM-I", "ILS_SSP-NPM/Heuristics/instances/SSP-NPM-I", "ins", ".csv", False, 160, "5441670809764704"),
    ("SSP-NPM-II", "ILS_SSP-NPM/Heuristics/instances/SSP-NPM-II", "ins", ".csv", False, 480, "ace350064fc923ea"),
]

# other inputs read by the scripts: folder or file, minimum number of entries (0 for a file)
OTHER_INPUTS = [
    ("published runs of the reference method, RCPMS", "PT-FMS/RCPMS/result/exec_1", 180),
    ("published runs of the reference method, IPMTC", "PT-FMS/IPMTC/result", 20),
    ("sources of the reference method, RCPMS", "PT-FMS/RCPMS/source/mainRCPMS.cpp", 0),
    ("sources of the reference method, IPMTC", "PT-FMS/IPMTC/source/mainIPMTC.cpp", 0),
    ("MILP results of SSP-NPM-I", "ILS_SSP-NPM/Math_Model/results/results_math_fmax.csv", 0),
]


def files_of(folder: Path, prefix: str, suffix: str, recursive: bool) -> list:
    it = folder.rglob("*") if recursive else folder.iterdir()
    return sorted((p for p in it if p.is_file() and p.name.startswith(prefix) and p.name.endswith(suffix)),
                  key=lambda p: p.name)


def fingerprint(files: list) -> str:
    """SHA-256 over the sorted file names and the contents with line ends normalised (first 16 hex digits)."""
    h = hashlib.sha256()
    for p in files:
        h.update(p.name.encode())
        h.update(hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).digest())
    return h.hexdigest()[:16]


def git(*args, cwd=None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def fetch() -> list:
    problems = []
    for name, url, commit in REPOSITORIES:
        dest = EXT / name
        if dest.exists() and any(dest.iterdir()):
            print(f"  {name}: already in {dest}")
            continue
        print(f"  {name}: cloning {url} at {commit[:12]} ...", flush=True)
        try:
            git("clone", "--quiet", url, str(dest))
            git("checkout", "--quiet", commit, cwd=dest)
        except (OSError, subprocess.CalledProcessError) as e:
            problems.append(f"{name}: clone failed ({getattr(e, 'stderr', '') or e}); clone it by hand as described in "
                            f"calmels_pt_git/README.md")
    return problems


def arrange() -> None:
    stray = EXT / "PT-FMS" / "RCPMS" / "instance" / "RCPMSII" / ".DS_Store"
    if stray.is_file():
        print("  RCPMS: deleting instance/RCPMSII/.DS_Store", flush=True)
        stray.unlink()
    base = EXT / "PT-FMS" / "IPMTC" / "instance"
    for group, folders in IPMTC_GROUPS.items():
        for f in folders:
            src, dst = base / f, base / group / f
            if src.is_dir() and not dst.exists():
                print(f"  IPMTC: copying instance/{f} to instance/{group}/{f}", flush=True)
                shutil.copytree(src, dst)


def check() -> list:
    problems = []
    for name, url, commit in REPOSITORIES:
        dest = EXT / name
        if not dest.is_dir():
            problems.append(f"{name}: {dest} is missing"); continue
        if (dest / ".git").exists():
            try:
                head = git("rev-parse", "HEAD", cwd=dest)
                print(f"  {name}: commit {head[:12]}" + ("" if head == commit else f"  (the study used {commit[:12]})"))
            except (OSError, subprocess.CalledProcessError):
                print(f"  {name}: commit not readable")
        else:
            print(f"  {name}: a copy without git metadata; identified by the fingerprints only")
    for label, rel, prefix, suffix, recursive, count, expected in INSTANCE_SETS:
        folder = EXT / rel
        if not folder.is_dir():
            problems.append(f"{label}: {folder} is missing"); continue
        files = files_of(folder, prefix, suffix, recursive)
        extra = [p.name for p in folder.iterdir() if p.is_file() and not p.name.startswith(prefix)] if not recursive else []
        if extra: problems.append(f"{label}: files that are not instances in {folder}: {extra[:3]} (run without --check)")
        got = fingerprint(files)
        ok = len(files) == count and got == expected
        print(f"  {label:11s} {len(files):5d} files, fingerprint {got}  {'ok' if ok else 'DIFFERENT'}")
        if not ok:
            problems.append(f"{label}: {len(files)} files with fingerprint {got}; the study used {count} files with "
                            f"fingerprint {expected}")
    for label, rel, least in OTHER_INPUTS:
        p = EXT / rel
        n = len(list(p.iterdir())) if p.is_dir() else (0 if p.is_file() else -1)
        if n < least or n == -1:
            problems.append(f"{label}: {p} is missing or incomplete")
        else:
            print(f"  {label}: present")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="check only")
    a = ap.parse_args()
    problems = []
    if not a.check:
        problems += fetch()
        arrange()
    problems += check()
    for p in problems: print("  !! " + p)
    print("NO-GO" if problems else "GO")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
