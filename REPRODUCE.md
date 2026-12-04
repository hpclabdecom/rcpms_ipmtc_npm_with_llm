# From the paper to the repository

Commands run from the repository root unless a folder is given. Tables and figures are rebuilt from the stored records in seconds or minutes; repeating a campaign takes the hours given in the README of its solver folder.

## Results and where they come from

| paper | records | command |
|---|---|---|
| RCPMS-II comparison with PT (group values, tests) | `results/rcpms/fable5/full_16w_minipc/rcpms_10runs{,_cem}`, `results/rcpms/{gpt5_5,gemini3_1,opus4_6}` | `python hardware_experiments/group_tests.py` -> `results/published_groups/group_tests.md` |
| RCPMS-II certificates (74 of 180) and the baseline bound | `results/rcpms/fable5/full_16w_minipc/structural_certificates_180.csv` | `cd opus5x_fable5x/rcpms && python structural_certificates.py` |
| RCPMS panel of five solvers | `results/rcpms/instance_panel.csv`, `group_panel.csv` | `cd rcpms_panel && python panel_campaign.py --report` |
| BS-EO+CEM against BS-EO, instance-level tests | `results/significance/ours/` | `python hardware_experiments/significance_tests.py` |
| IPMTC-II comparison with PT and BRKGA (group table and tests) | `results/ipmtc/opus5/full_44w_xeon/` | `cd opus5x_fable5x/ipmtc && python ipmtc_table.py`; `python hardware_experiments/group_tests.py` |
| IPMTC ablation of the periodic repartitioning, prefix reuse | `results/ipmtc/opus5/ablation_44w_xeon/` | `cd opus5x_fable5x/ipmtc && python ablation_preo.py --report && python prefix_reuse_benchmark.py` |
| SSP-NPM-I proofs (160, 144, 160) and tables | `results/npm/ssp-npm-set-i/full_16w_minipc/w16_3600/` | `cd "opus5x_fable5x/npm/exact solver" && python gera_tabela_setI.py --tag final --json` |
| SSP-NPM-I initial upper bounds | `results/npm/ssp-npm-set-i/heuristic_16w_minipc/` | `cd "opus5x_fable5x/npm/exact solver" && python gera_ub_setI.py --obj fmax` (and `--obj tft`) |
| SSP-NPM-I with the BRKGA+VND times | `results/npm/ssp-npm-set-i/brkga_time_16w_minipc/` | `cd "opus5x_fable5x/npm/heuristic solver" && python campanha_brkga_minipc.py --report` |
| Calmels (2022a), 140 instances (137 proved) | `results/npm/calmels2022a/full_16w_minipc/w16_3600/` | `cd "opus5x_fable5x/npm/exact solver" && python campanha_exata_calmels2022a.py --report` |
| Ablation of the exact search | `results/npm/ssp-npm-set-i/ablation_exact/` | `cd "opus5x_fable5x/npm/exact solver" && python ablation_exact.py --report` (summary of the stored runs; see "Ablation of the exact search" below) |
| SSP-NPM-II comparison with BRKGA+VND (group values, tests) | `results/npm/ssp-npm-set-ii/full_16w_minipc/` | `python hardware_experiments/group_tests.py`; `cd "opus5x_fable5x/npm/heuristic solver" && python gera_tabela_setII.py --obj fmax --json` |
| Equality with the union bound in the best schedules | the Set-I and Set-II records | `cd "opus5x_fable5x/npm/exact solver" && python mede_invariancia.py --fonte exato` (`--fonte setII` for SSP-NPM-II) |
| Ablation of the PX-EO procedure selection | `results/npm/ssp-npm-set-ii/ablation_modes/` | `cd "opus5x_fable5x/npm/heuristic solver" && python ablation_modes.py --relatorio --obj both --runs 3` |
| Out-of-sample test of the TFT size threshold of PX-EO | `results/npm/ssp-npm-set-ii/ablation_size_guard/` | `cd "opus5x_fable5x/npm/heuristic solver" && python ablation_size_guard.py --report` |
| Hardware control (PT and BRKGA+VND on our machines), with the runs per side of each row | `results/{rcpms,ipmtc}/pt/`, `results/npm/brkga/`, `results/pt_runs.csv` | `python hardware_experiments/hardware_control.py` |
| Variation across runs, ours and archived references | `results/archived_by_instance/run_variation.csv` | `python hardware_experiments/archived_by_instance.py --check` |
| Configuration on the PT authors' calibration subsets | `results/*/.../constant_selection_pt`, `results/npm/ssp-npm-set-ii/sensitivity/` | `python hardware_experiments/calibration_sensitivity/select_constants.py --report`; `cd "opus5x_fable5x/npm/heuristic solver treinoPT" && python treinoPT_calibra.py --compara` |
| Comparison with the archived reference runs by instance, inside and outside development; RCPMS-II certificates with the archived PT schedules (54 and 70 of 180) | `results/archived_by_instance/` | `python hardware_experiments/archived_by_instance.py --check` |
| Re-evaluation of the 1,798 archived PT schedules of RCPMS-II | `results/archived_by_instance/rcpms_pt_schedules.csv` | `python hardware_experiments/archived_pt_schedules.py --check` |
| Denominators of the PX-EO selection ratios (640 makespan, 240 TFT) | `results/npm/detector_denominators.csv` | `cd "opus5x_fable5x/npm/heuristic solver" && python detector_denominators.py --check` (about ten minutes) |
| Development, calibration and evaluation subsets | `calibration_instances/`, `evaluation_instances/` | `--check` of the scripts in those folders |
| Prompts | `prompts/` | |

## Entry points: from an input file to a reported status

Each run record stores its schedule next to its value, so a reported number can be followed back to the instance file.

| benchmark | record of run `r` of an instance | fields |
|---|---|---|
| RCPMS-II | `results/rcpms/fable5/full_16w_minipc/rcpms_10runs/bseo_<instance>_r<r>.json` (`rcpms_10runs_cem/` for BS-EO+CEM) | `permutation`, `cut_start`, `cut_end`, `makespan`, `verified_makespan` |
| IPMTC-II | `results/ipmtc/opus5/full_44w_xeon/ipmtc_10runs/<instance>_r<r>.json` (`ipmtc_10runs_200jobs/` for 200 jobs), indexed in `runs_index.csv` | `machine_schedules`, `makespan`, `verified_makespan` (the value returned by the PT authors' validator) |
| SSP-NPM-II | `results/npm/ssp-npm-set-ii/full_16w_minipc/{makespan,tft}/px-eo6_<instance>_r<r>.json` | `sequence`, `value`, `mode`, `seed` |
| SSP-NPM-I, exact | one line per instance in `results/npm/ssp-npm-set-i/full_16w_minipc/w16_3600/setI_{fmax,tft,ts}_final.jsonl` | `ub` and its source, `depth`, `subtrees`, `nodes`, `seconds`, `status` (`OPT` or `TIMEOUT`), `best`, `sequence` |

**An RCPMS-II certificate (instance 1).** The row `RCPMS_Instance_1_m=3_n=50_t=4` of `results/rcpms/fable5/full_16w_minipc/structural_certificates_180.csv` gives C0 = L1 = L_struct = L_base = 530. Two independent schedules attain it: the archived PT log `calmels_pt_brkga_git/PT-FMS/RCPMS/result/exec_1/PT_RCPMS_Instance_1_m=3_n=50_t=4.txt` (re-evaluated in `results/archived_by_instance/rcpms_pt_schedules.csv`) and the campaign record `bseo_RCPMS_Instance_1_m=3_n=50_t=4_r1.json`.

```bash
cd opus5x_fable5x/rcpms && python structural_certificates.py && cd ../..    # bounds of the 180 instances, under a second
python hardware_experiments/archived_pt_schedules.py --check              # the 1,798 archived PT schedules, seconds
```

**A closed exact search (SSP-NPM-I, TFT, instance 1).** The campaign record starts from the upper bound 134 of `reference/setI_ub_tft_heur.json`, enumerates 512 prefixes at depth 9 with 16 processes and ends with status `OPT` and value 134. The command below repeats it with two processes (64 prefixes at depth 6) in about two seconds and writes into `results/smoke/`.

```bash
cd "opus5x_fable5x/npm/exact solver"
python exato16.py --obj tft --ids 1 --time 60 --workers 2 --kernel-time 2 --ub-file reference/setI_ub_tft_heur.json --tag smoke_closed
```

**An interrupted exact search (SSP-NPM-I, TFT, instance 141).** The campaign record starts from the feasible value 416, enumerates 729 prefixes at depth 6 and reaches the 3,600-second limit with status `TIMEOUT`; the value stays a feasible upper bound, and its sequences are in `setI_ub_tft_abertas.json`. With a 20-second limit the same driver returns `TIMEOUT` and 416 in under a minute.

```bash
python exato16.py --obj tft --ids 141 --time 20 --workers 2 --kernel-time 2 --ub-file reference/setI_ub_tft_heur.json --tag smoke_open
cd ../../..
```

## Ablation of the exact search

`ablation_exact.py` keeps one result file per configuration (time limit and kernel time). The stored files are `ablation_exact.csv` (300 seconds per run, 16 instances, three objectives) and `ablation_exact_3600.csv` (3,600 seconds, TFT instances 101 and 102).

```bash
cd "opus5x_fable5x/npm/exact solver"
python ablation_exact.py --report          # summarize the stored 300-second file; runs nothing; writes ablation_exact_summary.csv
python ablation_exact.py --obj fmax,ts --arms full,no-memo,no-bound --time 300        # the stored configuration: runs only the
python ablation_exact.py --obj tft --arms full,no-memo,weak-bound,no-bound --time 300 # (instance, objective, arm) triples missing from the file
python ablation_exact.py --out ../../../results/smoke/ablation_new.csv --time 60 --ids 1,2 --obj tft   # a fresh configuration, in a new file
cd ../../..
```

A call whose `--time` differs from the time limit stored in the file stops with a message instead of reusing the stored rows. The summary gives, per objective and arm: the runs proved within the limit; the pairs closed by the arm and by the full arm, with the median and maximum node ratio over those pairs; the time ratio over the pairs whose full-arm time is at least 0.01 s, the resolution of the stored times; and the runs stopped at the limit, with the median number of nodes visited by then.

## Checks from archived records

**Rebuild group comparisons from the run records.** Run `python hardware_experiments/group_tests.py --from-runs` to regenerate `group_values.csv`, `group_tests.csv`, and `group_tests.md` from the campaign JSONs and the published reference tables. This option leaves the per-instance caches unchanged.

**SSP-NPM-II comparisons.** Run `python hardware_experiments/group_tests.py` from the repository root. The two PX-EO rows in `results/published_groups/group_tests.csv` report the two-sided exact sign and sign-flip probabilities for the six groups. The tests use the mean of the per-instance best values rounded to the integer precision of the published benchmark. Both tests give 0.0625 for makespan (five lower values and one tie) and 0.03125 for total flow time (six lower values). RCPMS-II and IPMTC-II use 20,000 sign assignments sampled with a fixed seed.

**SSP-NPM-I timing.** Match the instance number in `heuristic_16w_minipc/makespan/px-*.json` or `heuristic_16w_minipc/tft/px-*.json` to `instance` in the corresponding `full_16w_minipc/w16_3600/setI_fmax_final.jsonl` or `setI_tft_final.jsonl` under `results/npm/ssp-npm-set-i/`. Sum `wall_seconds` across the ten runs per instance, then add `seconds` from the matching exact-search record. With this combined time, 160 makespan and 144 TFT records with status `OPT` finish within 3,600 seconds. The paper gives exact-search times separately for all three objectives.

## Auditing the optimality records

For RCPMS-II, the instance reader and `mould_workloads` in `opus5x_fable5x/rcpms/rcpms_aggregate.py` reconstruct the workload for each active mold. The same file evaluates the exact partition cost for the unfragmented regime and the lower bound for the fragmented regime. `structural_certificates.py` pairs these bounds and the simple workload-and-setup bound with the archived best makespan. The CSV reports its source instance by name. The campaign JSONs store the corresponding schedules, and `rcpms_core.evaluate` re-evaluates them.

For SSP-NPM, the following paths are relative to `opus5x_fable5x/npm/exact solver/`.

| Scope | Bound or rule | Implementation |
|---|---|---|
| Assignment, makespan and TS | The processing workload bounds makespan. The union and spanning-tree bounds give lower bounds on insertions, and an assigned set remains contained in all its completions. | `particao_exata.py`, `lb_machine` and `bound`. |
| Assignment, TFT | A minimum-cost assignment to weighted job positions bounds the processing contribution. The minimum-union and Abel bounds cover the insertion contribution. | `exato16.py`, `bound` and its minimum-union and assignment helpers. |
| Machine, TS and makespan | Locatelli et al.'s insertion bounds, the remaining-insertions spanning-tree bound, and lexicographic dominance on adjacent jobs when no tool insertion occurs. Makespan uses the insertion optimum plus the fixed processing workload. | `npmx.c`, `extra_insertions_lb`, `mst_bound` and `ssp_rec`. |
| Machine, TFT | KTNS gives the insertion counts for a fixed prefix. Shortest-processing-time order bounds the remaining processing contribution. Remaining insertions are charged at the least costly available completion weights. | `npmx.c`, `tft_rec`. |
| Global proof status | The driver enumerates the eligible prefixes at the chosen depth and aggregates the timeout and unproved-leaf flags from every returned subtree. `OPT` requires completion of the search and a feasible matching incumbent. | `exato16.py`, prefix enumeration and final status. `campanha_exata_calmels2022a.py` handles the additional 140 instances. |

Each exact record stores the prefix depth, number of subtrees generated, nodes, runtime, and proof status. These are aggregate records. For the open TFT cases, `setI_ub_tft_abertas.json` contains feasible incumbents. In the 140-instance makespan set, `exact_fmax.jsonl` retains the corresponding `ub_sequence` values. The search timers and the combined recorded initialization and search times use the scopes described in Supplement K.

The paper source builds with XeLaTeX: select `main.tex` or `supplementary.tex` as the main document. The title page with the author information (`title_page.tex`) is uploaded to the journal as a separate file and is not part of the review package. Each version of the manuscript names, in its data availability statement, the commit of this repository it was checked against.

## Short runs of every solver

Each command finishes in seconds to minutes on a laptop and writes into `results/smoke/`.

```bash
# RCPMS: BS-EO and BS-EO+CEM
cd opus5x_fable5x/rcpms
python rcpms_final_campaign.py --select smoke --runs 1 --workers 2 --scale 0.5 --limit 1 --sizes 50 --out ../../results/smoke/rcpms_bseo
python rcpms_final_campaign.py --method cem --select smoke --runs 1 --workers 2 --scale 0.5 --limit 1 --sizes 50 --out ../../results/smoke/rcpms_cem
cd ../..

# RCPMS panel: CE-BCF, PA+VND, GRASP-PT/AC (one instance each, 10 s, through the panel adapters)
python gpt5_5_rcpms/code/panel_adapter.py --instance "calmels_pt_brkga_git/PT-FMS/RCPMS/instance/RCPMSII/RCPMS_Instance_22_m=4_n=50_t=7" --seed 1 --time-limit 10 --workers 2 --params-file gpt5_5_rcpms/irace-output/irace-best-configuration.args
python gemini3_1_rcpms/code/panel_adapter.py --instance "calmels_pt_brkga_git/PT-FMS/RCPMS/instance/RCPMSII/RCPMS_Instance_22_m=4_n=50_t=7" --seed 1 --time-limit 10 --workers 2 --params-file gemini3_1_rcpms/irace-output/irace-best-configuration.args
python opus4_6_rcpms/code/panel_adapter.py --instance "calmels_pt_brkga_git/PT-FMS/RCPMS/instance/RCPMSII/RCPMS_Instance_22_m=4_n=50_t=7" --seed 1 --time-limit 10 --workers 2 --params-file opus4_6_rcpms/irace-output/irace-best-configuration.args

# IPMTC: PR-EO v2
cd opus5x_fable5x/ipmtc
python ipmtc_final_campaign.py --select smoke --runs 1 --workers 2 --scale 0.02 --limit 2 --sizes 50 --out ../../results/smoke/ipmtc
cd ../..

# SSP-NPM: exact method and PX-EO
cd "opus5x_fable5x/npm/exact solver"
python exato16.py --obj fmax --ids 1,2 --time 20 --workers 2 --kernel-time 2 --ub-file reference/setI_ub_fmax_heur.json --tag smoke
cd "../heuristic solver"
python campanha_final.py --obj fmax --motor pxeo6 --tag smoke --time 5 --workers 2 --forcar-workers --limite 1
cd ../../..
```
