# RCPMS — BS-EO and BS-EO+CEM (Fable 5)

## Problem

Identical parallel machines process jobs that each need one mould (tool); there is a single copy of each mould, so while one machine uses a mould no other machine can, and a machine that changes mould pays a setup Δ. Objective: minimise the makespan. Benchmark: the 180 RCPMS-II instances of the PT study (`calmels_pt_git/PT-FMS/RCPMS/instance/RCPMSII`, 45 with 50 jobs, 60 with 100, 75 with 200, 36 `(n, m, l)` strata of five instances).

## Algorithm

Permuting the jobs inside a *mould block* (a maximal run of jobs with the same mould on one machine) leaves the makespan unchanged as long as no other machine claims that mould in the same interval. The search therefore moves whole blocks, not jobs: a solution is a partition of the mould workload into blocks and an assignment of blocks to machines. BS-EO (block-structured extremal optimisation) starts from a randomised LPT packing of the moulds, repeatedly kicks the worst-ranked block with an EO rank-power rule (`tau`) and applies a fixed set of block moves — (A) move block, (B) swap blocks, (C) split/merge, (D) relocate a fragment, (E) exchange fragments, (F) exact two-machine repacking — followed by a last-mile fine slicing of the critical block. The same structure gives two bounds: `C0`, the exact optimum when no mould is fragmented (exact mould-level packing), and `L1`, a lower bound valid for every fragmented schedule; a schedule attaining `min(C0, L1)` is certified globally optimal (`rcpms_aggregate.structural_values`). BS-EO+CEM adds structural signatures of the elite schedules and a cross-entropy model that biases restarts (`bseo_cem.py`). One run is an asynchronous pool of cooperating walkers that share an incumbent and an elite pool (`bseo_par.py`); a run occupies the whole machine.

## Files

| file | role |
|---|---|
| `rcpms_core.py` | `load_instance` (PT text format), `evaluate` / `evaluate_detail` (exact replica of the authors' C++ evaluator `RCPMS::evaluate`), `flatten` (machine lists → permutation + cut vectors), `write_result` |
| `solver_v2.py` | state class `S` (blocks per machine, mould ownership), `jobs_by_tool`, `tool_weights`, `randomized_packing` (noisy LPT), `exact_packing` (branch-and-bound over mould assignments, 1.5 s cap), `build` (state from an assignment), `best_subset`; also the first EO loop (`eo`, `solve`) that the later files reuse |
| `solver_v3.py` | `candidates` (moves A–E), `descend` (first-improvement over the candidate list), `eo_kick` (EO rank-power kick), `solve` |
| `solver_v4.py` | `repack_two` (move F: exact repacking of a machine pair) installed into `solver_v3.candidates` on import |
| `bseo.py` | **BS-EO**: final candidate set (moves A–F plus fine slicing), installed into `solver_v3` on import; `solve` in `solver_v3` runs it |
| `bseo_cem.py` | **BS-EO+CEM**: `signature`, `extract_stats`, `Model` (cross-entropy model over block structure; `ELITE_CAP`, `RHO`, `ALPHA`, `BETA`), `sample_structure`, `solve` |
| `bseo_par.py` | `solve_parallel(inst_path, budget, run_seed, workers, method, config)`: cooperating walker pool (`walker`, `_walker_body`), shared incumbent and elite pool, restart policy; `DEFAULTS` is the published configuration |
| `rcpms_pt_reference_ii.py` | reads the ten published PT runs (`calmels_pt_git/PT-FMS/RCPMS/result/exec_*`) and writes `reference/pt_reference_rcpms_ii.csv` (PT best/mean per instance) and `reference/pt_budgets_rcpms_ii.csv` (mean PT wall clock per stratum = our budget) |
| `rcpms_final_campaign.py` | campaign driver: instance inventory, smoke selection, PT-matched budgets, run-major ordering, resumption, protocol manifest, per-run re-evaluation, `aggregate` (`<method>_instance_summary.csv`, `<method>_group_summary.csv`) |
| `rcpms_aggregate.py` | `structural_values` (`C0`, `L1`, `L_struct`), `exact_unfragmented_optimum`, `fragmented_floor`, `_partition_feasible` (imported by the campaign driver and the test); its `audit()` CLI reads the `.res` files of an earlier campaign format and is not applicable to the JSONs in `results/` |
| `panel_adapter.py` | uniform command-line entry point used by `rcpms_panel/panel_campaign.py` (`--instance --seed --time-limit --workers --method`) |
| `test_rcpms_partition.py` | property test of the exact partition feasibility used by the bounds |
| `reference/` | the two PT reference CSVs above (regenerable, see below) |

Import chain: `bseo.py` → `solver_v3.py` → `solver_v2.py` → `rcpms_core.py`; `solver_v4.py` is imported by `bseo.py`. `solver_v2`–`v4` are part of the solver, not development history.

## Parameters (`bseo_par.DEFAULTS`, fixed a priori, no automatic configuration)

| parameter | value | role |
|---|---|---|
| `tau` | 1.15 | EO rank exponent |
| `stall` | 18 | kicks without gain before a restart |
| `lpt_noise` | 0.25 | noise of the randomised LPT restart |
| `restart_incumbent`, `restart_pool` | 0.20, 0.30 | restart from incumbent / from the shared pool |
| `pool_cap` | 24 | shared elite pool size |
| `beta`, `elite_cap`, `rho`, `model_update_every` | 0.70, 60, 0.01, 25 | CEM only |

A one-factor sweep on the 18-instance calibration sample (`calibration_instances/rcpms/ours`, seed 20260805) adopted none of the 12 alternative levels of each method (record: `results/rcpms/fable5/full_16w_minipc/constant_selection`; script: `hardware_experiments/calibration_sensitivity/select_constants.py`); the values above are the ones used in every reported run. `--params-file` accepts an `.args` file to override them (never used for the reported campaigns).

## How to run

```bash
pip install numpy            # the only dependency; Python >= 3.10
cd opus5x_fable5x/rcpms
python rcpms_pt_reference_ii.py                 # once: rebuild reference/*.csv from the PT logs (~40 s)
python test_rcpms_partition.py                  # property test, < 1 s

# smoke (seconds): 1 run, 2 walkers, half budget, output outside the campaign tree
python rcpms_final_campaign.py --select smoke --runs 1 --workers 2 --scale 0.5 --limit 1 --sizes 50 --out ../../results/smoke/rcpms_smoke
python rcpms_final_campaign.py --method cem --select smoke --runs 1 --workers 2 --scale 0.5 --limit 1 --sizes 50 --out ../../results/smoke/rcpms_smoke

# full campaign (mini-PC, 16 walkers, ~85 h per method)
python rcpms_final_campaign.py --workers 16                                                   # BS-EO  -> results/rcpms/fable5/full_16w_minipc/rcpms_10runs
python rcpms_final_campaign.py --method cem --workers 16 --out ../../results/rcpms/fable5/full_16w_minipc/rcpms_10runs_cem   # BS-EO+CEM
python rcpms_final_campaign.py --report [--method cem --out ...]                              # rebuild the summary CSVs
```

Protocol: 180 instances × 10 runs, one run at a time with 16 walkers, wall-clock budget per run = mean elapsed time of the ten published PT runs of the same stratum, seed of run `r` = `20260801 % 100000 + r`. Output: one JSON per (method, instance, run) named `<method>_<instance>_r<run>.json` plus `protocol_<method>.json`; re-running the same command resumes (damaged files are recomputed). The driver refuses `--select smoke` or `--scale != 1` into the default campaign directory. `--dry-run` prints the plan without freezing a protocol.

`--select evaluation` restricts a run to the 18 instances of `evaluation_instances/rcpms/manifest_rcpms.csv` and `--select calibration` to those of `calibration_instances/rcpms/manifest_rcpms.csv` (selection only, see `CODE_PROVENANCE.md`). The hardware experiment (`hardware_experiments/README.md`) re-runs only the PT of the authors on the mini-PC over the evaluation sample; the BS-EO values it is compared with are those of the campaign.

## Validating a schedule

Each result JSON stores `permutation`, `cut_start`, `cut_end` (the authors' encoding). Write the three lists as three lines and run `harness2`, our wrapper around the authors' `RCPMS::evaluate` (the authors' own `mainRCPMS.cpp` reads their log format, not this file):

```bash
cd validator_PT && g++ -O2 -o harness2 harness2.cpp example/RCPMS.cpp example/IPMTC.cpp example/SSP.cpp && cd ..
python3 -c "import json,sys; j=json.load(open(sys.argv[1])); open(sys.argv[2],'w').write('\n'.join(' '.join(map(str,j[k])) for k in ('permutation','cut_start','cut_end'))+'\n')" results/rcpms/fable5/full_16w_minipc/rcpms_10runs/bseo_RCPMS_Instance_100_m=6_n=200_t=11_r1.json sol.txt
validator_PT/harness2 rcpms calmels_pt_git/PT-FMS/RCPMS/instance/RCPMSII/RCPMS_Instance_100_m=6_n=200_t=11 sol.txt      # EVAL 1117 = "makespan" of the JSON
```

`rcpms_aggregate.py` does **not** read these JSONs: its `audit()` CLI was written for the `.res` files of an earlier campaign format and fails with `no .res files` on `results/`; it is kept for `structural_values` / `exact_unfragmented_optimum` / `_partition_feasible`, which the campaign driver and the test import.
