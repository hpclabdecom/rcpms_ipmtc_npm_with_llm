"""Audit of RCPMS campaign results and the structural bounds of an instance.

Reads the .res files of a campaign, re-evaluates every schedule with the PT
authors' C++ evaluator (validator_PT/harness2), and computes the structural values
of the paper: C0, the exact optimum of the unfragmented regime (each used mold forms
one block, so the problem reduces to partitioning mold workloads plus setups among
the machines), the fragmented floor L1, and L_struct = min(C0, L1).
"""

from __future__ import annotations

import argparse
import ast
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
from typing import Dict, Iterable, List, Sequence, Tuple

from rcpms_core import evaluate, load_instance


REFERENCES = {
    (7, 8): (272.07, 1116.4, 925.8, 951.4),
    (7, 11): (269.88, 1061.6, 936.2, 948.6),
    (7, 13): (260.51, 1161.8, 923.2, 928.2),
    (8, 9): (396.70, 1152.6, 808.6, 824.4),
    (8, 11): (372.78, 1138.2, 811.2, 833.4),
    (8, 13): (350.73, 1055.8, 801.2, 813.6),
    (9, 10): (517.15, 1282.4, 808.0, 812.4),
    (9, 11): (277.13, 907.6, 757.2, 761.8),
    (9, 13): (417.87, 1006.4, 712.8, 722.2),
    (10, 11): (517.93, 1079.0, 790.2, 790.2),
    (10, 13): (695.33, 1202.0, 683.6, 710.0),
    (10, 17): (327.04, 826.6, 623.6, 634.6),
}


NAME_PATTERN = re.compile(
    r"(?:bseo_)?r(?P<run>\d+)_RCPMS_Instance_(?P<id>\d+)_"
    r"m=(?P<m>\d+)_n=(?P<n>\d+)_t=(?P<t>\d+)"
)


def list_after(text: str, marker: str) -> List[int]:
    """Return the integer list printed after a marker in a PT-format result file."""
    line = next(line for line in text.splitlines() if marker in line)
    value = line[line.index("["):line.rindex("]") + 1]
    return [int(item) for item in ast.literal_eval(value)]


def parse_result(path: Path) -> Dict[str, object]:
    """Parse one result file into its instance, run, makespan, permutation and cut vectors."""
    match = NAME_PATTERN.search(path.stem)
    if not match:
        raise ValueError(f"unexpected result filename: {path.name}")
    text = path.read_text(encoding="utf-8", errors="replace")
    objective_match = re.search(r"makespan\s*:\s*(\d+)", text)
    elapsed_match = re.search(r"elapsed_time\s*:\s*([0-9.]+)", text)
    if not objective_match:
        raise ValueError(f"no makespan in {path}")
    values = {key: int(value) for key, value in match.groupdict().items()}
    return {
        **values,
        "result_file": str(path.resolve()),
        "reported_makespan": int(objective_match.group(1)),
        "elapsed_seconds": float(elapsed_match.group(1)) if elapsed_match else math.nan,
        "permutation": list_after(text, "bestS"),
        "cut_start": list_after(text, "cut start set"),
        "cut_end": list_after(text, "cut end set"),
    }


def instance_path(directory: Path, instance_id: int) -> Path:
    """Return the path of RCPMS-II instance number instance_id in a directory."""
    matches = list(directory.glob(f"RCPMS_Instance_{instance_id}_*.txt"))
    if len(matches) != 1:
        raise FileNotFoundError(
            f"expected one instance {instance_id} in {directory}, found {len(matches)}")
    return matches[0]


def mould_workloads(inst: Dict[str, object]) -> List[int]:
    """Workload of each mold that at least one job requires (the set F of the paper; a declared mold that no job
    uses takes no part in the schedule and carries no setup)."""
    workloads = [0] * int(inst["t"])
    for tool, processing in zip(inst["tools"], inst["tax"]):
        workloads[int(tool)] += int(processing)
    used = sorted(set(int(tool) for tool in inst["tools"]))
    return [workloads[tool] for tool in used]


def fragmented_floor(inst: Dict[str, object]) -> int:
    """Lower bound L1 for schedules in which some mold is split: max of the largest workload and the
    average load with the mandatory extra setups.
    """
    workloads = mould_workloads(inst)
    total = sum(workloads)
    setups = max(0, len(workloads) + 1 - int(inst["m"]))
    return max(max(workloads),
               math.ceil((total + int(inst["change"]) * setups) / int(inst["m"])))


def _partition_feasible(weights: Sequence[int], machines: int, target: int) -> bool:
    """Decide whether the weights can be packed onto the machines with every load at most target (exact
    depth-first search).
    """
    ordered = tuple(sorted((int(value) for value in weights), reverse=True))
    if not ordered:
        return True
    if ordered[0] > target or sum(ordered) > machines * target:
        return False
    loads = [0] * machines

    def place(position: int) -> bool:
        """Place the item at position and recurse, skipping machines with an already tried load."""
        if position == len(ordered):
            return True
        item = ordered[position]
        seen_loads = set()
        for machine in range(machines):
            load = loads[machine]
            if load in seen_loads or load + item > target:
                continue
            seen_loads.add(load)
            loads[machine] += item
            if place(position + 1):
                return True
            loads[machine] -= item
            if load == 0:
                break
        return False

    return place(0)


def exact_unfragmented_optimum(inst: Dict[str, object]) -> int:
    """Return C0: the least makespan over partitions of (mold workload + setup) among the machines,
    found by searching the smallest feasible target.
    """
    delta = int(inst["change"])
    machines = int(inst["m"])
    weights = sorted((value + delta for value in mould_workloads(inst)),
                     reverse=True)
    if len(weights) < machines:
        raise ValueError("the unfragmented bound needs at least one used mold per machine")
    lower = max(weights[0], math.ceil(sum(weights) / machines))
    greedy_loads = [0] * machines
    for weight in weights:
        machine = min(range(machines), key=lambda index: greedy_loads[index])
        greedy_loads[machine] += weight
    upper = max(greedy_loads)
    while lower < upper:
        middle = (lower + upper) // 2
        if _partition_feasible(weights, machines, middle):
            upper = middle
        else:
            lower = middle + 1
    return lower - delta


def structural_values(inst: Dict[str, object]) -> Tuple[int, int, int]:
    """Return (C0, L1, L_struct) of an instance."""
    c0 = exact_unfragmented_optimum(inst)
    l1 = fragmented_floor(inst)
    return c0, l1, min(c0, l1)


def write_csv(path: Path, rows: Sequence[Dict[str, object]]) -> None:
    """Write a list of dictionaries to CSV with the union of their keys as header."""
    fields: List[str] = []
    for row in rows:
        for field in row:
            if field not in fields:
                fields.append(field)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def cpp_oracle(executable: Path, instance: Path, row: Dict[str, object],
               oracle_input: Path) -> int:
    """Evaluate a schedule with the PT authors' evaluator (harness2) and return its makespan."""
    oracle_input.parent.mkdir(parents=True, exist_ok=True)
    oracle_input.write_text("\n".join(
        " ".join(map(str, row[field]))
        for field in ("permutation", "cut_start", "cut_end")
    ) + "\n", encoding="utf-8")
    completed = subprocess.run(
        [str(executable), "rcpms", str(instance), str(oracle_input)],
        check=True, capture_output=True, text=True,
    )
    match = re.search(r"EVAL\s+(\d+)", completed.stdout)
    if not match:
        raise RuntimeError(f"oracle returned no value: {completed.stdout!r}")
    return int(match.group(1))


def audit(source: Path, instances: Path, oracle: Path, output: Path
          ) -> Tuple[List[Dict[str, object]], List[Dict[str, object]],
                     List[Dict[str, object]]]:
    """Re-evaluate every result of a campaign, compare with the recorded makespan and the structural
    bounds, and write the audit tables.
    """
    files = sorted(source.rglob("*.res"), key=lambda path: path.name)
    if not files:
        raise FileNotFoundError(f"no .res files below {source}")
    rows = [parse_result(path) for path in files]
    seen = set()
    for row in rows:
        key = (int(row["id"]), int(row["run"]))
        if key in seen:
            raise ValueError(f"duplicate instance/run: {key}")
        seen.add(key)
        inst_path = instance_path(instances, int(row["id"]))
        inst = load_instance(str(inst_path))
        if sorted(row["permutation"]) != list(range(int(inst["n"]))):
            raise AssertionError(f"invalid job coverage in {row['result_file']}")
        evaluated = evaluate(row["permutation"], row["cut_start"],
                             row["cut_end"], inst)
        row["python_makespan"] = evaluated
        row["python_validated"] = evaluated == int(row["reported_makespan"])
        if not row["python_validated"]:
            raise AssertionError(
                f"Python mismatch in {row['result_file']}: "
                f"reported={row['reported_makespan']}, evaluated={evaluated}")

    per_instance: Dict[int, List[Dict[str, object]]] = defaultdict(list)
    for row in rows:
        per_instance[int(row["id"])].append(row)
    instance_rows: List[Dict[str, object]] = []
    for instance_id, values in sorted(per_instance.items()):
        values.sort(key=lambda row: int(row["run"]))
        objectives = [int(row["python_makespan"]) for row in values]
        best = min(values, key=lambda row: (int(row["python_makespan"]),
                                            int(row["run"])))
        path = instance_path(instances, instance_id)
        inst = load_instance(str(path))
        c0, l1, floor = structural_values(inst)
        oracle_value = cpp_oracle(
            oracle, path, best,
            output / "oracle_inputs" / f"RCPMS_Instance_{instance_id}.txt")
        if oracle_value != int(best["python_makespan"]):
            raise AssertionError(
                f"C++ mismatch for instance {instance_id}: "
                f"Python={best['python_makespan']}, C++={oracle_value}")
        instance_rows.append({
            "instance_id": instance_id, "m": int(best["m"]),
            "n": int(best["n"]), "l": int(best["t"]),
            "runs": len(values), "best": min(objectives),
            "mean": statistics.fmean(objectives),
            "standard_deviation": statistics.pstdev(objectives),
            "C0_unfragmented_optimum": c0,
            "L1_fragmented_floor": l1,
            "structural_floor": floor,
            "C0_over_L1": c0 / l1,
            "gap_to_floor_pct": 100.0 * (min(objectives) - floor) / floor,
            "certified_optimal": min(objectives) == floor,
            "best_run": int(best["run"]), "oracle_makespan": oracle_value,
            "oracle_validated": True,
            "best_result_file": best["result_file"],
        })

    by_group: Dict[Tuple[int, int], List[Dict[str, object]]] = defaultdict(list)
    for row in instance_rows:
        by_group[(int(row["m"]), int(row["l"]))].append(row)
    group_rows: List[Dict[str, object]] = []
    for group, values in sorted(by_group.items()):
        ids = {int(row["instance_id"]) for row in values}
        group_runs = [int(row["python_makespan"]) for row in rows
                      if int(row["id"]) in ids]
        time_ref, brkga, pt, control = REFERENCES[group]
        s_star = statistics.fmean(int(row["best"]) for row in values)
        mu = statistics.fmean(group_runs)
        mean_within_sigma = statistics.fmean(
            float(row["standard_deviation"]) for row in values)
        group_rows.append({
            "m": group[0], "l": group[1], "instances": len(values),
            "runs_per_instance_min": min(int(row["runs"]) for row in values),
            "runs_per_instance_max": max(int(row["runs"]) for row in values),
            "T_seconds": time_ref, "BRKGA_S_star": brkga,
            "PT_S_star": pt, "GPT55_control_S_star": control,
            "BSEO_S_star": s_star, "BSEO_mu": mu,
            "mean_within_instance_sigma": mean_within_sigma,
            "all_run_sigma": statistics.pstdev(group_runs),
            "gap_to_PT_pct": 100.0 * (s_star - pt) / pt,
            "ahead_of_PT": s_star < pt,
            "ties_PT": s_star == pt,
            "certified_instances": sum(bool(row["certified_optimal"])
                                       for row in values),
        })

    write_csv(output / "run_audit.csv", rows)
    write_csv(output / "instance_summary.csv", instance_rows)
    write_csv(output / "group_summary.csv", group_rows)
    report = {
        "result_files": len(files), "instances": len(instance_rows),
        "minimum_runs_per_instance": min(int(row["runs"]) for row in instance_rows),
        "maximum_runs_per_instance": max(int(row["runs"]) for row in instance_rows),
        "groups_ahead_of_PT": sum(bool(row["ahead_of_PT"]) for row in group_rows),
        "groups_tied_with_PT": sum(bool(row["ties_PT"]) for row in group_rows),
        "certified_optimal_instances": sum(bool(row["certified_optimal"])
                                           for row in instance_rows),
        "mean_best_gap_to_floor_pct": statistics.fmean(
            float(row["gap_to_floor_pct"]) for row in instance_rows),
        "maximum_best_gap_to_floor_pct": max(
            float(row["gap_to_floor_pct"]) for row in instance_rows),
        "instances_C0_below_L1": sum(
            int(row["C0_unfragmented_optimum"]) < int(row["L1_fragmented_floor"])
            for row in instance_rows),
        "minimum_C0_over_L1": min(float(row["C0_over_L1"])
                                    for row in instance_rows),
        "maximum_C0_over_L1": max(float(row["C0_over_L1"])
                                    for row in instance_rows),
    }
    (output / "audit_summary.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return rows, instance_rows, group_rows


def main(argv: Sequence[str] | None = None) -> int:
    """Command-line entry point of the audit."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--instances", type=Path,
                        default=Path(__file__).resolve().parent.parent.parent / "calmels_pt_brkga_git" / "PT-FMS" / "RCPMS" / "instance" / "RCPMSII")
    parser.add_argument("--oracle", type=Path,
                        default=next((p for p in (Path(__file__).resolve().parent.parent.parent / "validator_PT" / "harness2", Path(__file__).resolve().parent.parent.parent / "validator_PT" / "harness2.exe") if p.exists()), Path(__file__).resolve().parent.parent.parent / "validator_PT" / "harness2"))
    parser.add_argument("--output", type=Path,
                        default=Path(__file__).resolve().parent.parent.parent / "results" / "rcpms" / "fable5" / "full_16w_minipc" / "rcpms_10runs")
    args = parser.parse_args(argv)
    _, _, groups = audit(args.source, args.instances, args.oracle, args.output)
    for row in groups:
        verdict = "AHEAD" if row["ahead_of_PT"] else (
            "TIE" if row["ties_PT"] else "BEHIND")
        print(f"m={row['m']} l={row['l']} S*={row['BSEO_S_star']:.2f} "
              f"mu={row['BSEO_mu']:.2f} PT={row['PT_S_star']:.2f} "
              f"gap={row['gap_to_PT_pct']:+.2f}% {verdict}")
    print((args.output / "audit_summary.json").read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
