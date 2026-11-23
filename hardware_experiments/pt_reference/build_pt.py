#!/usr/bin/env python3
"""Build the PT of the authors (calmels_pt_git/PT-FMS, sources unchanged) and harness2 into pt_reference/bin/,
on Windows, Linux or macOS, with whichever C++ compiler is available - no MSYS2 or bash needed.

    python hardware_experiments/pt_reference/build_pt.py             # auto: g++ / clang++ / zig c++ (pip install ziglang)
    python hardware_experiments/pt_reference/build_pt.py --zig       # force the zig toolchain (python -m ziglang c++)
    python hardware_experiments/pt_reference/build_pt.py --target x86_64-windows-gnu   # cross-compile Windows .exe (zig only)

Compile line of the authors (build_pt.sh): <CXX> main.cpp src/*.cpp -std=c++20 -Wshadow -Wall -O3 -Wno-unused-result
-lpthread [-static]; falls back to -std=c++17. Both programs compile from the sources as distributed. Output names
get .exe on Windows (or for a Windows --target), which run_pt.py expects when os.name == "nt".
"""
from __future__ import annotations

import argparse
import glob
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PT = ROOT / "calmels_pt_git" / "PT-FMS"
BIN = HERE / "bin"
FLAGS = ["-Wshadow", "-Wall", "-O3", "-Wno-unused-result"]


def find_compiler(force_zig: bool):
    """Return (argv prefix of the compiler, label)."""
    if not force_zig:
        for name in ("g++", "clang++"):
            exe = shutil.which(name)
            if exe:
                return [exe], name
    try:
        out = subprocess.run([sys.executable, "-m", "ziglang", "version"], capture_output=True, text=True)
        if out.returncode == 0:
            return [sys.executable, "-m", "ziglang", "c++"], f"zig c++ {out.stdout.strip()}"
    except OSError:
        pass
    raise SystemExit("no C++ compiler found: install g++/clang++ or run  pip install ziglang  (self-contained toolchain)")


def compile_one(cxx, label, out: Path, cwd: Path, sources, std_first: str, extra, log: Path) -> bool:
    # The sources use std::function without including <functional>; standard libraries that do not pull that header
    # in indirectly (libstdc++ 13 and later) need it named on the command line. The sources are not changed.
    for more in ([], ["-include", "functional"]):
        for std in (std_first, "-std=c++17"):
            cmd = cxx + sources + [std] + FLAGS + more + extra + ["-o", str(out)]
            res = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
            log.write_text("$ " + " ".join(cmd) + "\n\n" + res.stdout + res.stderr, encoding="utf-8")
            if res.returncode == 0 and out.exists():
                print(f"   ok ({' '.join([std] + more)}, {label})")
                return True
    print(f"   FAILED, see {log}")
    return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zig", action="store_true", help="use python -m ziglang c++ even if g++/clang++ exist")
    ap.add_argument("--target", default="", help="zig cross-compilation target, e.g. x86_64-windows-gnu or x86_64-linux-gnu")
    ap.add_argument("--static", action="store_true", help="link statically (default on Windows targets and for zig)")
    ap.add_argument("--clean", action="store_true", help="remove the binaries of this target before building")
    ap.add_argument("--only", default="", help="comma-separated program names to build (e.g. mainRCPMS); skips the others and harness2")
    args = ap.parse_args(argv)

    cxx, label = find_compiler(args.zig or bool(args.target))
    is_zig = "zig" in label
    windows = (os.name == "nt") if not args.target else ("windows" in args.target)
    exe = ".exe" if windows else ""
    extra = []
    if args.target:
        if not is_zig:
            raise SystemExit("--target needs the zig toolchain (pip install ziglang)")
        extra += ["-target", args.target]
    if windows:
        extra += ["-lwinpthread"] if is_zig else ["-lpthread"]
    else:
        extra += ["-lpthread"]
    if args.static or windows or is_zig:
        extra += ["-static"]
    BIN.mkdir(parents=True, exist_ok=True)
    # The sources #include <omp.h> but use no OpenMP function or pragma (the PT parallelism is std::thread).
    # Toolchains without that header (zig/clang) get an empty stand-in; nothing in the sources changes.
    shim_dir = BIN / "omp_shim"
    probe = subprocess.run(cxx + extra + ["-x", "c++", "-fsyntax-only", "-"], input="#include <omp.h>\nint main(){}\n",
                           capture_output=True, text=True)
    probe2 = subprocess.run(cxx + extra + ["-x", "c++", "-fsyntax-only", "-"],
                            input="#include <bits/stdc++.h>\nint main(){}\n", capture_output=True, text=True)
    if probe.returncode != 0 or probe2.returncode != 0:
        shim_dir.mkdir(parents=True, exist_ok=True)
        if probe.returncode != 0:
            (shim_dir / "omp.h").write_text(
                "/* empty stand-in: the PT sources include <omp.h> but use no OpenMP symbol */\n", encoding="utf-8")
            print("note: <omp.h> not provided by this toolchain; using an empty stand-in (no OpenMP symbol is used)")
        if probe2.returncode != 0:
            # <bits/stdc++.h> is a GCC-only aggregate header; libc++ (clang/zig) has none. Same standard headers.
            (shim_dir / "bits").mkdir(exist_ok=True)
            (shim_dir / "bits" / "stdc++.h").write_text("\n".join(
                "#include <%s>" % h for h in (
                    "cstdio", "cstdlib", "cstring", "cmath", "cassert", "climits", "cfloat", "cstdint", "ctime",
                    "cctype", "iostream", "fstream", "sstream", "iomanip", "string", "vector", "array", "deque", "list",
                    "forward_list", "set", "map", "unordered_set", "unordered_map", "stack", "queue", "bitset",
                    "algorithm", "numeric", "functional", "iterator", "utility", "tuple", "memory", "limits",
                    "random", "chrono", "thread", "mutex", "condition_variable", "atomic", "future", "stdexcept",
                    "exception", "type_traits", "complex", "valarray", "regex", "locale", "optional", "variant",
                    "any", "string_view", "filesystem", "ratio", "typeinfo", "new", "initializer_list")) + "\n",
                encoding="utf-8")
            print("note: <bits/stdc++.h> not provided by this toolchain; using a stand-in that includes the standard headers")
        extra = ["-I" + str(shim_dir)] + extra
    print(f"compiler: {label}; host {platform.system()} {platform.machine()}; target {args.target or 'native'}; "
          f"output {BIN} (*{exe or '<no suffix>'})")

    targets = [
        ("mainRCPMS", PT / "RCPMS" / "source", "mainRCPMS.cpp"),
        ("mainIPMTC", PT / "IPMTC" / "source", "mainIPMTC.cpp"),
    ]
    only = [x for x in args.only.split(",") if x]
    ok = True
    for name, src_dir, main_cpp in targets:
        if only and name not in only:
            continue
        out = BIN / (name + exe)
        if args.clean and out.exists():
            out.unlink()
        print(f"== {name}  ({src_dir.relative_to(ROOT).as_posix()})")
        sources = [main_cpp] + sorted(os.path.relpath(p, src_dir) for p in glob.glob(str(src_dir / "src" / "*.cpp")))
        ok &= compile_one(cxx, label, out, src_dir, sources, "-std=c++20", extra, BIN / f"{name}.log")

    if only:
        return 0 if ok else 1
    print("== harness2  (validator_PT)")
    out = BIN / ("harness2" + exe)
    if args.clean and out.exists():
        out.unlink()
    hx = [a for a in extra if a not in ("-lpthread", "-lwinpthread")]
    cmd = cxx + ["harness2.cpp", "example/RCPMS.cpp", "example/IPMTC.cpp", "example/SSP.cpp", "-O2"] + hx + ["-o", str(out)]
    res = subprocess.run(cmd, cwd=str(ROOT / "validator_PT"), capture_output=True, text=True)
    (BIN / "harness2.log").write_text("$ " + " ".join(cmd) + "\n\n" + res.stdout + res.stderr, encoding="utf-8")
    if res.returncode == 0 and out.exists():
        print(f"   ok ({label})")
    else:
        print(f"   FAILED, see {BIN / 'harness2.log'}")
        ok = False

    for pdb in BIN.glob("*.pdb"):   # debug side files written by the Windows toolchain; not needed
        pdb.unlink()
    print()
    for p in sorted(BIN.iterdir()):
        if p.suffix != ".log":
            print(f"  {p.stat().st_size:>10d}  {p.name}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
