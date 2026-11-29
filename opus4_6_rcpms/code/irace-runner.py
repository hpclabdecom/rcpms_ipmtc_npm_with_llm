#!/usr/bin/env python3
"""irace target runner of GRASP-PT/AC: solve one instance with the candidate configuration and print
the makespan.
"""
from __future__ import annotations

import sys
import os
from pathlib import Path
from typing import Sequence

_HERE   = Path(os.path.dirname(os.path.abspath(__file__)))
_SOLVER = _HERE / "grasp_pt_rcpms.py"

MAX_TIME_TUNING:    float = float(os.environ.get("IRACE_RCPMS_TIME_LIMIT", 300.0))
MAX_TIME_BENCHMARK: float = float(os.environ.get("RCPMS_BENCHMARK_TIME", 272.0))


def _import_solver():
    """Import grasp_pt_rcpms.py from this folder."""
    import importlib.util
    if "grasp_pt_rcpms" in sys.modules:
        return sys.modules["grasp_pt_rcpms"]
    spec = importlib.util.spec_from_file_location("grasp_pt_rcpms", _SOLVER)
    mod  = importlib.util.module_from_spec(spec)
    sys.modules["grasp_pt_rcpms"] = mod
    spec.loader.exec_module(mod)
    return mod


def _parse_irace_argv(argv: list[str]) -> tuple[str, int, dict]:
    """Parse the instance, seed and candidate parameters from the irace command line."""
    flag_start = None
    for i, a in enumerate(argv):
        if a.startswith("--"):
            flag_start = i
            break

    if flag_start is None:
        raise ValueError("Nenhum parametro --flag encontrado.")

    fixed     = argv[:flag_start]
    flag_args = argv[flag_start:]

    if len(fixed) < 4:
        raise ValueError(f"Campos fixos insuficientes: {fixed}")

    seed     = int(fixed[2])
    instance = fixed[3]

    hyperparams: dict = {}
    it = iter(flag_args)
    for token in it:
        key   = token.lstrip("-")
        value = next(it)
        for cast in (int, float, str):
            try:
                hyperparams[key] = cast(value)
                break
            except ValueError:
                continue

    return instance, seed, hyperparams


def _parse_args_file(args_file: str, instance: str) -> tuple[str, int, dict]:
    """Parse the instance, seed and parameters from an arguments file."""
    path = Path(args_file)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo de args nao encontrado: {args_file}")

    line   = path.read_text().strip()
    tokens = line.split()

    hyperparams: dict = {}
    it = iter(tokens)
    for token in it:
        if not token.startswith("--"):
            continue
        key   = token.lstrip("-")
        value = next(it, None)
        if value is None:
            break
        for cast in (int, float, str):
            try:
                hyperparams[key] = cast(value)
                break
            except ValueError:
                continue

    return instance, 0, hyperparams


def _run_solver(instance: str, seed: int, hyperparams: dict,
                max_time: float = MAX_TIME_TUNING):
    """Run the solver once within the time limit and return the best schedule and makespan."""
    solver = _import_solver()
    inst   = solver.load_instance(instance)

    n_replicas = int(hyperparams.get("n_replicas", 20))
    mcl        = int(hyperparams.get("mcl",        500))
    ptl        = int(hyperparams.get("ptl",        400))
    temp_init  = float(hyperparams.get("temp_init", 0.1))
    temp_fim   = float(hyperparams.get("temp_fim",  0.5))
    vnd_delta  = int(hyperparams.get("vnd_delta",  10))

    if temp_fim < temp_init:
        temp_init, temp_fim = temp_fim, temp_init
    if temp_fim <= temp_init:
        temp_fim = temp_init * 2.0

    workers = max(1, int(os.environ.get("IRACE_RCPMS_WORKERS", "1")))

    best_sol, best_ms = solver.parallel_tempering(
        inst       = inst,
        workers    = workers,
        n_replicas = n_replicas,
        mcl        = mcl,
        ptl        = ptl,
        temp_init  = temp_init,
        temp_fim   = temp_fim,
        vnd_delta  = vnd_delta,
        max_time   = max_time,
        max_iter   = None,
        seed       = seed,
        verbose    = False,
    )

    recomputed = solver.evaluate(best_sol, inst)
    if recomputed != best_ms:
        raise RuntimeError(
            f"Validacao interna falhou: {best_ms} != {recomputed}"
        )

    return solver, inst, best_sol, best_ms


def _save_log(solver, inst: dict, best_sol, best_ms: int,
              instance_path: str, out_dir: str = "resultados") -> str:
    """Write the schedule of a run in the PT result format."""
    instance_name = Path(instance_path).stem

    Path(out_dir).mkdir(parents=True, exist_ok=True)
    out_path = str(Path(out_dir) / f"{instance_name}.txt")

    tools = inst['tools']
    m     = inst['m']

    flat:      list[int]             = []
    cut_start: list[int]             = []
    cut_end:   list[int]             = []
    block_pos: list[tuple[int, int]] = []

    pos = 0
    for i in range(m):
        cut_start.append(pos)
        seq = best_sol[i]
        flat.extend(seq)
        prev_f = -1
        for k, j in enumerate(seq):
            f = tools[j]
            if f != prev_f:
                block_pos.append((pos + k, f))
                prev_f = f
        pos += len(seq)
        cut_end.append(pos)

    sol_str = "[" + ", ".join(str(j) for j in flat) + "]"
    cs_str  = "[" + ", ".join(str(c) for c in cut_start) + "]"
    ce_str  = "[" + ", ".join(str(c) for c in cut_end) + "]"
    bp_str  = "[" + ", ".join(f"{p}={f}" for p, f in block_pos) + "]"

    with open(out_path, "w") as fh:
        fh.write(f"instance   : {instance_name}\n")
        fh.write(f"makespan   : {best_ms}\n")
        fh.write(f"\n")
        fh.write(f"simulation_run makespan : {best_ms} bestS : {sol_str}\n")
        fh.write(f"cut start set: {cs_str}\n")
        fh.write(f"cut end set: {ce_str}\n")
        fh.write(f"block pos set: {bp_str}\n")

    return out_path


def main(argv: Sequence[str] | None = None) -> int:
    """Run GRASP-PT/AC once and print the makespan for irace."""
    args = list(sys.argv[1:] if argv is None else argv)

    if len(args) >= 2 and args[0] == "--args-file":
        args_file = args[1]

        seed_override = None
        remaining     = args[2:]
        if len(remaining) >= 2 and remaining[0] == "--seed":
            try:
                seed_override = int(remaining[1])
                remaining     = remaining[2:]
            except ValueError:
                pass

        instance = remaining[0] if remaining else None

        if instance is None:
            print("Uso: irace-runner.py --args-file <arquivo.args> [--seed N] <instancia>",
                  file=sys.stderr)
            return 1

        print(f"[benchmark] args-file={args_file} seed={seed_override} instance={instance}",
              file=sys.stderr)

        try:
            instance, seed, hyperparams = _parse_args_file(args_file, instance)
        except Exception as exc:
            print(f"ERRO: leitura do args-file falhou - {exc}", file=sys.stderr)
            return 1

        if seed_override is not None:
            seed = seed_override

        print(f"[benchmark] seed={seed} params={hyperparams}", file=sys.stderr)

        try:
            solver, inst, best_sol, best_ms = _run_solver(
                instance, seed, hyperparams, max_time=MAX_TIME_BENCHMARK
            )
        except Exception as exc:
            print(f"ERRO: solver falhou - {exc}", file=sys.stderr)
            return 1

        try:
            out_path = _save_log(solver, inst, best_sol, best_ms, instance)
            print(f"[benchmark] resultado salvo em: {out_path}", file=sys.stderr)
        except Exception as exc:
            print(f"AVISO: nao foi possivel salvar log - {exc}", file=sys.stderr)

        print(f"{float(best_ms):.6f}")
        return 0

    config_id = args[0] if args else "?"

    try:
        instance, seed, hyperparams = _parse_irace_argv(args)
    except Exception as exc:
        print(f"ERRO [{config_id}]: parse falhou - {exc}", file=sys.stderr)
        return 1

    try:
        _solver, _inst, _sol, best_ms = _run_solver(
            instance, seed, hyperparams, max_time=MAX_TIME_TUNING
        )
    except Exception as exc:
        print(f"ERRO [{config_id}]: solver falhou - {exc}", file=sys.stderr)
        return 1

    print(f"{float(best_ms):.6f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())