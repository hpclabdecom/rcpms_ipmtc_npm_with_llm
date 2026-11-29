# PA+VND for RCPMS (Gemini 3.1)

## Problem

RCPMS: identical parallel machines, one copy of each mould (tool) shared by all machines, setup Δ when a machine changes mould; minimise the makespan. Benchmark: the 180 RCPMS-II instances of the PT study (`../calmels_pt_brkga_git/PT-FMS/RCPMS/instance/RCPMSII`). This solver was written by the LLM named in the title from the same prompt given to the other panel entries (`../prompts/`); it is one of the three comparison solvers of the RCPMS panel, calibrated with irace and run under the PT wall-clock budgets.

## Algorithm

PA+VND is a population annealing: a population of `population_size` schedules is cooled from `t_initial` to `t_final` by factor `cooling_rate`; at each temperature every schedule performs `mcmc_steps` Metropolis moves (job relocation and swap between machines, insertion keeping jobs of the same tool adjacent), the population is resampled by Boltzmann weights, and a share `vnd_share` of the budget is spent on a variable neighbourhood descent (VND) of the best schedules. The initial solution groups jobs by tool and splits the groups over machines; empty machines are repaired because the reference evaluator rejects them. The makespan is a literal translation of `RCPMS::evaluate` (checked against the authors' harness on 27 published PT schedules).

## Files

| file | role |
|---|---|
| `code/rcpms_pa_vnd.py` | the solver: `RCPMSInstance` (reads the `n m t` header), `evaluate_makespan` (reference-equivalent), `construct_initial_solution`, `repair_empty_machines`, `mcmc_step`, `vnd_intensification`, `population_annealing_rcpms`, `format_pt_solution` (3-line validator format), `resolve_validator` / `validate_solution` (runs `validator_PT/harness2`) |
| `code/gemini_irace_runner.py` | irace target runner (one instance, one seed, prints the makespan) |
| `code/panel_adapter.py` | adapter used by `rcpms_panel/panel_campaign.py` |
| `irace/`, `irace-output/`, `scripts_irace/` | as in the other competitor projects (`target-runner.bat`/`.ps1` on Windows, `target-runner.sh` on Linux) |

## Parameters

| parameter | range given to irace | default | calibrated |
|---|---|---|---|
| `population_size` | 8–48 | 20 | 39 |
| `t_initial` | 10–300 | 100 | 81.1304 |
| `t_final` | 0.01–2.0 | 0.1 | 0.3217 |
| `cooling_rate` | 0.80–0.99 | 0.90 | 0.9048 |
| `mcmc_steps` | 100–1500 | 500 | 271 |
| `vnd_share` | 0.05–0.40 | 0.20 | 0.1691 |

Calibrated by irace on the 18-instance calibration sample (400 evaluations of 300 s, seed 20260803); the campaign always receives `--params-file irace-output/irace-best-configuration.args`.

## How to run

```bash
pip install numpy      # Python >= 3.10; the solver itself is pure Python
cd gemini3_1_rcpms
# one instance, standalone (seconds)
python code/rcpms_pa_vnd.py --instance <instance file> --max-time 10 --threads 2   # standalone CLI (fixed defaults); the calibrated parameters are passed through code/panel_adapter.py or code/gemini_irace_runner.py
```

## Calibration with irace

The scenario (`irace/scenario.txt`) is identical in the three competitor projects: training set = the 18 pre-registered calibration instances (`../calibration_instances/rcpms/ours`, listed in `irace/instances-train.txt`), `maxExperiments = 400`, `firstTest = 5`, `parallel = 8`, `seed = 20260803`, each evaluation capped at `IRACE_RCPMS_TIME_LIMIT` seconds (300 in the reported calibration) with `IRACE_RCPMS_WORKERS = 1`. `irace/parameters.txt` declares the parameter space; `scripts_irace/run-irace.R` rewrites every scenario path as absolute against the project root, checks that all training instances exist, recovers from a previous `irace-output/*.Rdata` unless `IRACE_RCPMS_RECOVER=0`, runs irace and writes `irace-output/irace-best-configurations.csv` and `irace-output/irace-best-configuration.args` (the command-line form consumed by the campaign driver). `irace-output/irace.Rdata` is the complete state of the calibration that produced the reported configuration.

`IRACE_RCPMS_OUT_DIR` (default `irace-output`) redirects the log file and the two output files, so a rehearsal never overwrites the reported calibration. **Do not run a smoke without it: irace would overwrite `irace-output/irace.Rdata` and `irace-best-configuration.args`, which the campaign consumes.**

```bash
Rscript scripts_irace/install-irace.R                      # once: install the irace package
# smoke: 3-second evaluations, fresh start, all outputs under results/smoke/irace_<project>; run from the project root.
# irace refuses maxExperiments < 180: with the shipped scenario (400 evaluations, parallel = 8) the smoke takes a few
# minutes on 8 cores; with maxExperiments = 180 and parallel = 2 (edit irace/scenario.txt temporarily) about 6 min.
IRACE_RCPMS_OUT_DIR=../results/smoke/irace_gemini3_1 IRACE_RCPMS_TIME_LIMIT=3 IRACE_RCPMS_RECOVER=0 Rscript scripts_irace/run-irace.R
# Windows: powershell -ExecutionPolicy Bypass -File scripts_irace\run-irace.ps1  (300 s per evaluation by default; set the same variables first)
```

The target runner on Windows is `scripts_irace/target-runner.bat` → `target-runner.ps1`, which calls `code/gemini_irace_runner.py` with `--instance --seed --time-limit --workers` plus the candidate parameters and prints the makespan. On Linux/macOS set `targetRunner = "scripts_irace/target-runner.sh"` in `irace/scenario.txt` (an equivalent 5-line wrapper, executable, same arguments and environment variables); the shipped scenario keeps the Windows default. `PYTHON_EXE` selects the interpreter (default `python` on Windows, `python3` in the `.sh`).

## Campaign

The 180-instance campaign is driven from `../rcpms_panel/panel_campaign.py`, which runs `code/panel_adapter.py` in a subprocess per (instance, run), re-decodes every schedule with the reference-equivalent evaluator, and writes one JSON per run:

```bash
cd ../rcpms_panel
python panel_campaign.py --method pavnd --select smoke --runs 1 --workers 2 --budget-scale 0.3 --dry-run   # plan only (seconds)
python panel_campaign.py --method pavnd --select smoke --runs 1 --workers 2 --budget-scale 0.3             # smoke with the solver: 21 instances x 0.3 budget, ~12 min -> results/smoke/panel_pavnd_smoke_scaled
python panel_campaign.py --method pavnd --workers 16 --params-file ../gemini3_1_rcpms/irace-output/irace-best-configuration.args   # -> results/rcpms/gemini3_1/pavnd
```

Results of the reported campaign: `results/rcpms/gemini3_1/pavnd` (1800 run JSONs + `protocol.json`; every JSON repeats `params_file`). Each run JSON stores `permutation`, `cut_start`, `cut_end`, `makespan` (re-decoded by `opus5x_fable5x/rcpms/rcpms_core.evaluate`), the budget and the wall time. `irace-output/irace.Rdata` records the absolute paths of the machine where the calibration ran (`C:\Users\...`); they are a historical record and are not read by any script.

## Validating a schedule

Write `permutation`, `cut_start`, `cut_end` of a run JSON as three space-separated lines and run `harness2` (our wrapper around the authors' `RCPMS::evaluate`, built inside `validator_PT` with `g++ -O2 -o harness2 harness2.cpp example/RCPMS.cpp example/IPMTC.cpp example/SSP.cpp`): `validator_PT/harness2 rcpms <instance> <solution>` prints `EVAL <makespan>`, which must equal the JSON's `makespan`. See `validator_PT/README.md` for a one-line Python conversion.
