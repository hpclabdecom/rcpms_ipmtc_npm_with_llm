"""Agreement of the Python GPCA evaluation with the PT authors' C++ evaluator (validator_PT/harness2).
"""

from __future__ import annotations

import random
import re
import subprocess
import tempfile
from pathlib import Path

from ipmtc_core import evaluate_sequences, load_instance, write_oracle_input


def run(trials: int = 40) -> None:
    """Evaluate random schedules of random IPMTC-II instances with both evaluators and require equal
    makespans.
    """
    root = Path(__file__).resolve().parents[2]
    instances = sorted((root / "calmels_pt_brkga_git" / "PT-FMS" / "IPMTC" / "instance" / "ipmtc-ii").glob("*/*.PMTC"))
    oracle = root / "validator_PT" / "harness2.exe"
    if not oracle.exists():
        oracle = root / "validator_PT" / "harness2"
    if not oracle.exists():
        raise FileNotFoundError(f"compile the oracle first: {oracle}")
    rng = random.Random(20260801)
    sample = [instances[0], instances[len(instances) // 2], instances[-1]]
    with tempfile.TemporaryDirectory(prefix="ipmtc-oracle-") as directory:
        oracle_input = Path(directory) / "solution.txt"
        checked = 0
        for trial in range(trials):
            path = sample[trial % len(sample)]
            inst = load_instance(path)
            permutation = list(range(inst.jobs))
            rng.shuffle(permutation)
            cuts = [0, *sorted(rng.sample(range(1, inst.jobs), inst.machines - 1)),
                    inst.jobs]
            sequences = [permutation[cuts[i]:cuts[i + 1]]
                         for i in range(inst.machines)]
            python_value = evaluate_sequences(sequences, inst)
            write_oracle_input(oracle_input, sequences, inst)
            completed = subprocess.run(
                [str(oracle), "ipmtc", str(path), str(oracle_input)],
                check=True, capture_output=True, text=True,
            )
            match = re.search(r"EVAL\s+(\d+)", completed.stdout)
            if not match:
                raise AssertionError(f"oracle returned no value: {completed.stdout!r}")
            cpp_value = int(match.group(1))
            assert python_value == cpp_value, (
                f"trial {trial}, {path.name}: Python={python_value}, C++={cpp_value}"
            )
            checked += 1
    print(f"IPMTC differential oracle tests: OK ({checked} schedules)")


if __name__ == "__main__":
    run()
