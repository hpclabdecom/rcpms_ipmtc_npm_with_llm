"""Python interface to the compiled IPMTC kernel (ipmtc_kernel.c).

The kernel evaluates a machine sequence with GPCA, runs the within-machine descent
(relocation of blocks of one to three jobs and inversions) and finds the best
insertion position of a job. The shared library is built on first import with the
first available C compiler (cc, gcc, clang or zig cc) and cached with the hash of the
source; diagnose() reports the build state.
"""

from __future__ import annotations

import ctypes
import json
import platform
import random
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from ipmtc_core import IPMTCInstance, gpca_switches

_SOURCE = _HERE / "ipmtc_kernel.c"


def _machine_tag() -> str:
    """Return a host tag used in the name of the compiled library."""
    raw = f"{sys.platform}-{platform.machine()}-{platform.node()}"
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in raw).lower()[:60]


_TAG = _machine_tag()
_LIBRARY = _HERE / f"libipmtc_kernel_{_TAG}{'.dll' if sys.platform == 'win32' else '.so'}"
_BUILD_INFO = _LIBRARY.with_suffix(".build.json")

AVAILABLE = False
BUILD_LOG: List[str] = []
_LIB: Optional[ctypes.CDLL] = None


def _candidate_commands() -> List[List[str]]:
    """Return the compiler command lines to try, in order."""
    out: List[List[str]] = []
    windows = sys.platform == "win32"
    shared = ["-shared"] + ([] if windows else ["-fPIC"])
    for compiler in ("cc", "gcc", "clang"):
        for extra in (["-march=native"], []):
            out.append([compiler, "-O3", *extra, *shared,
                        "-o", str(_LIBRARY), str(_SOURCE)])
    for extra in (["-march=native"], []):
        out.append([sys.executable, "-m", "ziglang", "cc", "-O3", *extra,
                    "-shared", "-o", str(_LIBRARY), str(_SOURCE)])
    return out


def _source_fingerprint() -> str:
    """Return the SHA-256 prefix of the kernel source."""
    import hashlib
    try:
        return hashlib.sha256(_SOURCE.read_bytes()).hexdigest()[:16]
    except OSError:
        return "missing"


def _cache_is_current() -> bool:
    """Tell whether a compiled library exists for the current source."""
    if not _LIBRARY.exists():
        return False
    try:
        info = json.loads(_BUILD_INFO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        BUILD_LOG.append(f"{_LIBRARY.name}: no build record, rebuilding")
        return False
    if info.get("source") != _source_fingerprint():
        BUILD_LOG.append(f"{_LIBRARY.name}: ipmtc_kernel.c changed, rebuilding")
        return False
    if info.get("tag") != _TAG:
        BUILD_LOG.append(f"{_LIBRARY.name}: built on {info.get('tag')}, rebuilding")
        return False
    BUILD_LOG.append(f"cached: {_LIBRARY.name} ({info.get('command', '?')})")
    return True


def _build() -> bool:
    """Compile the kernel with the first compiler that succeeds and record the build information."""
    if not _SOURCE.exists():
        BUILD_LOG.append(f"missing source {_SOURCE}")
        return False
    for command in _candidate_commands():
        try:
            done = subprocess.run(command, capture_output=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired) as error:
            BUILD_LOG.append(f"{command[0]}: {error}")
            continue
        if done.returncode == 0 and _LIBRARY.exists():
            label = " ".join(command[:4])
            BUILD_LOG.append(f"built with: {label}")
            try:
                _BUILD_INFO.write_text(json.dumps(
                    {"tag": _TAG, "source": _source_fingerprint(),
                     "command": label, "python": sys.version.split()[0],
                     "processor": platform.processor()}, indent=1),
                    encoding="utf-8")
            except OSError:
                pass
            return True
        BUILD_LOG.append(
            f"{' '.join(command[:3])} -> rc={done.returncode} "
            f"{done.stderr.decode('utf-8', 'replace')[:200]}")
    return False


def diagnose() -> str:
    """Return a human-readable report of whether the compiled kernel is active and how it was built.
    """
    head = f"host tag: {_TAG}"
    if AVAILABLE:
        return (f"compiled kernel ACTIVE ({_LIBRARY.name})\n  {head}\n"
                + "\n".join("  " + entry for entry in BUILD_LOG))
    lines = [f"compiled kernel NOT available; {head}", "tried:"]
    lines.extend("  " + entry for entry in BUILD_LOG)
    lines.append("  fix: pip install ziglang     (self-contained C toolchain)")
    lines.append("  or:  install gcc/clang and put it on PATH")
    return "\n".join(lines)


def _load() -> bool:
    """Build if needed and load the shared library with ctypes."""
    global _LIB, AVAILABLE
    if not _cache_is_current() and not _build():
        return False
    try:
        lib = ctypes.CDLL(str(_LIBRARY))
    except OSError:
        return False
    ints = ctypes.POINTER(ctypes.c_int)
    lib.ipmtc_cost.restype = ctypes.c_int
    lib.ipmtc_cost.argtypes = [ctypes.c_int] * 3 + [ints] * 3 + [ints, ctypes.c_int]
    lib.ipmtc_descend.restype = ctypes.c_int
    lib.ipmtc_descend.argtypes = ([ctypes.c_int] * 3 + [ints] * 3
                                  + [ints, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_long])
    lib.ipmtc_best_insertion.restype = ctypes.c_int
    lib.ipmtc_best_insertion.argtypes = ([ctypes.c_int] * 3 + [ints] * 3
                                         + [ints, ctypes.c_int, ctypes.c_int,
                                            ints])
    _LIB = lib
    AVAILABLE = True
    return True


class Kernel:
    """Compiled-kernel evaluator bound to one instance."""
    __slots__ = ("inst", "_offsets", "_tools", "_processing", "_args")

    def __init__(self, inst: IPMTCInstance) -> None:
        """Pack the instance data into C arrays for the kernel."""
        if not AVAILABLE:
            raise RuntimeError("compiled kernel unavailable")
        self.inst = inst
        offsets: List[int] = [0]
        flat: List[int] = []
        for required in inst.job_tools:
            flat.extend(required)
            offsets.append(len(flat))
        self._offsets = (ctypes.c_int * len(offsets))(*offsets)
        self._tools = (ctypes.c_int * max(1, len(flat)))(*flat)
        self._processing = (ctypes.c_int * inst.jobs)(*inst.processing)
        self._args = (ctypes.c_int(inst.tools), ctypes.c_int(inst.capacity),
                      ctypes.c_int(inst.change_cost))

    def cost(self, sequence: Sequence[int]) -> int:
        """Return the completion time of a machine sequence."""
        n = len(sequence)
        if n == 0:
            return 0
        buffer = (ctypes.c_int * n)(*sequence)
        return int(_LIB.ipmtc_cost(*self._args, self._offsets, self._tools,
                                   self._processing, buffer, n))

    def descend(self, sequence: Sequence[int], max_block: int = 3,
                max_evals: int = 0) -> Tuple[List[int], int]:
        """Run the within-machine descent on a sequence and return the improved sequence and its cost.
        """
        n = len(sequence)
        if n == 0:
            return [], 0
        buffer = (ctypes.c_int * n)(*sequence)
        value = int(_LIB.ipmtc_descend(*self._args, self._offsets, self._tools,
                                       self._processing, buffer, n,
                                       ctypes.c_int(max_block),
                                       ctypes.c_long(max_evals)))
        return list(buffer), value

    def best_insertion(self, sequence: Sequence[int], job: int
                       ) -> Tuple[int, int]:
        """Return the best position to insert a job into a sequence and the resulting cost."""
        n = len(sequence)
        buffer = (ctypes.c_int * max(1, n))(*sequence) if n else (ctypes.c_int * 1)()
        position = ctypes.c_int(0)
        value = int(_LIB.ipmtc_best_insertion(
            *self._args, self._offsets, self._tools, self._processing,
            buffer, n, ctypes.c_int(job), ctypes.byref(position)))
        return int(position.value), value


def selftest(inst: IPMTCInstance, trials: int = 400, seed: int = 11) -> bool:
    """Compare kernel costs with the Python decoder on random sequences."""
    if not AVAILABLE:
        return False
    kernel = Kernel(inst)
    rng = random.Random(seed)
    for _ in range(trials):
        size = rng.randint(1, min(45, inst.jobs))
        sequence = rng.sample(range(inst.jobs), size)
        reference = (sum(inst.processing[j] for j in sequence)
                     + inst.change_cost * gpca_switches(sequence, inst))
        if kernel.cost(sequence) != reference:
            return False
        improved, value = kernel.descend(list(sequence))
        if sorted(improved) != sorted(sequence):
            return False
        recomputed = (sum(inst.processing[j] for j in improved)
                      + inst.change_cost * gpca_switches(improved, inst))
        if value != recomputed or value > reference:
            return False
    return True


_load()


if __name__ == "__main__":
    print(diagnose())
    if AVAILABLE:
        from ipmtc_core import load_instance
        root = _HERE.parent.parent
        probe = next(root.glob("calmels_pt_brkga_git/PT-FMS/IPMTC/instance/ipmtc-ii/*/*.PMTC"), None)
        if probe is not None:
            inst = load_instance(str(probe))
            ok = selftest(inst, trials=200)
            print(f"selftest on {probe.name}: {'PASS' if ok else 'FAIL'}")
            raise SystemExit(0 if ok else 1)
    raise SystemExit(0 if AVAILABLE else 2)
