# Results

Every campaign folder holds one JSON record per (instance, run), written when the run finishes, and a protocol manifest (`protocol*.json`) with the parameters, the machine, the seeds and the SHA-256 of the sources. Every record contains the returned schedule and its value re-evaluated by an independent evaluator. Aggregated tables sit next to the records.

## Campaigns of the paper

| folder | benchmark | method | machine | records |
|---|---|---|---|---|
| `rcpms/fable5/full_16w_minipc/rcpms_10runs` | RCPMS-II, 180 | BS-EO | mini-PC, 16 workers | 1,800 |
| `rcpms/fable5/full_16w_minipc/rcpms_10runs_cem` | RCPMS-II, 180 | BS-EO+CEM | mini-PC, 16 workers | 1,800 |
| `rcpms/gpt5_5/cebcf`, `rcpms/gemini3_1/pavnd`, `rcpms/opus4_6/grasppt` | RCPMS-II, 180 | CE-BCF, PA+VND, GRASP-PT/AC | mini-PC, 16 workers | 1,800 each |
| `rcpms/fable5/full_16w_minipc/structural_certificates_180.csv` | RCPMS-II, 180 | C0, L1, L_struct, L_base and certificates | | |
| `rcpms/instance_panel.csv`, `rcpms/group_panel.csv` | RCPMS-II | the five panel solvers by instance and group | | |
| `ipmtc/opus5/full_44w_xeon/ipmtc_10runs`, `ipmtc_10runs_200jobs` | IPMTC-II, 1,440 | PR-EO v2 | Xeon, 44 workers | 8,400 + 6,000; `runs_index.csv` indexes all runs |
| `npm/ssp-npm-set-i/full_16w_minipc/w16_3600` | SSP-NPM-I, 160 | exact method, makespan, TFT, TS | mini-PC, 16 processes, 3,600 s | one JSONL line per instance and objective |
| `npm/ssp-npm-set-i/heuristic_16w_minipc/{makespan,tft}` | SSP-NPM-I, 160 | PX-EO under the fixed group allowances; the best of the ten runs is the initial upper bound of the exact method | mini-PC, 16 workers | 1,600 + 1,600 |
| `npm/ssp-npm-set-i/brkga_time_16w_minipc/{makespan,tft}` | SSP-NPM-I, 160 | PX-EO with the published BRKGA+VND group times as allowances | mini-PC, 16 workers | 1,600 + 1,600; `brkga_time_setI_<obj>.csv` per instance |
| `npm/calmels2022a/full_16w_minipc/w16_3600` | Calmels (2022a), 140 | exact method, makespan | mini-PC, 16 processes, 3,600 s | `exact_fmax.jsonl`, `pxeo_ub_runs.jsonl`, `summary_by_group.csv` |
| `npm/ssp-npm-set-ii/full_16w_minipc/{makespan,tft}` | SSP-NPM-II, 480 | PX-EO | mini-PC, 16 workers | 4,800 + 4,800 |

## Comparisons with the reference studies

| folder or file | content | script |
|---|---|---|
| `published_groups/` | published group values of the PT and BRKGA+VND studies, our group values, and the group-level tests | `hardware_experiments/group_tests.py` |
| `significance/ours/` | instance-level tests of BS-EO+CEM against BS-EO | `hardware_experiments/significance_tests.py` |
| `archived_by_instance/` | comparison with the archived PT and BRKGA+VND runs by instance, inside and outside our development subsets, the redraws of the subsets, and the re-evaluation of the archived PT schedules of RCPMS-II | `hardware_experiments/archived_by_instance.py`, `hardware_experiments/archived_pt_schedules.py` |
| `npm/detector_denominators.csv` | the construction ratios that select the PX-EO procedure, with numerators and denominators, on SSP-NPM-I and SSP-NPM-II | `opus5x_fable5x/npm/heuristic solver/detector_denominators.py` |

## Controls, ablations and sensitivity

| folder or file | content | script |
|---|---|---|
| `rcpms/pt/evaluation_instances_minipc{,_trigger}/makespan` | PT on the mini-PC over the RCPMS-II evaluation sample, full number of exchanges and early stop, ten runs per instance | `hardware_experiments/pt_reference/run_pt.py` |
| `ipmtc/pt/evaluation_instances_xeon/makespan` | PT on the Xeon over the IPMTC-II evaluation sample, full number of exchanges, one run per instance | idem |
| `ipmtc/pt/evaluation_instances_xeon_trigger/makespan` | PT on the Xeon, early stop, ten runs per instance | idem |
| `npm/brkga/evaluation_instances_minipc/` | BRKGA+VND on the mini-PC over the SSP-NPM evaluation samples (`I/`, `II/`; three makespan and ten TFT runs on SSP-NPM-II), with `report_by_group.csv` and `report_per_instance.csv` | `hardware_experiments/brkga_reference/run_brkga.py`, `report_brkga.py` |
| `rcpms/fable5/pt_early_stop_time_16w_minipc/{bseo,cem}` | BS-EO and BS-EO+CEM with the early-stopped PT's time as allowance | `opus5x_fable5x/rcpms/rcpms_final_campaign.py --budget-series` |
| `pt_runs.csv`, `pt_summary.csv`, `pt_invalid_runs.csv`, `pt_campaign_minipc.log` | parsed PT logs (re-runs here and the published logs of the sample instances) | `hardware_experiments/pt_reference/parse_pt_logs.py` |
| `hardware_control.csv`, `hardware_control_rcpms_instances.csv`, `hardware_control_ipmtc_classes_{early_stop,full}.csv` | the hardware table of the paper, with the runs per side of each row and the difference of means, and its per-instance and per-class tables (the full-length IPMTC-II PT series has one run per instance and is paired with the first PR-EO run) | `hardware_experiments/hardware_control.py` |
| `ipmtc/opus5/ablation_44w_xeon/` | ablation of the periodic repartitioning (`noresplit`, `control`), `ablation_preo_summary.csv`, `prefix_reuse.csv` | `opus5x_fable5x/ipmtc/ablation_preo.py`, `prefix_reuse_benchmark.py` |
| `npm/ssp-npm-set-i/ablation_exact/` | ablation of the bounds and memoization of the exact method: the run files and their summaries (`*_summary.csv`: proofs, node and time ratios over the pairs both arms close, work done by the runs stopped at the limit) | `opus5x_fable5x/npm/exact solver/ablation_exact.py` |
| `npm/ssp-npm-set-ii/ablation_modes/` | ablation of the PX-EO procedure selection | `opus5x_fable5x/npm/heuristic solver/ablation_modes.py` |
| `npm/ssp-npm-set-ii/ablation_size_guard/` | out-of-sample test of the TFT size threshold of the PX-EO selector (24 evaluation instances, arms `JT_MIN` 6000 and 0) | `opus5x_fable5x/npm/heuristic solver/ablation_size_guard.py` |
| `rcpms/fable5/full_16w_minipc/constant_selection{,_pt}`, `ipmtc/opus5/full_44w_xeon/constant_selection{,_pt}` | one-factor screens of the design constants on our development subsets and on the PT authors' calibration subsets | `hardware_experiments/calibration_sensitivity/select_constants.py` |
| `npm/ssp-npm-set-ii/sensitivity/` | PX-EO with its quantities re-read on the PT authors' subset, and a re-run of the published configuration | `opus5x_fable5x/npm/heuristic solver treinoPT/treinoPT_avalia.py` |

Machines: mini-PC = AMD Ryzen 7 5700, 8 cores, 16 threads, 16 GB; Xeon = Intel Xeon E5-2696 v4, 22 cores, 44 threads, 16 GB; both Windows 11 Pro. The `instance` and path fields of the records hold the paths of the machine that ran the campaign. Short runs made with the scripts go to `results/smoke/`, which is not part of the repository.
