# GRASP-PT/AC for RCPMS (Opus 4.6)

## Problem

RCPMS: identical parallel machines, one copy of each mould (tool) shared by all machines, setup Δ when a machine changes mould; minimise the makespan. Benchmark: the 180 RCPMS-II instances of the PT study (`../calmels_pt_brkga_git/PT-FMS/RCPMS/instance/RCPMSII`). This solver was written by the LLM named in the title from the same prompt given to the other panel entries (`../prompts/`); it is one of the three comparison solvers of the RCPMS panel, calibrated with irace and run under the PT wall-clock budgets.

## Algorithm

GRASP-PT/AC is a parallel tempering with moves coupled to the block structure of the problem. A tool-oriented constructor (`build_tool_oriented_solution`: LPT inside each tool block, natural cut search) seeds `n_replicas` replicas at temperatures between `temp_init` and `temp_fim`; each replica runs Markov chains of length `mcl` with three block moves chosen adaptively by temperature (block transposition, task exchange between blocks, block regrouping), replicas exchange states every `ptl` steps, temperatures are adjusted dynamically, and every `vnd_delta` accepted improvements a VND over job insertion and exhaustive block regrouping intensifies the incumbent. The evaluator is an exact replica of `RCPMS.cpp::evaluate`.

## Files

| file | role |
|---|---|
| `code/grasp_pt_rcpms.py` | the solver: `load_instance`, `evaluate`, `build_tool_oriented_solution`, `move_block_transposition`, `move_task_between_blocks`, `move_block_regrouping`, `select_move`, `vnd_job_insertion`, `vnd_block_grouping`, `vnd_block`, `_run_chain`, `_swap_replicas`, `_adjust_temperatures`, `parallel_tempering`, `write_solution` (validator format), CLI `main` |
| `code/irace-runner.py` | irace target runner (imports the solver by file path, runs one seed, prints the makespan; also writes a solution file in the validator format) |
| `code/panel_adapter.py` | adapter used by `rcpms_panel/panel_campaign.py` |
| `irace/`, `irace-output/`, `scripts_irace/` | as in the other competitor projects (`target-runner.bat` on Windows and `target-runner.sh` on Linux call `code/irace-runner.py` directly; there is no `.ps1` target runner here) |

## Parameters

| parameter | range given to irace | default | calibrated |
|---|---|---|---|
| `n_replicas` | 8–24 | 20 | 24 |
| `mcl` | 200–800 | 500 | 661 |
| `ptl` | 200–600 | 400 | 399 |
| `temp_init` | 0.001–0.25 | 0.1 | 0.0414 |
| `temp_fim` | 0.30–1.5 | 0.5 | 0.82 |
| `vnd_delta` | 5–30 | 10 | 21 |

Calibrated by irace on the 18-instance calibration sample (400 evaluations of 300 s, seed 20260803); the campaign always receives `--params-file irace-output/irace-best-configuration.args`.

## How to run

```bash
pip install numpy      # Python >= 3.10; the solver itself is pure Python
cd opus4_6_rcpms
# one instance, standalone (seconds)
python code/grasp_pt_rcpms.py <instance file> --max_time 10 --seed 1 --n_replicas 24 --mcl 661 --ptl 399 --temp_init 0.0414 --temp_fim 0.82 --vnd_delta 21 --output out.txt
```

## Calibration with irace

The scenario (`irace/scenario.txt`) is identical in the three competitor projects: training set = the 18 pre-registered calibration instances (`../calibration_instances/rcpms/ours`, listed in `irace/instances-train.txt`), `maxExperiments = 400`, `firstTest = 5`, `parallel = 8`, `seed = 20260803`, each evaluation capped at `IRACE_RCPMS_TIME_LIMIT` seconds (300 in the reported calibration) with `IRACE_RCPMS_WORKERS = 1`. `irace/parameters.txt` declares the parameter space; `scripts_irace/run-irace.R` rewrites every scenario path as absolute against the project root, checks that all training instances exist, recovers from a previous `irace-output/*.Rdata` unless `IRACE_RCPMS_RECOVER=0`, runs irace and writes `irace-output/irace-best-configurations.csv` and `irace-output/irace-best-configuration.args` (the command-line form consumed by the campaign driver). `irace-output/irace.Rdata` is the complete state of the calibration that produced the reported configuration.

`IRACE_RCPMS_OUT_DIR` (default `irace-output`) redirects the log file and the two output files, so a rehearsal never overwrites the reported calibration. **Do not run a smoke without it: irace would overwrite `irace-output/irace.Rdata` and `irace-best-configuration.args`, which the campaign consumes.**

```bash
Rscript scripts_irace/install-irace.R                      # once: install the irace package
# smoke: 3-second evaluations, fresh start, all outputs under results/smoke/irace_<project>; run from the project root.
# irace refuses maxExperiments < 180: with the shipped scenario (400 evaluations, parallel = 8) the smoke takes a few
# minutes on 8 cores; with maxExperiments = 180 and parallel = 2 (edit irace/scenario.txt temporarily) about 6 min.
IRACE_RCPMS_OUT_DIR=../results/smoke/irace_opus4_6 IRACE_RCPMS_TIME_LIMIT=3 IRACE_RCPMS_RECOVER=0 Rscript scripts_irace/run-irace.R
# Windows: powershell -ExecutionPolicy Bypass -File scripts_irace\run-irace.ps1  (300 s per evaluation by default; set the same variables first)
```

The target runner on Windows is `scripts_irace/target-runner.bat`, which calls `code/irace-runner.py` with the irace arguments (`<config_id> <instance_id> <seed> <instance> [params...]`); the runner reads `IRACE_RCPMS_TIME_LIMIT`, runs one seed and prints the makespan. On Linux/macOS set `targetRunner = "scripts_irace/target-runner.sh"` in `irace/scenario.txt` (an equivalent 3-line wrapper, executable); the shipped scenario keeps the Windows default. `PYTHON_EXE` selects the interpreter (default `python` on Windows, `python3` in the `.sh`).

## Campaign

The 180-instance campaign is driven from `../rcpms_panel/panel_campaign.py`, which runs `code/panel_adapter.py` in a subprocess per (instance, run), re-decodes every schedule with the reference-equivalent evaluator, and writes one JSON per run:

```bash
cd ../rcpms_panel
python panel_campaign.py --method grasppt --select smoke --runs 1 --workers 2 --budget-scale 0.3 --dry-run   # plan only (seconds)
python panel_campaign.py --method grasppt --select smoke --runs 1 --workers 2 --budget-scale 0.3             # smoke with the solver: 21 instances x 0.3 budget, ~12 min -> results/smoke/panel_grasppt_smoke_scaled
python panel_campaign.py --method grasppt --workers 16 --params-file ../opus4_6_rcpms/irace-output/irace-best-configuration.args   # -> results/rcpms/opus4_6/grasppt
```

Results of the reported campaign: `results/rcpms/opus4_6/grasppt` (1800 run JSONs + `protocol.json`; every JSON repeats `params_file`). Each run JSON stores `permutation`, `cut_start`, `cut_end`, `makespan` (re-decoded by `opus5x_fable5x/rcpms/rcpms_core.evaluate`), the budget and the wall time. `irace-output/irace.Rdata` records the absolute paths of the machine where the calibration ran (`C:\Users\...`); they are a historical record and are not read by any script.

## Validating a schedule

Write `permutation`, `cut_start`, `cut_end` of a run JSON as three space-separated lines and run `harness2` (our wrapper around the authors' `RCPMS::evaluate`, built inside `validator_PT` with `g++ -O2 -o harness2 harness2.cpp example/RCPMS.cpp example/IPMTC.cpp example/SSP.cpp`): `validator_PT/harness2 rcpms <instance> <solution>` prints `EVAL <makespan>`, which must equal the JSON's `makespan`. See `validator_PT/README.md` for a one-line Python conversion.
