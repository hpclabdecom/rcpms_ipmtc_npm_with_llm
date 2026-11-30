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
| Ablation of the exact search | `results/npm/ssp-npm-set-i/ablation_exact/` | `cd "opus5x_fable5x/npm/exact solver" && python ablation_exact.py` (see its README) |
| SSP-NPM-II comparison with BRKGA+VND (group values, tests) | `results/npm/ssp-npm-set-ii/full_16w_minipc/` | `python hardware_experiments/group_tests.py`; `cd "opus5x_fable5x/npm/heuristic solver" && python gera_tabela_setII.py --obj fmax --json` |
| Equality with the union bound in the best schedules | the Set-I and Set-II records | `cd "opus5x_fable5x/npm/exact solver" && python mede_invariancia.py --fonte exato` (`--fonte setII` for SSP-NPM-II) |
| Ablation of the PX-EO procedure selection | `results/npm/ssp-npm-set-ii/ablation_modes/` | `cd "opus5x_fable5x/npm/heuristic solver" && python ablation_modes.py --relatorio --obj both --runs 3` |
| Hardware control (PT and BRKGA+VND on our machines) | `results/{rcpms,ipmtc}/pt/`, `results/npm/brkga/`, `results/pt_runs.csv` | `python hardware_experiments/hardware_control.py` |
| Configuration on the PT authors' calibration subsets | `results/*/.../constant_selection_pt`, `results/npm/ssp-npm-set-ii/sensitivity/` | `python hardware_experiments/calibration_sensitivity/select_constants.py --report`; `cd "opus5x_fable5x/npm/heuristic solver treinoPT" && python treinoPT_calibra.py --compara` |
| Development, calibration and evaluation subsets | `calibration_instances/`, `evaluation_instances/` | `--check` of the scripts in those folders |
| Prompts | `prompts/` | |

## Checks from archived records

**Rebuild group comparisons from the run records.** Run `python hardware_experiments/group_tests.py --from-runs` to regenerate `group_values.csv`, `group_tests.csv`, and `group_tests.md` from the campaign JSONs and the published reference tables. This option leaves the per-instance caches unchanged.

**SSP-NPM-II comparisons.** Run `python hardware_experiments/group_tests.py` from the repository root. The two PX-EO rows in `results/published_groups/group_tests.csv` report the two-sided exact sign and sign-flip probabilities for the six groups. The tests use the mean of the per-instance best values rounded to the integer precision of the published benchmark. Both tests give 0.0625 for makespan (five lower values and one tie) and 0.03125 for total flow time (six lower values). RCPMS-II and IPMTC-II use 20,000 sign assignments sampled with a fixed seed.

**SSP-NPM-I timing.** Match the instance number in `heuristic_16w_minipc/makespan/px-*.json` or `heuristic_16w_minipc/tft/px-*.json` to `instance` in the corresponding `full_16w_minipc/w16_3600/setI_fmax_final.jsonl` or `setI_tft_final.jsonl` under `results/npm/ssp-npm-set-i/`. Sum `wall_seconds` across the ten runs per instance, then add `seconds` from the matching exact-search record. With this combined time, 160 makespan and 144 TFT records with status `OPT` finish within 3,600 seconds. The paper gives exact-search times separately for all three objectives.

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
