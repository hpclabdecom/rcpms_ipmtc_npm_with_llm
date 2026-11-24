# CODE_PROVENANCE

Every campaign driver writes a protocol manifest (`protocol*.json`) that records the SHA-256 (first 16 hex digits) of the solver and driver sources at the time the campaign ran. The campaigns ran from working copies of the sources that carry comments and docstrings and address the instances and results by the paths of the machines where they ran; the files in this repository are those sources without comments and docstrings and with the paths re-pointed to this tree. The manifests under `results/` therefore record the hashes of column 3, and the files here have the hashes of column 4. Column 5 says whether the Python abstract syntax tree of the repository file is identical to that of the campaign source (docstrings removed from both): `no (path constants only)` means that only path constants differ; `no (see below)` refers to the list of differences that follows the table. C files were compared through their preprocessed output (`gcc -fpreprocessed -dD -E -P`). No solver file (`bseo*`, `solver_v*`, `rcpms_core`, `ipmtc_*` except the campaign, reference, table and test drivers, `pxeo*`, `npmx`, `particao_exata`, the search code of `exato16`, the three competitor solvers) differs in syntax tree from the source that ran.

| repository file | campaign source | sha256 (campaign source, in the manifests) | sha256 (repository file) | same syntax tree |
|---|---|---|---|---|
| `opus5x_fable5x/rcpms/bseo.py` | `source/rcpms/bseo.py` | `1570cae492bbf2e5` | `28e30ae598625f0c` | yes |
| `opus5x_fable5x/rcpms/bseo_cem.py` | `source/rcpms/bseo_cem.py` | `31e66f06303561ff` | `f39358dc28a38d2b` | yes |
| `opus5x_fable5x/rcpms/bseo_par.py` | `source/rcpms/bseo_par.py` | `71886506cc2dc5f2` | `72407b271baa3210` | yes |
| `opus5x_fable5x/rcpms/panel_adapter.py` | `source/rcpms/panel_adapter.py` | `f50e2ec85082eb9a` | `2875bd54ada40644` | yes |
| `opus5x_fable5x/rcpms/rcpms_aggregate.py` | `source/rcpms/rcpms_aggregate.py` | `064d7382fb3b9739` | `090c0a61a35015a5` | no (see below) |
| `opus5x_fable5x/rcpms/rcpms_core.py` | `source/rcpms/rcpms_core.py` | `f0d0e2e23f163327` | `fb80f573a4439485` | yes |
| `opus5x_fable5x/rcpms/rcpms_final_campaign.py` | `source/rcpms/rcpms_final_campaign.py` | `353a2f3a5968a895` | `827e5b3cc84bccb4` | no (see below) |
| `opus5x_fable5x/rcpms/rcpms_pt_reference_ii.py` | `source/rcpms/rcpms_pt_reference_ii.py` | `c9cd098518eda36f` | `1b348b70bf7de90f` | no (path constants only) |
| `opus5x_fable5x/rcpms/solver_v2.py` | `source/rcpms/solver_v2.py` | `5d77da5b7b4a02b0` | `bcecf9e589796e9c` | yes |
| `opus5x_fable5x/rcpms/solver_v3.py` | `source/rcpms/solver_v3.py` | `8e35ad03fab4c352` | `cb40c7e1f5890f08` | yes |
| `opus5x_fable5x/rcpms/solver_v4.py` | `source/rcpms/solver_v4.py` | `814ddcbeaf5b67de` | `03fe1c48a058f4fc` | yes |
| `opus5x_fable5x/rcpms/test_rcpms_partition.py` | `source/rcpms/test_rcpms_partition.py` | `4b215440f4eb917c` | `e29a95e0d2fadf93` | yes |
| `opus5x_fable5x/ipmtc/ipmtc_ckernel.py` | `source/ipmtc/ipmtc_ckernel.py` | `e0e8dcdbcf201c2a` | `a32fe2d98283f011` | no (path constants only) |
| `opus5x_fable5x/ipmtc/ipmtc_core.py` | `source/ipmtc/ipmtc_core.py` | `50aafcf765575f25` | `088f0a23de526d96` | yes |
| `opus5x_fable5x/ipmtc/ipmtc_fast.py` | `source/ipmtc/ipmtc_fast.py` | `81dcfc92b7f421ac` | `6cecf6da4afd7c9c` | yes |
| `opus5x_fable5x/ipmtc/ipmtc_final_campaign.py` | `source/ipmtc/ipmtc_final_campaign.py` | `8b9e082e45c004ff` | `1dc121be3e164ddc` | no (see below) |
| `opus5x_fable5x/ipmtc/ipmtc_kernel.c` | `source/ipmtc/ipmtc_kernel.c` | `2b7f41d77d3ee9e9` | `af912f7def35af32` | n/a (C: the preprocessed sources are identical) |
| `opus5x_fable5x/ipmtc/ipmtc_pool.py` | `source/ipmtc/ipmtc_pool.py` | `30d8668a520f9726` | `29fdeb2ae99b28d1` | yes |
| `opus5x_fable5x/ipmtc/ipmtc_preo2.py` | `source/ipmtc/ipmtc_preo2.py` | `e4bb7f90a4961fde` | `f017ef5f4d227c5a` | yes |
| `opus5x_fable5x/ipmtc/ipmtc_pt_reference_ii.py` | `source/ipmtc/ipmtc_pt_reference_ii.py` | `c9cfb02b3e43d0db` | `437f5439b864c92c` | no (path constants only) |
| `opus5x_fable5x/ipmtc/ipmtc_table.py` | `source/ipmtc/ipmtc_table.py` | `1d9f20440a1a0036` | `af7ed940d0668603` | no (see below) |
| `opus5x_fable5x/ipmtc/test_ipmtc.py` | `source/ipmtc/test_ipmtc.py` | `920111349d31cfaf` | `26177959f52bcbe8` | yes |
| `opus5x_fable5x/ipmtc/test_ipmtc_oracle.py` | `source/ipmtc/test_ipmtc_oracle.py` | `55c0e59f555b1748` | `c314a7102ee9461e` | no (see below) |
| `opus5x_fable5x/npm/exact solver/exato16.py` | `NPM/setI/exato16.py` | `14a667f742580423` | `8551da44bf6cb074` | no (see below) |
| `opus5x_fable5x/npm/exact solver/fable_eval.py` | `NPM/setI/fable_eval.py` | `3bed5ce9cb73ab36` | `88c13160baa5c93c` | no (path constants only) |
| `opus5x_fable5x/npm/exact solver/gera_tabela_setI.py` | `NPM/setI/gera_tabela_setI.py` | `4ae9d1aedbc939fa` | `f35b7eab78ea27cd` | no (see below) |
| `opus5x_fable5x/npm/exact solver/gera_ub_setI.py` | `NPM/setI/gera_ub_setI.py` | `57b7cc342ae60aaa` | `308c5e0b4687c9a5` | no (path constants only) |
| `opus5x_fable5x/npm/exact solver/gera_ub_setI_ts.py` | `NPM/setI/gera_ub_setI_ts.py` | `aff2c4abc9811b47` | `73a05d505d3e7d93` | no (path constants only) |
| `opus5x_fable5x/npm/exact solver/gera_ub_setI_ts_pxeo.py` | `NPM/setI/gera_ub_setI_ts_pxeo.py` | `d2c0bd6c2500da1a` | `9db8e05d6fd5ea62` | no (path constants only) |
| `opus5x_fable5x/npm/exact solver/mede_invariancia.py` | `NPM/mede_invariancia.py` | `5ae37104564179ef` | `5ff2f136dbfb279c` | no (path constants only) |
| `opus5x_fable5x/npm/exact solver/npmx.c` | `NPM/setI/npmx.c` | `eadb44c7cfdc0075` | `856838fc60e7ca26` | n/a (C: the preprocessed sources are identical) |
| `opus5x_fable5x/npm/exact solver/npmx.py` | `NPM/setI/npmx.py` | `fa12bd25231801a6` | `1651d0bf7cb9d0ac` | yes |
| `opus5x_fable5x/npm/exact solver/particao_exata.py` | `NPM/setI/particao_exata.py` | `ea0c828daddd158b` | `a03533be55c0455c` | no (path constants only) |
| `opus5x_fable5x/npm/exact solver/paths.py` | `NPM/setI/paths.py` | `81dad1bda6e3dca3` | `f25c011767a7bd38` | no (see below) |
| `opus5x_fable5x/npm/heuristic solver/campaign_common.py` | `NPM/setII/campaign_common.py` | `8fc6fdedd58c87a7` | `208af9641c04690c` | no (see below) |
| `opus5x_fable5x/npm/heuristic solver/campanha_final.py` | `NPM/setII/campanha_final.py` | `e75e6e05a9db10b3` | `07d92bb1b248eab9` | no (see below) |
| `opus5x_fable5x/npm/heuristic solver/campanha_setII.py` | `NPM/setII/campanha_setII.py` | `d9ff6967386a1506` | `e92f3ba24c1eae6f` | no (see below) |
| `opus5x_fable5x/npm/heuristic solver/fable_eval.py` | `NPM/setII/fable_eval.py` | `3bed5ce9cb73ab36` | `9fe9d96433a6caed` | yes |
| `opus5x_fable5x/npm/heuristic solver/gera_tabela_setII.py` | `NPM/setII/gera_tabela_setII.py` | `383dd1681b67477a` | `2120f32b8a642a4d` | no (see below) |
| `opus5x_fable5x/npm/heuristic solver/npmx.c` | `NPM/setII/npmx.c` | `eadb44c7cfdc0075` | `856838fc60e7ca26` | n/a (C: the preprocessed sources are identical) |
| `opus5x_fable5x/npm/heuristic solver/npmx.py` | `NPM/setII/npmx.py` | `fa12bd25231801a6` | `1651d0bf7cb9d0ac` | yes |
| `opus5x_fable5x/npm/heuristic solver/paths.py` | `NPM/setII/paths.py` | `81dad1bda6e3dca3` | `fd4094ebb1caa2bc` | no (see below) |
| `opus5x_fable5x/npm/heuristic solver/pxeo.py` | `NPM/setII/pxeo.py` | `b498ffb190453568` | `305ef123da722e1d` | yes |
| `opus5x_fable5x/npm/heuristic solver/pxeo2.py` | `NPM/setII/pxeo2.py` | `d48fe5b5666a07b2` | `d8ad0b344f3e1a56` | yes |
| `opus5x_fable5x/npm/heuristic solver/pxeo3.py` | `NPM/setII/pxeo3.py` | `7c1c3bb20f7f0dfc` | `139115259da75e84` | yes |
| `opus5x_fable5x/npm/heuristic solver/pxeo3_tt.py` | `NPM/setII/pxeo3_tt.py` | `c8f206d91480e53e` | `d90ee6c1cc8f9def` | yes |
| `opus5x_fable5x/npm/heuristic solver/pxeo4.py` | `NPM/setII/pxeo4.py` | `cc0700299968452e` | `1551d6a0279af563` | yes |
| `opus5x_fable5x/npm/heuristic solver/pxeo6.py` | `NPM/setII/pxeo6.py` | `f0d6ae1c203e9b76` | `39f786bf627350d3` | yes |
| `rcpms_panel/campaign_common.py` | `source/campaign_common.py` | `8fc6fdedd58c87a7` | `208af9641c04690c` | no (see below) |
| `rcpms_panel/panel_campaign.py` | `source/panel_campaign.py` | `651480b7dee62d68` | `b84deccbcc8d805f` | no (path constants only) |
| `calibration_instances/make_training_split.py` | `source/make_training_split.py` | `f105d506774b72e2` | `5ed6a70198f1877c` | no (see below) |
| `calibration_instances/make_training_split_npm.py` | `source/make_training_split_npm.py` | `78190ba5ce30b9e8` | `c60707e41d647366` | no (path constants only) |
| `gpt5_5_rcpms/code/panel_adapter.py` | `gpt5_5_rcpms/code/panel_adapter.py` | `9e6584ce35730679` | `9f8c8d95e65ef6f7` | yes |
| `gpt5_5_rcpms/code/rcpms_ce_bcf.py` | `gpt5_5_rcpms/code/rcpms_ce_bcf.py` | `bd2a2d28a94d644b` | `0024d28288b48ecf` | yes |
| `gpt5_5_rcpms/code/rcpms_irace_runner.py` | `gpt5_5_rcpms/code/rcpms_irace_runner.py` | `cf8b50b938e6f5b2` | `1b1d4fc7658ce605` | yes |
| `gemini3_1_rcpms/code/gemini_irace_runner.py` | `gemini3_1_rcpms/code/gemini_irace_runner.py` | `d4fddd69d41b3165` | `3c5e2dc9810e26b4` | no (path constants only) |
| `gemini3_1_rcpms/code/panel_adapter.py` | `gemini3_1_rcpms/code/panel_adapter.py` | `fdddf7a744c45bc7` | `4dc3b92806609721` | no (path constants only) |
| `gemini3_1_rcpms/code/rcpms_pa_vnd.py` | `gemini3_1_rcpms/rcpms_pa_vnd.py` | `e8c8a81bea599fdc` | `ae83d1936c2dc53a` | no (path constants only) |
| `opus4_6_rcpms/code/grasp_pt_rcpms.py` | `opus4_6_rcpms/RCPMS/grasp_pt_rcpms.py` | `2612bc2a4a7b3396` | `7a87b4766e21e75d` | yes |
| `opus4_6_rcpms/code/irace-runner.py` | `opus4_6_rcpms/RCPMS/irace-runner.py` | `c25c7fe75876edf0` | `7a05dde67e318761` | yes |
| `opus4_6_rcpms/code/panel_adapter.py` | `opus4_6_rcpms/RCPMS/panel_adapter.py` | `4a1de590bee02a7a` | `4123f3266a93cff3` | yes |

## Differences

Files that differ from the campaign source beyond the removal of comments and the re-pointing of paths, and what the difference is. None of them changes a solver, a seed, an allowance, a selection rule or a protocol hash of a reported campaign.

| file | difference |
|---|---|
| `opus5x_fable5x/rcpms/rcpms_final_campaign.py`, `opus5x_fable5x/ipmtc/ipmtc_final_campaign.py` | `--select calibration` and `--select evaluation` (the instances of the manifests in `calibration_instances/` and `evaluation_instances/`; the protocol manifest records the selection); `--budget-series` (allowance = mean elapsed time of a PT series of `results/pt_summary.csv`, recorded as `budget_source`); `guard_output` refuses `--select` other than `all`, `--scale` other than 1 or `--use-prior` when any component of `--out` starts with `full_`; a missing `--params-file` stops with a message |
| `opus5x_fable5x/rcpms/rcpms_aggregate.py`, `opus5x_fable5x/ipmtc/test_ipmtc_oracle.py` | the validator (`harness2`) is looked up in `validator_PT/` first and as `harness2` or `harness2.exe` |
| `opus5x_fable5x/rcpms/rcpms_aggregate.py` | `mould_workloads`, `fragmented_floor` and `exact_unfragmented_optimum` are computed over the molds that some job requires (the set F), not over the declared mold count; the two coincide on 177 of the 180 RCPMS-II instances, and on instances 22, 59 and 60 (one declared mold without jobs) the declared count overstated the bounds. The campaign solver uses the used molds; `structural_certificates.py` writes the table |
| `opus5x_fable5x/ipmtc/ipmtc_table.py` | reads the two campaign folders (`ipmtc_10runs`, `ipmtc_10runs_200jobs`); console output only |
| `opus5x_fable5x/npm/exact solver/exato16.py` | the optional published upper bound (`--ub-publicado`) is read from the BRKGA+VND reference (`opus5x_fable5x/npm/reference/brkga_por_instancia.csv`) |
| `opus5x_fable5x/npm/exact solver/gera_tabela_setI.py`, `opus5x_fable5x/npm/heuristic solver/gera_tabela_setII.py` | aggregators: the reference is BRKGA+VND per instance (and Calmels' MILP and ILS); output as JSON or text |
| `opus5x_fable5x/npm/exact solver/paths.py`, `opus5x_fable5x/npm/heuristic solver/paths.py` | paths of this tree; `BRKGA_CSV` |
| `opus5x_fable5x/npm/heuristic solver/campanha_setII.py` | the group tables hold the BRKGA+VND group values (mean of best values, mean, seconds) and the wall-clock allowance of a PX-EO run; the allowances are the ones recorded in every run of the campaigns (`requested_budget`) |
| `opus5x_fable5x/npm/heuristic solver/campanha_final.py` | `--set I`, `--orcamento-ref brkga` (allowance = BRKGA+VND mean time of the group, output in `brkga_time_16w_minipc*`), `--select reservada` (held-out sample); the default selection, seeds and allowances are those of the campaigns |
| `rcpms_panel/campaign_common.py`, `opus5x_fable5x/npm/heuristic solver/campaign_common.py` | `_file_hash` normalises line ends before hashing, so that the hashes written in new protocol manifests do not depend on the line-end conversion of the checkout; on the files of this repository (LF) the hashes are unchanged |
| `calibration_instances/make_training_split.py` | README template and report header in English, paths of this tree |
| `hardware_experiments/calibration_sensitivity/select_constants.py` (campaign source `source/select_constants.py`, `4b7a9896631f7b7f`) | repository root found from the file; sample manifests read from `calibration_instances/`; `--sample {ours,pt}`; `report()` reads the CSV columns `improvement_pct` and `paired_sigma_pct` |

Files written for this repository, with no campaign-source counterpart: `setup_external.py`; `hardware_experiments/pt_reference/{pt_common.py, run_pt.py, parse_pt_logs.py, validate_pt_log.py, build_pt.py, build_pt.sh}`, `hardware_experiments/{run_pt_campaign.py, smoke_pt_campaign.py, analyze_hardware.py, hardware_tables.py, significance_tests.py}`, `hardware_experiments/calibration_sensitivity/development_vs_heldout.py`; `calibration_instances/install_pt_samples.py` (installs the PT authors' calibration lists, checked by SHA-256), `evaluation_instances/make_evaluation_split.py`; `opus5x_fable5x/npm/heuristic solver/{campanha_brkga_minipc.py, CAMPANHA_BRKGA_MINIPC.bat, ablation_modes.py}`, `opus5x_fable5x/npm/exact solver/ablation_exact.py`.
