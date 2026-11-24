"""Check, and if needed rebuild, the third-party material in calmels_pt_git/ (see calmels_pt_git/README.md).

    python setup_external.py --check    # check only: GO or NO-GO per problem; nothing is fetched, copied or written
    python setup_external.py            # the same, after fetching whatever folder is missing

The benchmark instances, the published runs of the reference method and its sources belong to their authors; copies
of the two public repositories are distributed in calmels_pt_git/, so nothing has to be fetched to use this
repository. If one of the two folders is missing, this script fetches it again at the commit used in the study
(with git when it is installed, otherwise as the archive of the commit downloaded from GitHub), groups the IPMTC instance folders the way the scripts of this repository address them (a copy inside the clone),
deletes the macOS metadata file `.DS_Store` from the RCPMS-II instance folder (the scripts take every file of that
folder as an instance) and compares every instance set with the fingerprint recorded below. No instance, result or
source file of the clones is changed.
"""
from __future__ import annotations

import argparse, hashlib, shutil, subprocess, sys, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXT = ROOT / "calmels_pt_git"

REPOSITORIES = [
    ("PT-FMS", "https://github.com/ALBA-CODES/FMS", "4aa5e57d12bd3d3a045111e45015115994cc3b50"),
    ("ILS_SSP-NPM", "https://github.com/TerhiS/ILS_SSP-NPM", "b1a9f7b58c214e53ba7c4ee9fb89b70d830521c5"),
]

# IPMTC: the repository keeps one folder per number of jobs; the scripts here read IPMTC-II from instance/ipmtc-ii
IPMTC_GROUPS = {"ipmtc-ii": ("50jobs", "100jobs", "200jobs")}

# problem, label, folder (relative to calmels_pt_git), file prefix, file suffix, recursive, number of files, fingerprint
INSTANCE_SETS = [
    ("RCPMS", "RCPMS-II", "PT-FMS/RCPMS/instance/RCPMSII", "RCPMS_Instance_", "", False, 180, "72be5eeca621d880"),
    ("IPMTC", "IPMTC-II", "PT-FMS/IPMTC/instance/ipmtc-ii", "instance", ".PMTC", True, 1440, "c5376a690974fb84"),
    ("SSP-NPM", "SSP-NPM-I", "ILS_SSP-NPM/Heuristics/instances/SSP-NPM-I", "ins", ".csv", False, 160, "5441670809764704"),
    ("SSP-NPM", "SSP-NPM-II", "ILS_SSP-NPM/Heuristics/instances/SSP-NPM-II", "ins", ".csv", False, 480, "ace350064fc923ea"),
]

# other inputs read by the scripts: problem, label, folder or file, minimum number of entries (0 for a file)
OTHER_INPUTS = [
    ("RCPMS", "published runs of the reference method, RCPMS", "PT-FMS/RCPMS/result/exec_1", 180),
    ("IPMTC", "published runs of the reference method, IPMTC", "PT-FMS/IPMTC/result", 20),
    ("RCPMS", "sources of the reference method, RCPMS", "PT-FMS/RCPMS/source/mainRCPMS.cpp", 0),
    ("IPMTC", "sources of the reference method, IPMTC", "PT-FMS/IPMTC/source/mainIPMTC.cpp", 0),
    ("SSP-NPM", "MILP results of SSP-NPM-I", "ILS_SSP-NPM/Math_Model/results/results_math_fmax.csv", 0),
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


def archive_url(url: str, commit: str) -> str:
    return f"{url}/archive/{commit}.zip"


def clone(url: str, commit: str, dest: Path) -> None:
    git("clone", "--quiet", url, str(dest))
    git("checkout", "--quiet", commit, cwd=dest)


def download(url: str, commit: str, dest: Path) -> None:
    """The archive of the commit, extracted into dest without its top folder; dest appears only when complete."""
    partial = dest.with_name(dest.name + ".partial")
    if partial.exists(): shutil.rmtree(partial)
    partial.mkdir(parents=True)
    packed = partial / "archive.zip"
    with urllib.request.urlopen(archive_url(url, commit)) as response, open(packed, "wb") as out:
        shutil.copyfileobj(response, out, 1 << 20)
    with zipfile.ZipFile(packed) as archive:
        for member in archive.infolist():
            inner = member.filename.split("/", 1)[1] if "/" in member.filename else ""
            if not inner or member.is_dir(): continue
            target = partial / inner
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, open(target, "wb") as out:
                shutil.copyfileobj(source, out, 1 << 20)
    packed.unlink()
    (partial / ".setup_external").write_text(f"{archive_url(url, commit)}\n", encoding="utf-8")
    partial.rename(dest)


def fetch() -> list:
    problems = []
    has_git = shutil.which("git") is not None
    for name, url, commit in REPOSITORIES:
        dest = EXT / name
        if dest.exists() and any(dest.iterdir()):
            print(f"  {name}: already in {dest}")
            continue
        if dest.exists(): dest.rmdir()
        errors = []
        if has_git:
            print(f"  {name}: cloning {url} at {commit[:12]} ...", flush=True)
            try:
                clone(url, commit, dest)
                continue
            except (OSError, subprocess.CalledProcessError) as e:
                errors.append(f"git: {(getattr(e, 'stderr', '') or str(e)).strip()}")
                if dest.exists(): shutil.rmtree(dest, ignore_errors=True)
        print(f"  {name}: downloading the archive of commit {commit[:12]} from {url} "
              f"({'git failed' if has_git else 'git is not installed'}) ...", flush=True)
        try:
            download(url, commit, dest)
        except (OSError, zipfile.BadZipFile) as e:
            errors.append(f"archive: {e}")
            problems.append(f"{name}: could not be fetched ({'; '.join(errors)}); place it by hand as described in "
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


PROBLEMS = ("RCPMS", "IPMTC", "SSP-NPM")


def check() -> dict:
    """What is wrong, per problem (empty lists: everything the scripts of that problem read is in place)."""
    wrong = {p: [] for p in PROBLEMS}
    for name, url, commit in REPOSITORIES:
        dest = EXT / name
        if not dest.is_dir():
            print(f"  {name}: not in {dest}")
        elif (dest / ".git").exists():
            try:
                head = git("rev-parse", "HEAD", cwd=dest)
                print(f"  {name}: commit {head[:12]}" + ("" if head == commit else f"  (the study used {commit[:12]})"))
            except (OSError, subprocess.CalledProcessError):
                print(f"  {name}: commit not readable")
        elif (dest / ".setup_external").is_file():
            print(f"  {name}: archive {(dest / '.setup_external').read_text(encoding='utf-8').strip()}")
        else:
            print(f"  {name}: the copy distributed with this repository")
    for problem, label, rel, prefix, suffix, recursive, count, expected in INSTANCE_SETS:
        folder = EXT / rel
        if not folder.is_dir():
            wrong[problem].append(f"{label}: {folder} is missing"); continue
        files = files_of(folder, prefix, suffix, recursive)
        extra = [p.name for p in folder.iterdir() if p.is_file() and not p.name.startswith(prefix)] if not recursive else []
        if extra: wrong[problem].append(f"{label}: files that are not instances in {folder}: {extra[:3]} (run without --check)")
        got = fingerprint(files)
        ok = len(files) == count and got == expected
        print(f"  {label:11s} {len(files):5d} files, fingerprint {got}  {'ok' if ok else 'DIFFERENT'}")
        if not ok:
            wrong[problem].append(f"{label}: {len(files)} files with fingerprint {got}; the study used {count} files "
                                  f"with fingerprint {expected}")
    for problem, label, rel, least in OTHER_INPUTS:
        p = EXT / rel
        n = len(list(p.iterdir())) if p.is_dir() else (0 if p.is_file() else -1)
        if n < least or n == -1:
            wrong[problem].append(f"{label}: {p} is missing or incomplete")
        else:
            print(f"  {label}: present")
    return wrong


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="check only")
    a = ap.parse_args()
    failed = []
    if not a.check:
        failed = fetch()
        arrange()
    wrong = check()
    for p in failed: print("  !! " + p)
    ready = [p for p in PROBLEMS if not wrong[p]]
    print()
    if ready: print(f"GO for {', '.join(ready)}: everything the scripts of {'this problem' if len(ready) == 1 else 'these problems'} read is in place")
    for problem in PROBLEMS:
        if wrong[problem]:
            print(f"NO-GO for {problem}:")
            for w in wrong[problem]: print("  !! " + w)
    return 0 if len(ready) == len(PROBLEMS) else 1


if __name__ == "__main__":
    sys.exit(main())
