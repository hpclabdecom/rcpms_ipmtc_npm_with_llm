"""BRKGA+VND of Soares and Carvalho (2024) on our machine: the hardware control of SSP-NPM.

The sources are the authors' (calmels_pt_brkga_git/ssp-npm, unchanged), built with their compile line
and run with their parameters and stopping rule (1000 generations, 20000 generations without
improvement or 3600 s).  The makespan program (folder delta) decodes with 4 threads, the TFT program
with 1.  Instances: an evaluation sample of 10% of SSP-NPM-II (two instances per cell of the factorial
design, outside our development subset) and 16 instances of SSP-NPM-I (two per group, outside the 16
of the adaptation check), drawn with the seed and the rule of the other evaluation samples.

Runs per instance: 10 for TFT and 3 for makespan, whose runs end at the 3600 s limit in five of the six
groups.  Runs execute side by side on disjoint cores: two makespan runs (4 physical cores each on a
machine with 8) or eight TFT runs (one core each).  Every schedule printed by the program is
re-evaluated with our independent evaluator, and that value is the one recorded.

Run under Linux (WSL2 on the campaign machine): the authors wrote and ran the programs on Linux, and the
TFT program built for Windows returned infeasible schedules on dense SSP-NPM-II instances.

    python3 run_brkga.py --plan
    python3 run_brkga.py --rehearsal     builds, runs seconds of SSP-NPM-I, writes to results/smoke
    python3 run_brkga.py                 the campaign (resumes)
    python3 run_brkga.py --status
    python3 run_brkga.py --sets II --objectives tft --max-runs 8     smoke on the large set, results/smoke
    python3 report_brkga.py              tables: here vs published, PX-EO vs BRKGA+VND on the same machine
"""
from __future__ import annotations

import argparse, csv, hashlib, json, os, platform, random, re, shutil, subprocess, sys, threading, time, zipfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
EXT = ROOT / "calmels_pt_brkga_git"
SRC = EXT / "ssp-npm"
CALMELS = EXT / "ILS_SSP-NPM" / "Heuristics" / "instances"
BIN, WORK = HERE / "bin", HERE / "work"
sys.path.insert(0, str(ROOT / "opus5x_fable5x" / "npm" / "exact solver"))

VARIANT = {"fmax": "delta", "tft": "TFT"}
THREADS = {"fmax": 4, "tft": 1}
RUNS = {"fmax": 3, "tft": 10}
COMPILE = ["-O3", "-fopenmp", "-march=native", "-std=c++11"]          # the authors' Makefile
SEED, PER_CELL = 20261015, 2                                          # evaluation_instances/make_evaluation_split.py
RE = {"II": re.compile(r"ins(\d+)_m=(\d+)_j=(\d+)_t=(\d+)_sw=(\w+)_dens=(\w+)_var=(\d+)\.csv$"),
      "I": re.compile(r"ins(\d+)_m=(\d+)_j=(\d+)_t=(\d+)_var=(\d+)\.csv$")}
EXCLUDED = {"II": ROOT / "calibration_instances" / "npm" / "ssp-npm-set-ii" / "ours" / "manifest_npm_setII.csv",
            "I": ROOT / "calibration_instances" / "npm" / "ssp-npm-set-i" / "manifest_npm_setI.csv"}
SAMPLE = {s: ROOT / "evaluation_instances" / "npm" / f"ssp-npm-set-{s.lower()}" / f"manifest_npm_set{s}.csv" for s in ("I", "II")}
PUBLISHED = ROOT / "results" / "npm" / "brkga_published_runs.csv"
WINGET = ("winget install -e --id MSYS2.MSYS2, then in the \"MSYS2 UCRT64\" terminal: "
          "pacman -S --noconfirm mingw-w64-ucrt-x86_64-gcc   (g++ lands in C:\\msys64\\ucrt64\\bin, which this script looks into)")


def sha(path: Path, normalize: bool = False) -> str:
    """SHA-256 of a file, optionally with normalized line endings."""
    data = path.read_bytes()
    return hashlib.sha256(data.replace(b"\r\n", b"\n") if normalize else data).hexdigest()[:16]


# ----------------------------------------------------------------------------------------------- sample
def draw(set_name: str) -> list:
    """Draw the evaluation sample of a set: two instances per cell outside the development subset, with
    the fixed seed.
    """
    folder = CALMELS / f"SSP-NPM-{set_name}"
    with EXCLUDED[set_name].open(encoding="utf-8") as fh:
        out = {r["stem"] for r in csv.DictReader(fh)}
    cells = defaultdict(list)
    files = sorted(folder.glob("ins*.csv"))
    assert len(files) == {"I": 160, "II": 480}[set_name], (set_name, len(files))
    for p in files:
        m = RE[set_name].match(p.name)
        assert m, p.name
        cell = "m=%s_j=%s_t=%s" % m.group(2, 3, 4) + ("_sw=%s_dens=%s" % m.group(5, 6) if set_name == "II" else "")
        if p.stem not in out:
            cells[cell].append(dict(stem=p.stem, num=int(m.group(1)), m=int(m.group(2)), j=int(m.group(3)),
                                    t=int(m.group(4)), cell=cell))
    rng = random.Random(SEED)
    picked = []
    for cell in sorted(cells):
        pool = sorted(cells[cell], key=lambda r: r["stem"])
        picked += sorted(rng.sample(pool, PER_CELL), key=lambda r: r["stem"])
    picked.sort(key=lambda r: (r["m"], r["j"], r["t"], r["cell"], r["num"]))
    return picked


def sample(set_name: str) -> list:
    """Read the frozen evaluation sample of a set."""
    path = SAMPLE[set_name]
    picked = draw(set_name)
    if path.exists():
        with path.open(encoding="utf-8") as fh:
            stored = [r["stem"] for r in csv.DictReader(fh)]
        assert stored == [r["stem"] for r in picked], f"{path} differs from the draw"
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["stem", "num", "m", "j", "t", "cell", "source", "role"])
            w.writeheader()
            for r in picked:
                w.writerow(r | {"source": f"ILS_SSP-NPM/Heuristics/instances/SSP-NPM-{set_name}/{r['stem']}.csv",
                                "role": "evaluation (BRKGA+VND hardware control)"})
    return picked


# ------------------------------------------------------------------------------------------- instances
def author_instance(set_name: str, stem: str) -> Path:
    """The file the authors feed to their program (their conversion of Calmels' file)."""
    dst = WORK / "instances" / f"SSP-NPM-{set_name}" / f"{stem}.csv"
    if not dst.exists():
        with zipfile.ZipFile(SRC / "instances.zip") as z:
            for name in z.namelist():
                if name.startswith("instances/SSP-NPM-") and name.endswith(".csv"):
                    target = WORK / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(z.read(name))
    return dst


def numbers(path: Path, sep) -> list:
    """Read all numbers of a file."""
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        row = [x for x in (line.split(sep) if sep else line.split()) if x.strip() not in ("", "NA")]
        if row:
            out.append([int(float(x)) for x in row])
    return out


def same_instance(set_name: str, stem: str) -> bool:
    """Check that the BRKGA+VND instance file and Calmels' file hold the same data."""
    return numbers(author_instance(set_name, stem), None) == numbers(CALMELS / f"SSP-NPM-{set_name}" / f"{stem}.csv", ";")


# ----------------------------------------------------------------------------------------------- build
def find_gxx():
    """g++ from PATH or from the usual places of a WinLibs copy; its folder goes first in PATH (runtime DLLs)."""
    found = shutil.which("g++")
    if not found and os.name == "nt":
        home, local = Path.home(), Path(os.environ.get("LOCALAPPDATA", ""))
        places = [Path("C:/msys64/ucrt64/bin"), Path("C:/msys64/mingw64/bin"), home / "mingw64" / "bin", Path("C:/mingw64/bin")]
        places += sorted((local / "Microsoft" / "WinGet" / "Packages").glob("BrechtSanders.WinLibs*/mingw64/bin"))
        places += sorted((local / "Temp" / "WinGet").glob("BrechtSanders.WinLibs*/extracted/mingw64/bin"))
        for place in places:
            if (place / "g++.exe").exists():
                found = str(place / "g++.exe")
                break
    if found:
        os.environ["PATH"] = str(Path(found).parent) + os.pathsep + os.environ.get("PATH", "")
    return found


def exe(obj: str) -> Path:
    """Return the path of the built BRKGA+VND program of an objective."""
    return BIN / (f"brkga_{obj}" + (".exe" if os.name == "nt" else ""))


def quick(obj: str) -> bool:
    """Run the program briefly on a small instance to check the build."""
    inst = author_instance("I", "ins1_m=2_j=10_t=10_var=1")
    try:
        with inst.open("rb") as fh:
            r = subprocess.run([str(exe(obj))], stdin=fh, capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and b"Makespan" in r.stdout


def build(force: bool = False) -> dict:
    """Build the BRKGA+VND programs from the authors' sources with their compile line and record the
    build.
    """
    info_path = BIN / "build.json"
    if info_path.exists() and not force:
        info = json.loads(info_path.read_text(encoding="utf-8"))
        if all(exe(o).exists() and sha(exe(o)) == info["binary_sha256"][o] for o in VARIANT):
            return info
    gxx = find_gxx()
    if not gxx:
        raise SystemExit("!! no g++ found. The makespan program needs OpenMP, which the zig toolchain lacks. Install GCC:\n   " + WINGET)
    version = subprocess.run([gxx, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
    BIN.mkdir(parents=True, exist_ok=True)
    info = dict(compiler=version, flags={}, binary_sha256={}, sources={}, host=platform.platform(), cpu=platform.processor())
    for obj, folder in VARIANT.items():
        for extra in ([], ["-static"]):
            cmd = [gxx] + COMPILE + extra + ["-o", str(exe(obj)), "samplecode.cpp"]
            r = subprocess.run(cmd, cwd=SRC / folder, capture_output=True, text=True)
            if r.returncode != 0:
                raise SystemExit(f"!! build of {folder} failed:\n{r.stderr[-2000:]}")
            if quick(obj):
                break
        else:
            raise SystemExit(f"!! {exe(obj).name} was built but does not run (a missing runtime library?)")
        info["flags"][obj] = COMPILE + extra
        info["binary_sha256"][obj] = sha(exe(obj))
        info["sources"][folder] = {p.name: sha(p, True) for p in sorted((SRC / folder).glob("*")) if p.suffix in (".h", ".cpp")}
        print(f"built {exe(obj).name}: {version}; flags {' '.join(COMPILE + extra)}"
              + ("   (static link: the shared runtime was not found at run time)" if extra else ""))
    info_path.write_text(json.dumps(info, indent=1), encoding="utf-8")
    return info


# ------------------------------------------------------------------------------------------------- run
def parse_log(text: str, machines: int):
    """Parse the best value, time and schedule printed by the program."""
    def grab(pattern, cast=float):
        """Return the first match of a pattern in the output."""
        m = re.search(pattern, text, re.M)
        return cast(m.group(1)) if m else None
    seqs = [None] * machines
    for m in re.finditer(r"^M\S*quina (\d+):(.*)$", text, re.M):
        k = int(m.group(1)) - 1
        if 0 <= k < machines:
            seqs[k] = [int(x) for x in m.group(2).split()]
    return dict(reported_makespan=grab(r"^Makespan: ([\d.eE+-]+)"), reported_tft=grab(r"^Total Flow Time ([\d.eE+-]+)"),
                reported_switches=grab(r"^Total de trocas: ([\d.eE+-]+)"), seconds_program=grab(r"Tempo de execu\S+: ([\d.eE+-]+) segundos"),
                generations=grab(r"^Total de gera\S+: (\d+)", int), best_generation=grab(r"^Melhor gera\S+: (\d+)", int)), seqs


def set_affinity(proc, cpus) -> bool:
    """Pin a process to a set of CPUs."""
    try:
        if os.name == "nt":
            import ctypes
            mask = sum(1 << c for c in cpus)
            return bool(ctypes.windll.kernel32.SetProcessAffinityMask(int(proc._handle), ctypes.c_size_t(mask)))
        os.sched_setaffinity(proc.pid, set(cpus))
        return True
    except Exception:
        return False


def run_one(task, out: Path, cpus, lock, records):
    """Run one (instance, run), re-evaluate the returned schedule and write its record."""
    from fable_eval import parse, evaluate
    set_name, obj, stem, run = task
    log = out / set_name / obj / f"BRKGA_{stem}_r{run}.txt"
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with author_instance(set_name, stem).open("rb") as fin, log.open("wb") as fout:
        proc = subprocess.Popen([str(exe(obj))], stdin=fin, stdout=fout, stderr=subprocess.STDOUT, cwd=str(WORK))
        pinned = set_affinity(proc, cpus)
        code = proc.wait()
    wall = time.time() - t0
    inst = parse(str(CALMELS / f"SSP-NPM-{set_name}" / f"{stem}.csv"))
    fields, seqs = parse_log(log.read_text(encoding="utf-8", errors="replace"), inst["m"])
    rec = dict(set=set_name, objective=obj, instance=stem, run=run, seconds_wall=round(wall, 2), exit_code=code,
               cpus=list(cpus) if pinned else None, threads=THREADS[obj], **fields)
    try:
        ev = evaluate(inst, seqs)
        rec.update(value=ev[obj], all=ev, sequence=seqs, valid=True,
                   agrees=(ev["fmax"] == fields["reported_makespan"] and (obj == "fmax" or ev["tft"] == fields["reported_tft"])))
    except Exception as e:                                             # schedule missing or infeasible
        rec.update(value=None, valid=False, error=str(e)[:200])
    with lock:
        records.append(rec)
        with (out / "runs.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n"); fh.flush(); os.fsync(fh.fileno())
        tag = "" if rec["valid"] and rec.get("agrees") else "   !! " + ("value differs from the program's" if rec["valid"] else "INVALID")
        print(f"  {set_name} {obj} {stem} r{run}: {rec['value']}  {wall:.0f} s  gens {fields['generations']}{tag}", flush=True)


def campaign(tasks, out: Path, parallel: dict) -> list:
    """Run the tasks with the given parallelism."""
    out.mkdir(parents=True, exist_ok=True)
    done, records = set(), []
    if (out / "runs.jsonl").exists():
        for line in (out / "runs.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line); records.append(r)
                if r["valid"]:
                    done.add((r["set"], r["objective"], r["instance"], r["run"]))
    lock = threading.Lock()
    ncpu = os.cpu_count() or 1
    for obj in ("tft", "fmax"):
        todo = [t for t in tasks if t[1] == obj and t not in done]
        if not todo:
            continue
        slots = max(1, min(parallel[obj], ncpu // max(1, 2 * THREADS[obj]) or 1))
        width = ncpu // slots
        print(f"{obj}: {len(todo)} runs, {slots} at a time, {width} logical processors each", flush=True)
        queue = list(todo)

        def worker(slot):
            """Run tasks on one slot of CPUs."""
            cpus = range(slot * width, (slot + 1) * width)
            while True:
                with lock:
                    if not queue:
                        return
                    task = queue.pop(0)
                run_one(task, out, cpus, lock, records)
        threads = [threading.Thread(target=worker, args=(s,)) for s in range(slots)]
        [t.start() for t in threads]; [t.join() for t in threads]
    return records


def published_seconds() -> dict:
    """Read the published BRKGA+VND times per group."""
    out = defaultdict(list)
    if PUBLISHED.exists():
        with PUBLISHED.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                out[(r["set"], r["objective"], r["instance"])].append((float(r["value"]), float(r["seconds"])))
    return out


def main():
    """Command-line entry point."""
    ap = argparse.ArgumentParser()
    for flag in ("--plan", "--rehearsal", "--status", "--rebuild"):
        ap.add_argument(flag, action="store_true")
    ap.add_argument("--machine", default="minipc")
    ap.add_argument("--sets", default="I,II")
    ap.add_argument("--objectives", default="tft,fmax")
    ap.add_argument("--parallel-fmax", type=int, default=2)
    ap.add_argument("--parallel-tft", type=int, default=8)
    ap.add_argument("--max-runs", type=int, default=0, help="smoke: only the first N runs, written to results/smoke")
    ap.add_argument("--windows", action="store_true", help="allow a Windows build (diagnosis only; see the message)")
    a = ap.parse_args()
    parallel = {"fmax": a.parallel_fmax, "tft": a.parallel_tft}
    sets, objs = a.sets.split(","), a.objectives.split(",")
    picked = {s: sample(s) for s in sets}
    bad = [(s, r["stem"]) for s in sets for r in picked[s] if not same_instance(s, r["stem"])]
    if bad:
        raise SystemExit(f"!! the authors' file differs from Calmels' for {bad[:3]}")
    out = ROOT / "results" / "npm" / "brkga" / f"evaluation_instances_{a.machine}"
    tasks = [(s, o, r["stem"], k) for s in sets for o in objs for k in range(1, RUNS[o] + 1) for r in picked[s]]
    if a.max_runs:
        tasks = tasks[:a.max_runs]
        out = ROOT / "results" / "smoke" / f"brkga_reference_{a.machine}"
    pub = published_seconds()
    if a.plan or a.status:
        done = set()
        if (out / "runs.jsonl").exists():
            done = {(r["set"], r["objective"], r["instance"], r["run"]) for r in map(json.loads, (out / "runs.jsonl").read_text(encoding="utf-8").splitlines()) if r["valid"]}
        print("instances: " + ", ".join(f"SSP-NPM-{s} {len(picked[s])}" for s in sets) + "; the authors' files equal Calmels' on all of them")
        total = 0.0
        for s in sets:
            for o in objs:
                t = [x for x in tasks if x[0] == s and x[1] == o]
                sec = sum((sum(v[1] for v in pub[(s, o, x[2])]) / max(1, len(pub[(s, o, x[2])]))) for x in t if x not in done)
                total += sec / parallel[o]
                print(f"  SSP-NPM-{s:2s} {o:4s}: {sum(x in done for x in t):4d}/{len(t)} runs done; pending at the published times "
                      f"{sec / 3600:6.1f} h of runs, {sec / 3600 / parallel[o]:5.1f} h with {parallel[o]} at a time")
        print(f"pending: about {total / 3600:.1f} h ({total / 86400:.1f} days) if the runs take here what they took in the publication")
        print("output:", out)
        return
    if os.name == "nt" and not a.windows:
        raise SystemExit("!! run this under Linux (WSL2 on the same machine: wsl --install -d Ubuntu; sudo apt install -y g++ python3).\n"
                         "   Built for Windows, the authors' TFT program returned infeasible schedules on dense SSP-NPM-II instances\n"
                         "   (README.md); built for Linux on the same machine it did not.")
    find_gxx()
    info = build(a.rebuild)
    if a.rehearsal:
        out = ROOT / "results" / "smoke" / "brkga_reference"
        if out.exists():
            shutil.rmtree(out, ignore_errors=True)
        small = [r["stem"] for r in picked["I"][:4]] if "I" in picked else [r["stem"] for r in sample("I")[:4]]
        recs = campaign([("I", o, st, 1) for o in ("tft", "fmax") for st in small], out, parallel)
        ok = all(r["valid"] and r.get("agrees") for r in recs) and len(recs) == 8
        for r in recs:
            p = pub.get(("I", r["objective"], r["instance"]), [])
            print(f"    {r['objective']:4s} {r['instance']}: here {r['value']} in {r['seconds_wall']:.1f} s; published best {min(v[0] for v in p):.0f}, "
                  f"mean time {sum(v[1] for v in p) / len(p):.1f} s" if p else "")
        print("\nGO: the build runs, the schedules re-evaluate to the reported values" if ok else "\n!! NO-GO: see the lines marked with !! above")
        sys.exit(0 if ok else 1)
    proto = out / "protocol_brkga_reference.json"
    manifest = dict(method="BRKGA+VND, authors' sources unchanged (calmels_pt_brkga_git/ssp-npm)", build=info, runs=RUNS,
                    threads=THREADS, parallel=parallel, seed=SEED, per_cell=PER_CELL, machine=a.machine,
                    logical_processors=os.cpu_count(), python=platform.python_version())
    out.mkdir(parents=True, exist_ok=True)
    if proto.exists():
        stored = json.loads(proto.read_text(encoding="utf-8"))
        if stored["build"]["binary_sha256"] != info["binary_sha256"]:
            raise SystemExit("!! the binaries differ from the ones that started this campaign (bin/build.json). Do not mix builds.")
    else:
        proto.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    recs = campaign(tasks, out, parallel)
    ok = {(r["set"], r["objective"], r["instance"], r["run"]) for r in recs if r["valid"]}
    print(f"done: {sum(t in ok for t in tasks)} valid runs of {len(tasks)}"
          + ("" if all(t in ok for t in tasks) else "   !! some runs returned no feasible schedule; see the lines marked INVALID"))


if __name__ == "__main__":
    main()
