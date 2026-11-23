from __future__ import annotations

import csv
import os
import re
from pathlib import Path
from typing import Dict, List, Optional

HERE = Path(__file__).resolve().parent


def _find_root() -> Path:
    p = HERE
    while p != p.parent:
        if (p / "calmels_pt_git").is_dir():
            return p
        p = p.parent
    raise SystemExit("repository root (the folder that contains calmels_pt_git/) not found")


ROOT = _find_root()
PT_FMS = ROOT / "calmels_pt_git" / "PT-FMS"
BIN_DIR = HERE / "bin"
EXE = ".exe" if os.name == "nt" else ""

PROBLEMS = ("rcpms", "ipmtc")

MANIFESTS = {
    "rcpms": ROOT / "calibration_instances" / "rcpms" / "manifest_rcpms.csv",
    "ipmtc": ROOT / "calibration_instances" / "ipmtc" / "manifest_ipmtc.csv",
}
EVAL_MANIFESTS = {
    "rcpms": ROOT / "evaluation_instances" / "rcpms" / "manifest_rcpms.csv",
    "ipmtc": ROOT / "evaluation_instances" / "ipmtc" / "manifest_ipmtc.csv",
}
SAMPLE_MANIFESTS = {"calibration": MANIFESTS, "evaluation": EVAL_MANIFESTS}
DEFAULT_SAMPLE = "evaluation"

RESULTS = {
    "rcpms": ROOT / "results" / "rcpms" / "pt",
    "ipmtc": ROOT / "results" / "ipmtc" / "pt",
}

SMOKE = ROOT / "results" / "smoke"

DEFAULT_MACHINE = {"rcpms": "minipc", "ipmtc": "xeon"}
EXPECTED_THREADS = {"minipc": 16, "xeon": 44}

# --STOP_PTL equal to --PTL: every run performs the full number of temperature exchanges (the PT version of the
# published runs).
RCPMS_FLAGS = ["--TEMP_INIT", "0.1", "--TEMP_FIM", "0.5", "--N_REPLICAS", "20", "--MCL", "500",
               "--PTL", "400", "--TEMP_DIST", "3", "--MOV_TYPE", "1", "--MOV_FORCE", "1",
               "--TYPE_UPDATE", "1", "--TEMP_UPDATE", "50", "--STOP_PTL", "400"]
IPMTC_FLAGS = ["--TEMP_INIT", "0.1", "--TEMP_FIM", "0.5", "--N_REPLICAS", "16", "--MCL", "400",
               "--PTL", "75000", "--TEMP_DIST", "1", "--MOV_TYPE", "1", "--MOV_FORCE", "1",
               "--TYPE_UPDATE", "2", "--TEMP_UPDATE", "20000", "--STOP_PTL", "75000"]

CONFIGS: Dict[tuple, dict] = {
    ("rcpms", "makespan"): dict(
        binary="mainRCPMS", flags=RCPMS_FLAGS, smoke={"--MCL": "50", "--PTL": "20", "--STOP_PTL": "20"},
        published="RCPMS/result/exec_{k}",
        evidence="RCPMS/start.sh; all 2698 logs of RCPMS/result/exec_1..10 record Min 0.1, Max 0.5, "
                 "Temp div 20, MCL 500, PTL 400; Almeida, Lima and Carvalho (2025), section 8.1 and Table B.14 (configuration 27)"),
    ("ipmtc", "makespan"): dict(
        binary="mainIPMTC", flags=IPMTC_FLAGS, smoke={"--MCL": "50", "--PTL": "200", "--STOP_PTL": "200"},
        published="IPMTC/result/exec_{k}_N",
        evidence="IPMTC/start.sh passes the flags inside the instance list, which is not in the repository; "
                 "all instanceLarge logs of IPMTC/result/exec_1_N..exec_10_N record Min 0.1, Max 0.5, "
                 "Temp div 16, MCL 400, PTL 75000; the other flags are from Almeida, Lima and Carvalho (2025), section 7.1 and "
                 "Table B.12 (configuration 28: linear distribution=1, 2-opt=1, match acceptance rates=2, "
                 "rate 20000); MOV_FORCE 1 is the default of mainIPMTC.cpp and the value of the README example"),
}

DEFAULT_OBJECTIVES = {"rcpms": ["makespan"], "ipmtc": ["makespan"]}


def objectives_of(problem: str) -> List[str]:
    return [o for (p, o) in CONFIGS if p == problem]


def read_manifest(problem: str, sample: str = DEFAULT_SAMPLE) -> List[dict]:
    with SAMPLE_MANIFESTS[sample][problem].open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["path"] = ROOT / "calmels_pt_git" / row["source"]
    return rows


def published_log(problem: str, objective: str, stem: str, run: int) -> Path:
    folder = CONFIGS[(problem, objective)]["published"].format(k=run)
    return PT_FMS / folder / f"PT_{stem}.txt"


def pt_input_text(problem: str, path: Path) -> str:
    return path.read_text(encoding="utf-8")


def pt_input_name(problem: str, row: dict) -> str:
    return Path(row["source"]).name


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


def parse_log(path: Path) -> Optional[dict]:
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
