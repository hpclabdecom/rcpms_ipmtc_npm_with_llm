"""Python interface to the compiled SSP-NPM kernel (npmx.c).

The kernel computes KTNS insertions of a machine sequence, sequence costs under the
three objectives, best insertions, a local search, and exact single-machine
solutions for tool switches and total flow time used as machine subproblems. The
shared library is built on first use with the first available C compiler.
"""
from __future__ import annotations
import ctypes, os, sys
from typing import List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_LIB = None


def _tag() -> str:
    """Return a host and source tag used in the name of the compiled library."""
    import platform, socket, hashlib
    src = hashlib.sha1(open(os.path.join(_HERE, "npmx.c"), "rb").read()).hexdigest()[:8]
    host = "".join(ch for ch in socket.gethostname() if ch.isalnum())[:16]
    return f"{sys.platform}-{platform.machine()}-{host}-{src}".lower()


def build(verboso: bool = False) -> str:
    """Compile npmx.c into a shared library if it is not present and return its path."""
    import subprocess, shutil
    win = sys.platform.startswith("win")
    ext = ".dll" if win else ".so"
    out = os.path.join(_HERE, f"libnpmx-{_tag()}{ext}")
    if os.path.exists(out):
        return out
    src = os.path.join(_HERE, "npmx.c")
    zig = [sys.executable, "-m", "ziglang", "cc"]
    cmds = []
    if shutil.which("gcc"):
        cmds.append(["gcc", "-O3", "-march=native", "-shared"] + ([] if win else ["-fPIC"]) + ["-o", out, src])
        cmds.append(["gcc", "-O2", "-shared"] + ([] if win else ["-fPIC"]) + ["-o", out, src])
    if win:
        for alvo in (["-target", "x86_64-windows-gnu"], []):
            cmds.append(zig + ["-O3", "-march=native", "-shared"] + alvo + ["-o", out, src])
            cmds.append(zig + ["-O2", "-shared"] + alvo + ["-o", out, src])
        if shutil.which("cl"):
            cmds.append(["cl", "/O2", "/LD", src, "/Fe:" + out])
    else:
        cmds.append(zig + ["-O3", "-march=native", "-shared", "-fPIC", "-o", out, src])
        cmds.append(zig + ["-O2", "-shared", "-fPIC", "-o", out, src])
    erros = []
    for cmd in cmds:
        try:
            r = subprocess.run(cmd, check=False, capture_output=True, text=True, errors="replace")
        except Exception as e:
            erros.append((cmd, str(e))); continue
        if r.returncode == 0 and os.path.exists(out):
            if verboso: print("compilado com:", " ".join(cmd[:3]), "->", out)
            return out
        saida = ((r.stderr or "") + (r.stdout or "")).strip().splitlines()
        erros.append((cmd, "\n".join(saida[-8:]) or f"codigo {r.returncode}"))
    det = "\n\n".join(f"$ {' '.join(c)}\n{m}" for c, m in erros)
    raise RuntimeError(
        "nao consegui compilar npmx.c. Tentei o seguinte (saida real do compilador abaixo):\n\n" + det +
        "\n\nSaidas possiveis: `pip install ziglang` (nao precisa de Visual Studio), "
        "ou instalar MinGW-w64/gcc, ou abrir um 'x64 Native Tools Command Prompt' do Visual Studio.")


def _load():
    """Build if needed and load the shared library with ctypes."""
    global _LIB
    if _LIB is not None:
        return _LIB
    path = build()
    lib = ctypes.CDLL(path)
    lib.ktns_eval.restype = ctypes.c_int
    lib.ssp_exact.restype = ctypes.c_int
    lib.tft_exact.restype = ctypes.c_longlong
    _LIB = lib
    return lib


class _Bits(ctypes.Structure):
    """128-bit tool set passed to the kernel."""
    _fields_ = [("lo", ctypes.c_uint64), ("hi", ctypes.c_uint64)]


class Kernel:
    """Compiled-kernel evaluator bound to one SSP-NPM instance."""
    def __init__(self, inst):
        """Pack the instance data (tools, processing times, capacities, switch times) into C arrays.
        """
        self.lib = _load()
        self.inst = inst
        self.T = inst["t"]
        self.n = inst["j"]
        arr = (_Bits * self.n)()
        for j, R in enumerate(inst["tools"]):
            lo = hi = 0
            for t in R:
                if t < 64:
                    lo |= 1 << t
                else:
                    hi |= 1 << (t - 64)
            arr[j].lo, arr[j].hi = lo, hi
        self.tools = arr

    def ktns(self, seq: Sequence[int], m: int) -> List[int]:
        """Return the KTNS insertions before each job of a sequence on machine m."""
        n = len(seq)
        if n == 0:
            return []
        s = (ctypes.c_int * n)(*seq)
        ins = (ctypes.c_int * n)()
        self.lib.ktns_eval(self.tools, self.T, s, n, self.inst["cap"][m], ins)
        return list(ins)

    def cost(self, seq: Sequence[int], m: int) -> Tuple[int, int, int]:
        """Return (completion time, total flow time, tool switches) of a sequence on machine m."""
        ins = self.ktns(seq, m)
        p = self.inst["proc"][m]; sw = self.inst["sw"][m]
        c = 0; tft = 0
        for pos, j in enumerate(seq):
            c += p[j] + sw * ins[pos]
            tft += c
        return sum(ins), c, tft

    def ssp_exact(self, subset: Sequence[int], m: int, time_limit: float = 1.0,
                  ub: Optional[int] = None, seq0: Optional[Sequence[int]] = None,
                  node_limit: int = 0):
        """Solve the tool-switch minimization of a job set on machine m exactly within a time limit;
        return value, sequence, proof flag and nodes.
        """
        n = len(subset)
        if n == 0:
            return 0, [], True, 0
        jobs = (ctypes.c_int * n)(*subset)
        pos = {j: i for i, j in enumerate(subset)}
        if seq0 is not None:
            s0 = (ctypes.c_int * n)(*[pos[j] for j in seq0])
            if ub is None:
                ub = sum(self.ktns(list(seq0), m))
        else:
            s0 = None
            if ub is None:
                ub = 1 << 30
        out = (ctypes.c_int * n)()
        status = ctypes.c_int(0); nodes = ctypes.c_longlong(0)
        z = self.lib.ssp_exact(self.tools, self.T, self.inst["cap"][m], jobs, n, int(ub), s0,
                               ctypes.c_double(time_limit), ctypes.c_longlong(node_limit),
                               out, ctypes.byref(status), ctypes.byref(nodes))
        seq = [subset[i] for i in out] if (seq0 is not None or z < (1 << 30)) else None
        return z, seq, bool(status.value), nodes.value

    def tft_exact(self, subset: Sequence[int], m: int, time_limit: float = 1.0,
                  ub: Optional[int] = None, seq0: Optional[Sequence[int]] = None,
                  node_limit: int = 0):
        """Solve the total-flow-time minimization of a job set on machine m exactly within a time
        limit; return value, sequence, proof flag and nodes.
        """
        n = len(subset)
        if n == 0:
            return 0, [], True, 0
        jobs = (ctypes.c_int * n)(*subset)
        p = (ctypes.c_int * self.n)(*self.inst["proc"][m])
        pos = {j: i for i, j in enumerate(subset)}
        if seq0 is not None:
            s0 = (ctypes.c_int * n)(*[pos[j] for j in seq0])
            if ub is None:
                ub = self.cost(list(seq0), m)[2]
        else:
            s0 = None
            if ub is None:
                ub = 1 << 60
        out = (ctypes.c_int * n)()
        status = ctypes.c_int(0); nodes = ctypes.c_longlong(0)
        c = self.lib.tft_exact(self.tools, self.T, self.inst["cap"][m], self.inst["sw"][m], p, jobs, n,
                               ctypes.c_longlong(int(ub)), s0, ctypes.c_double(time_limit),
                               ctypes.c_longlong(node_limit), out, ctypes.byref(status), ctypes.byref(nodes))
        seq = [subset[i] for i in out] if (seq0 is not None or c < (1 << 60)) else None
        return c, seq, bool(status.value), nodes.value


OBJ = {"ts": 0, "fmax": 1, "tft": 2}


def _ext(self):
    """Declare the return types of the extended kernel entry points and cache the processing arrays.
    """
    self.lib.seq_cost.restype = ctypes.c_longlong
    self.lib.best_insertion.restype = ctypes.c_longlong
    self.lib.local_search_seq.restype = ctypes.c_longlong
    self._p = [(ctypes.c_int * self.n)(*self.inst["proc"][m]) for m in range(self.inst["m"])]


def seq_cost(self, seq, m, obj):
    """Return the cost of a sequence on machine m under objective obj."""
    if not hasattr(self, "_p"): _ext(self)
    n = len(seq)
    if n == 0: return 0
    s = (ctypes.c_int * n)(*seq)
    return int(self.lib.seq_cost(self.tools, self.T, s, n, self.inst["cap"][m], self.inst["sw"][m], self._p[m], OBJ[obj]))


def best_insertion(self, seq, m, obj, job):
    """Return the best insertion position of a job into a sequence and the resulting cost."""
    if not hasattr(self, "_p"): _ext(self)
    n = len(seq)
    s = (ctypes.c_int * max(n, 1))(*seq) if n else (ctypes.c_int * 1)()
    pos = ctypes.c_int(0)
    c = self.lib.best_insertion(self.tools, self.T, s, n, self.inst["cap"][m], self.inst["sw"][m], self._p[m], OBJ[obj], job, ctypes.byref(pos))
    return int(c), pos.value


def local_search(self, seq, m, obj, max_iter=50):
    """Improve a machine sequence by the kernel local search and return it with its cost."""
    if not hasattr(self, "_p"): _ext(self)
    n = len(seq)
    if n < 3: return list(seq), self.seq_cost(seq, m, obj)
    s = (ctypes.c_int * n)(*seq)
    c = self.lib.local_search_seq(self.tools, self.T, s, n, self.inst["cap"][m], self.inst["sw"][m], self._p[m], OBJ[obj], max_iter)
    return list(s), int(c)


Kernel.seq_cost = seq_cost
Kernel.best_insertion = best_insertion
Kernel.local_search = local_search


def selftest(n_tests: int = 200, seed: int = 1) -> bool:
    """Compare kernel KTNS insertions with the Python evaluator on random sequences."""
    import glob, random
    from fable_eval import parse, ktns_insertions
    from paths import INST_I, INST_II
    rng = random.Random(seed); bad = 0
    files = sorted(glob.glob(os.path.join(INST_I, "ins*.csv")) + glob.glob(os.path.join(INST_II, "ins*.csv")))
    if not files:
        for cima in ("..", os.path.join("..", ".."), os.path.join("..", "..", "..")):
            files = sorted(glob.glob(os.path.join(_HERE, cima, "ILS_SSP-NPM", "Heuristics", "instances", "SSP-NPM-*", "ins*.csv")))
            if files: break
    if not files:
        print("npmx selftest: NAO ENCONTREI AS INSTANCIAS.\n"
              f"  procurei em: {INST_I}\n"
              f"               {INST_II}\n"
              "  O kernel compilou; so o autoteste ficou sem dados. Confira se a pasta\n"
              "  ILS_SSP-NPM\\Heuristics\\instances\\SSP-NPM-I existe na raiz do repositorio\n"
              "  (duas pastas acima de NPM\\fable).")
        return False
    for _ in range(n_tests):
        inst = parse(rng.choice(files)); K = Kernel(inst)
        m = rng.randrange(inst["m"]); jobs = [j for j in range(inst["j"]) if len(inst["tools"][j]) <= inst["cap"][m]]
        seq = rng.sample(jobs, min(len(jobs), rng.randint(1, 20)))
        if K.ktns(seq, m) != ktns_insertions(seq, inst["tools"], inst["cap"][m]):
            bad += 1
    print(f"npmx selftest: {n_tests - bad}/{n_tests} OK  ({build()})  [{len(files)} instancias]")
    return bad == 0


if __name__ == "__main__":
    raise SystemExit(0 if selftest() else 1)
