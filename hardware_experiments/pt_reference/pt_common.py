"""Shared definitions of the PT hardware control: paths, PT configurations per problem and objective,
evaluation and calibration sample manifests, PT input conversion and PT log parsing.
"""
from __future__ import annotations

import csv
import os
import re
from pathlib import Path
from typing import Dict, List, Optional

HERE = Path(__file__).resolve().parent


def _find_root() -> Path:
    """Return the repository root: the first parent folder that contains calmels_pt_brkga_git/."""
    p = HERE
    while p != p.parent:
        if (p / "calmels_pt_brkga_git").is_dir():
            return p
        p = p.parent
    raise SystemExit("repository root (the folder that contains calmels_pt_brkga_git/) not found")


ROOT = _find_root()
PT_FMS = ROOT / "calmels_pt_brkga_git" / "PT-FMS"
BIN_DIR = HERE / "bin"
EXE = ".exe" if os.name == "nt" else ""

PROBLEMS = ("rcpms", "ipmtc")

MANIFESTS = {
    "rcpms": ROOT / "calibration_instances" / "rcpms" / "manifest_rcpms.csv",
    "ipmtc": ROOT / "calibration_instances" / "ipmtc" / "manifest_ipmtc.csv",
    "npm": ROOT / "calibration_instances" / "npm" / "ssp-npm-set-ii" / "ours" / "manifest_npm_setII.csv",
}
EVAL_MANIFESTS = {
    "rcpms": ROOT / "evaluation_instances" / "rcpms" / "manifest_rcpms.csv",
    "ipmtc": ROOT / "evaluation_instances" / "ipmtc" / "manifest_ipmtc.csv",
    "npm": ROOT / "evaluation_instances" / "npm" / "ssp-npm-set-ii" / "manifest_npm_setII.csv",
}
SAMPLE_MANIFESTS = {"calibration": MANIFESTS, "evaluation": EVAL_MANIFESTS}
DEFAULT_SAMPLE = "evaluation"

RESULTS = {
    "rcpms": ROOT / "results" / "rcpms" / "pt",
    "ipmtc": ROOT / "results" / "ipmtc" / "pt",
    "npm": ROOT / "results" / "npm" / "ssp-npm-set-ii" / "pt",
}

SMOKE = ROOT / "results" / "smoke"

DEFAULT_MACHINE = {"rcpms": "minipc", "ipmtc": "xeon", "npm": "minipc"}
EXPECTED_THREADS = {"minipc": 16, "xeon": 44}

# --STOP_PTL equal to --PTL: every run performs the full number of temperature exchanges (the PT version of the
# published runs); the SSP-NPM programs have no such option and always run the full PTL.
RCPMS_FLAGS = ["--TEMP_INIT", "0.1", "--TEMP_FIM", "0.5", "--N_REPLICAS", "20", "--MCL", "500",
               "--PTL", "400", "--TEMP_DIST", "3", "--MOV_TYPE", "1", "--MOV_FORCE", "1",
               "--TYPE_UPDATE", "1", "--TEMP_UPDATE", "50", "--STOP_PTL", "400"]
IPMTC_FLAGS = ["--TEMP_INIT", "0.1", "--TEMP_FIM", "0.5", "--N_REPLICAS", "16", "--MCL", "400",
               "--PTL", "75000", "--TEMP_DIST", "1", "--MOV_TYPE", "1", "--MOV_FORCE", "1",
               "--TYPE_UPDATE", "2", "--TEMP_UPDATE", "20000", "--STOP_PTL", "75000"]
NPM_MAKESPAN_EJOR_FLAGS = ["--TEMP_INIT", "0.01", "--TEMP_FIM", "5", "--N_REPLICAS", "40", "--MCL", "500",
                           "--PTL", "2000", "--TEMP_DIST", "1", "--MOV_TYPE", "7", "--MOV_FORCE", "1",
                           "--TYPE_UPDATE", "1", "--TEMP_UPDATE", "1000"]
NPM_MAKESPAN_XLSX_FLAGS = ["--TEMP_INIT", "0.2", "--TEMP_FIM", "10", "--N_REPLICAS", "30", "--MCL", "500",
                           "--PTL", "1000", "--TEMP_DIST", "1", "--MOV_TYPE", "5", "--MOV_FORCE", "1",
                           "--TYPE_UPDATE", "0"]
NPM_TFT_FLAGS = ["--TEMP_INIT", "0.2", "--TEMP_FIM", "20", "--N_REPLICAS", "40", "--MCL", "400",
                 "--PTL", "500", "--TEMP_DIST", "1", "--MOV_TYPE", "3", "--MOV_FORCE", "1",
                 "--TYPE_UPDATE", "1", "--TEMP_UPDATE", "1", "--TFT", "1"]

CONFIGS: Dict[tuple, dict] = {
    ("rcpms", "makespan"): dict(
        binary="mainRCPMS", flags=RCPMS_FLAGS, smoke={"--MCL": "50", "--PTL": "20", "--STOP_PTL": "20"},
        published="RCPMS/result/exec_{k}",
        evidence="RCPMS/start.sh; all 2698 logs of RCPMS/result/exec_1..10 record Min 0.1, Max 0.5, "
                 "Temp div 20, MCL 500, PTL 400; paperPT.pdf section 8.1 and Table B.14 (configuration 27)"),
    ("ipmtc", "makespan"): dict(
        binary="mainIPMTC", flags=IPMTC_FLAGS, smoke={"--MCL": "50", "--PTL": "200", "--STOP_PTL": "200"},
        published="IPMTC/result/exec_{k}_N",
        evidence="IPMTC/start.sh passes the flags inside the instance list, which is not in the repository; "
                 "all instanceLarge logs of IPMTC/result/exec_1_N..exec_10_N record Min 0.1, Max 0.5, "
                 "Temp div 16, MCL 400, PTL 75000; the other flags are from paperPT.pdf section 7.1 and "
                 "Table B.12 (configuration 28: linear distribution=1, 2-opt=1, match acceptance rates=2, "
                 "rate 20000); MOV_FORCE 1 is the default of mainIPMTC.cpp and the value of the README example"),
    ("npm", "makespan"): dict(
        binary="mainNPM_makespan", flags=NPM_MAKESPAN_EJOR_FLAGS, smoke={"--MCL": "50", "--PTL": "50"},
        published="NPM/result/20pt_2Swap/exec_{k}",
        evidence="the logs of NPM/result/20pt_2Swap reproduce Table 5 of EJOR_PT_SSP_NPM.pdf (class means, "
                 "4 of 6 classes exactly) and the PT budgets of our Set-II campaign "
                 "(campanha_setII.PT_FMAX); they record Min 0.01, Max 5, Temp div 40, MCL 500, PTL 2000, "
                 "which is the commented line of NPM/start.sh (MOV_TYPE 7 = random 2-opt/2-swap, "
                 "TYPE_UPDATE 1, TEMP_UPDATE 1000); the logs have no makespan/Trocas lines, i.e. they "
                 "were written by NPM/source/makespan"),
    ("npm", "tft"): dict(
        binary="mainNPM", flags=NPM_TFT_FLAGS, smoke={"--MCL": "50", "--PTL": "50"},
        published="NPM/result/TFT_NPMII/exec_{k}",
        evidence="NPM/startTFT.sh; the logs of NPM/result/TFT_NPMII record Min 0.2, Max 20, Temp div 40, "
                 "MCL 400, PTL 500, reproduce Table 7 of EJOR_PT_SSP_NPM.pdf and match run by run "
                 "(value and time, 4799 of 4800) the PT_TFT_NPM_II sheet of the authors' SSP-NPM.xlsx. "
                 "Sources NPM/source as provided by the PT authors (the program of their TFT runs). Every log is "
                 "checked against the instance file (npm_eligibility); 11 of the 4800 published TFT logs describe an "
                 "infeasible schedule (a job on a machine whose magazine does not hold its tools, flagged by the program "
                 "as Erro sol > 0) and are excluded from every comparison"),
    ("npm", "makespan_xlsx"): dict(
        binary="mainNPM", flags=NPM_MAKESPAN_XLSX_FLAGS, smoke={"--MCL": "50", "--PTL": "50"},
        published="NPM/result/npmII/exec_{k}",
        evidence="active line of NPM/start.sh; the logs of NPM/result/npmII record Min 0.2, Max 10, "
                 "Temp div 30, MCL 500, PTL 1000 and match run by run the PT_NPM_II sheet of the "
                 "authors' SSP-NPM.xlsx (source of opus5x_fable5x/npm/reference/pt_por_instancia_superseded_npmII.csv), "
                 "not Table 5 of the EJOR paper"),
}

DEFAULT_OBJECTIVES = {"rcpms": ["makespan"], "ipmtc": ["makespan"], "npm": ["makespan", "tft"]}


def objectives_of(problem: str) -> List[str]:
    """Return the objectives configured for a problem."""
    return [o for (p, o) in CONFIGS if p == problem]


def read_manifest(problem: str, sample: str = DEFAULT_SAMPLE) -> List[dict]:
    """Read the instance manifest of a sample (evaluation or calibration) for a problem."""
    with SAMPLE_MANIFESTS[sample][problem].open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["path"] = ROOT / "calmels_pt_brkga_git" / row["source"]
    return rows


def published_log(problem: str, objective: str, stem: str, run: int) -> Path:
    """Return the published PT log of an (instance, run)."""
    folder = CONFIGS[(problem, objective)]["published"].format(k=run)
    return PT_FMS / folder / f"PT_{stem}.txt"


def pt_input_text(problem: str, path: Path) -> str:
    """Return the instance text in the input format of the PT program."""
    text = path.read_text(encoding="utf-8")
    if problem != "npm":
        return text
    lines = []
    for line in text.splitlines():
        tokens = [t for t in line.strip().split(";") if t not in ("NA", "")]
        if tokens:
            lines.append(" ".join(tokens))
    return "\n".join(lines) + "\n"


def pt_input_name(problem: str, row: dict) -> str:
    """Return the file name the PT program expects for an instance."""
    return row["stem"] + ".txt" if problem == "npm" else Path(row["source"]).name


_KEYS = [
    ("instance_file", ("Instance filename",)),
    ("tmin", ("Min temperature", "Min temp")),
    ("tmax", ("Max temperature", "Max temp")),
    ("value", ("Melhor Solu", "Best sol")),
    ("replicas", ("Temp div",)),
    ("mcl", ("MCL",)),
    ("ptl", ("PTL",)),
    ("elapsed_ms", ("Elapsed time was",)),
    ("makespan", ("makespan",)),
    ("switches", ("Trocas",)),
    ("erro_sol", ("Erro sol",)),
]


NPM_INSTANCES = ROOT / "calmels_pt_brkga_git" / "ILS_SSP-NPM" / "Heuristics" / "instances" / "SSP-NPM-II"


def npm_instance_path(stem: str) -> Path:
    """Return the Calmels file of an SSP-NPM instance stem."""
    return NPM_INSTANCES / f"{stem}.csv"


def npm_eligibility(log: dict, instance_csv: Path) -> dict:
    """Independent feasibility check of an SSP-NPM PT log against the instance file (SSP-NPM-II format:
    line 1 `m;n;l`, line 2 magazine capacities, line 3 switch costs, m lines of processing times, l lines of the
    tool x job incidence). In the log, the numbers after `Machine k :` are the jobs of that machine (0-based),
    preceded by their count in the logs of the TFT program. Returns dict(partition_ok, violations=[(machine 1-based, job,
    tools, capacity)]). A schedule is valid when partition_ok and no violation."""
    rows = [[t for t in line.strip().split(";") if t not in ("", "NA")]
            for line in instance_csv.read_text(encoding="utf-8").splitlines() if line.strip()]
    m, n, l = (int(x) for x in rows[0][:3])
    caps = [int(x) for x in rows[1][:m]]
    tools_per_job = [0] * n
    for line in rows[3 + m:3 + m + l]:
        for j, v in enumerate(line[:n]):
            if v not in ("0", "0.0"):
                tools_per_job[j] += 1
    seen = []
    violations = []
    machines = log.get("machines", [])
    # The TFT program writes "Machine k : <count> <jobs...>", the makespan program "Machine k : <jobs...>".
    # The format is decided for the whole log by which reading covers the n jobs exactly.
    prefixed = sum(len(mc) for mc in machines) != n and sum(max(len(mc) - 1, 0) for mc in machines) == n \
        and all(mc and mc[0] == len(mc) - 1 for mc in machines)
    for k, machine in enumerate(machines):
        jobs = machine[1:] if prefixed else machine
        for j in jobs:
            seen.append(j)
            if 0 <= j < n and tools_per_job[j] > caps[k]:
                violations.append((k + 1, j, tools_per_job[j], caps[k]))
    partition_ok = sorted(seen) == list(range(n))
    return dict(partition_ok=partition_ok, violations=violations)


def npm_log_valid(log: dict, stem: str) -> bool:
    """True when an SSP-NPM PT log describes a feasible schedule: not flagged by the program (Erro sol = 0) and
    cleared by npm_eligibility against the instance file. Logs of other problems are always valid."""
    if log is None:
        return False
    if int(log.get("erro_sol", 0) or 0) > 0:
        return False
    inst = npm_instance_path(stem)
    if not inst.is_file():
        return True
    chk = npm_eligibility(log, inst)
    return bool(chk["partition_ok"]) and not chk["violations"]


def parse_log(path: Path) -> Optional[dict]:
    """Parse a PT log: best value, elapsed time, schedule and run metadata; None if the log is
    incomplete.
    """
    try:
        raw = Path(path).read_bytes()
    except OSError:
        return None
    text = raw.decode("utf-8", errors="replace")
    out: dict = {"machines": []}
    for line in text.splitlines():
        if re.match(r"^(Machine|Maquina|M.quina)\s+\d+\s*:", line):
            out["machines"].append([int(t) for t in line.split(":", 1)[1].split()])
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        for name, prefixes in _KEYS:
            if name not in out and any(key.startswith(p) for p in prefixes):
                out[name] = value.strip()
                break
    if "value" not in out or "elapsed_ms" not in out:
        return None
    for name in ("value", "tmin", "tmax"):
        if name in out:
            out[name] = float(out[name])
    for name in ("replicas", "mcl", "ptl", "elapsed_ms", "makespan", "switches", "erro_sol"):
        if name in out:
            out[name] = int(float(out[name]))
    return out


RUN_RE = re.compile(r"^PT_(?P<stem>.+)_r(?P<run>\d+)\.txt$")
