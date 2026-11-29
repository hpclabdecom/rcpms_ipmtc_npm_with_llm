# CE-BCF for RCPMS (GPT-5.5)

## Problem

RCPMS: identical parallel machines, one copy of each mould (tool) shared by all machines, setup Δ when a machine changes mould; minimise the makespan. Benchmark: the 180 RCPMS-II instances of the PT study (`../calmels_pt_brkga_git/PT-FMS/RCPMS/instance/RCPMSII`). This solver was written by the LLM named in the title from the same prompt given to the other panel entries (`../prompts/`); it is one of the three comparison solvers of the RCPMS panel, calibrated with irace and run under the PT wall-clock budgets.

## Algorithm

CE-BCF (cross-entropy with critical tool blocks) represents a schedule as a *block plan*: for each mould (tool) the jobs are split into a small number of blocks, each block is assigned to a machine, and the blocks of a machine are ordered by a resource-timing rule; the plan is decoded to a schedule and evaluated by a Python mirror of the authors' `RCPMS::evaluate`. A cross-entropy model (`CEModel`) holds probabilities for the number of splits per tool, the machine of each block and tool co-location; each generation samples `population` plans, improves each by a deterministic local search over critical-block moves (relocation, exchange, fusion, split), keeps the `elite_frac` best and updates the model with learning rate `smoothing` and probability floor `min_prob`. Structural diagnostics of the instance (setup/processing ratio, tools per machine, load concentration) initialise the model.

## Files

| file | role |
|---|---|
| `code/rcpms_ce_bcf.py` | the solver: `read_instance`, `structural_diagnostics`, `initialize_model`, `sample_block_plan`, `greedy_block_plan`, `target_balanced_block_plan`, `canonicalize_plan`, `order_blocks_by_resource_timing`, `plan_to_schedule`, `evaluate_schedule` (mirror of the C++ evaluator), `local_improvement` (`_relocation_moves`, `_exchange_moves`, `_fusion_moves`, `_split_moves`), `update_model`, `run_ce_bcf` (main loop, process pool with thread fallback), `write_validator_output`, CLI `main` |
| `code/rcpms_irace_runner.py` | irace target runner: runs `run_ce_bcf` on one instance with one seed and prints the makespan |
| `code/panel_adapter.py` | adapter used by `rcpms_panel/panel_campaign.py`: applies an `.args` file over the defaults and prints the schedule as JSON |
| `irace/` | `scenario.txt`, `parameters.txt`, `instances-train.txt`, `instances-all.txt` |
| `irace-output/` | `irace.Rdata`, `irace-best-configurations.csv`, `irace-best-configuration.args` of the reported calibration |
| `scripts_irace/` | `install-irace.R`, `run-irace.R`, `run-irace.ps1`, `target-runner.bat`, `target-runner.ps1` (Windows), `target-runner.sh` (Linux/macOS) |

## Parameters

| parameter | range given to irace | default | calibrated (`irace-output/irace-best-configuration.args`) |
|---|---|---|---|
| `population` | 8–64 | 24 | 32 |
| `elite_frac` | 0.10–0.45 | 0.25 | 0.1061 |
| `local_passes` | 0–3 | 2 | 2 |
| `smoothing` | 0.10–0.55 | 0.25 | 0.3257 |
| `min_prob` | 0.005–0.080 | 0.03 | 0.0446 |

`time-limit`, `workers` and `seed` are not calibrated.

Calibrated by irace on the 18-instance calibration sample (400 evaluations of 300 s, seed 20260803); the campaign always receives `--params-file irace-output/irace-best-configuration.args`.

## How to run

```bash
pip install numpy      # Python >= 3.10; the solver itself is pure Python
cd gpt5_5_rcpms
# one instance, standalone (seconds)
python code/rcpms_ce_bcf.py <instance file> --time-limit 10 --seed 1 --population 32 --elite-frac 0.1061 --local-passes 2 --smoothing 0.3257 --min-prob 0.0446 --output out.txt
```

## Calibration with irace

The scenario (`irace/scenario.txt`) is identical in the three competitor projects: training set = the 18 pre-registered calibration instances (`../calibration_instances/rcpms/ours`, listed in `irace/instances-train.txt`), `maxExperiments = 400`, `firstTest = 5`, `parallel = 8`, `seed = 20260803`, each evaluation capped at `IRACE_RCPMS_TIME_LIMIT` seconds (300 in the reported calibration) with `IRACE_RCPMS_WORKERS = 1`. `irace/parameters.txt` declares the parameter space; `scripts_irace/run-irace.R` rewrites every scenario path as absolute against the project root, checks that all training instances exist, recovers from a previous `irace-output/*.Rdata` unless `IRACE_RCPMS_RECOVER=0`, runs irace and writes `irace-output/irace-best-configurations.csv` and `irace-output/irace-best-configuration.args` (the command-line form consumed by the campaign driver). `irace-output/irace.Rdata` is the complete state of the calibration that produced the reported configuration.

`IRACE_RCPMS_OUT_DIR` (default `irace-output`) redirects the log file and the two output files, so a rehearsal never overwrites the reported calibration. **Do not run a smoke without it: irace would overwrite `irace-output/irace.Rdata` and `irace-best-configuration.args`, which the campaign consumes.**

```bash
Rscript scripts_irace/install-irace.R                      # once: install the irace package
# smoke: 3-second evaluations, fresh start, all outputs under results/smoke/irace_<project>; run from the project root.
# irace refuses maxExperiments < 180: with the shipped scenario (400 evaluations, parallel = 8) the smoke takes a few
# minutes on 8 cores; with maxExperiments = 180 and parallel = 2 (edit irace/scenario.txt temporarily) about 6 min.
IRACE_RCPMS_OUT_DIR=../results/smoke/irace_gpt5_5 IRACE_RCPMS_TIME_LIMIT=3 IRACE_RCPMS_RECOVER=0 Rscript scripts_irace/run-irace.R
# Windows: powershell -ExecutionPolicy Bypass -File scripts_irace\run-irace.ps1  (300 s per evaluation by default; set the same variables first)
```

The target runner on Windows is `scripts_irace/target-runner.bat` → `target-runner.ps1`, which calls `code/rcpms_irace_runner.py` with `--instance --seed --time-limit --workers` plus the candidate parameters and prints the makespan. On Linux/macOS set `targetRunner = "scripts_irace/target-runner.sh"` in `irace/scenario.txt` (an equivalent 5-line wrapper, executable, same arguments and environment variables); the shipped scenario keeps the Windows default. `PYTHON_EXE` selects the interpreter (default `python` on Windows, `python3` in the `.sh`).

## Campaign

The 180-instance campaign is driven from `../rcpms_panel/panel_campaign.py`, which runs `code/panel_adapter.py` in a subprocess per (instance, run), re-decodes every schedule with the reference-equivalent evaluator, and writes one JSON per run:

```bash
cd ../rcpms_panel
python panel_campaign.py --method cebcf --select smoke --runs 1 --workers 2 --budget-scale 0.3 --dry-run   # plan only (seconds)
python panel_campaign.py --method cebcf --select smoke --runs 1 --workers 2 --budget-scale 0.3             # smoke with the solver: 21 instances x 0.3 budget, ~12 min -> results/smoke/panel_cebcf_smoke_scaled
python panel_campaign.py --method cebcf --workers 16 --params-file ../gpt5_5_rcpms/irace-output/irace-best-configuration.args   # -> results/rcpms/gpt5_5/cebcf
```

Results of the reported campaign: `results/rcpms/gpt5_5/cebcf` (1800 run JSONs + `protocol.json`; every JSON repeats `params_file`). Each run JSON stores `permutation`, `cut_start`, `cut_end`, `makespan` (re-decoded by `opus5x_fable5x/rcpms/rcpms_core.evaluate`), the budget and the wall time. `irace-output/irace.Rdata` records the absolute paths of the machine where the calibration ran (`C:\Users\...`); they are a historical record and are not read by any script.

## Validating a schedule

Write `permutation`, `cut_start`, `cut_end` of a run JSON as three space-separated lines and run `harness2` (our wrapper around the authors' `RCPMS::evaluate`, built inside `validator_PT` with `g++ -O2 -o harness2 harness2.cpp example/RCPMS.cpp example/IPMTC.cpp example/SSP.cpp`): `validator_PT/harness2 rcpms <instance> <solution>` prints `EVAL <makespan>`, which must equal the JSON's `makespan`. See `validator_PT/README.md` for a one-line Python conversion.
