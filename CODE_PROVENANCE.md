# Code provenance

Every campaign driver writes a protocol manifest (`protocol*.json` next to its results) with the SHA-256 (first 16 hex digits) of the solver and driver sources used in the campaign. The table maps each released source file to the hash recorded in the manifests.

The released files carry English docstrings and comments, and use paths within this repository for instances and results. The last column hashes the released files after converting CRLF line endings to LF. Apply that conversion before comparing a hash from a checkout or the repository archive. The middle column gives the campaign hashes as recorded in the protocol manifests.

| released file | SHA-256 recorded in the campaign manifests | SHA-256 of the released file |
|---|---|---|
| `opus5x_fable5x/rcpms/bseo.py` | `1570cae492bbf2e5` | `4dec2ea99e2a193b` |
| `opus5x_fable5x/rcpms/bseo_cem.py` | `31e66f06303561ff` | `da9b7b546c51157e` |
| `opus5x_fable5x/rcpms/bseo_par.py` | `71886506cc2dc5f2` | `467f7ae159b10d2d` |
| `opus5x_fable5x/rcpms/panel_adapter.py` | `f50e2ec85082eb9a` | `fcf2b56330a7cd8a` |
| `opus5x_fable5x/rcpms/rcpms_aggregate.py` | `064d7382fb3b9739` | `1ea769111441024a` |
| `opus5x_fable5x/rcpms/rcpms_core.py` | `f0d0e2e23f163327` | `f8d026de09b5b3e3` |
| `opus5x_fable5x/rcpms/rcpms_final_campaign.py` | `353a2f3a5968a895` | `b25372579d94c8cb` |
| `opus5x_fable5x/rcpms/rcpms_pt_reference_ii.py` | `c9cd098518eda36f` | `d75d1cdbdd878427` |
| `opus5x_fable5x/rcpms/solver_v2.py` | `5d77da5b7b4a02b0` | `40555b7090ad9864` |
| `opus5x_fable5x/rcpms/solver_v3.py` | `8e35ad03fab4c352` | `a95bd42bbb997e82` |
| `opus5x_fable5x/rcpms/solver_v4.py` | `814ddcbeaf5b67de` | `4091fffea51299a1` |
| `opus5x_fable5x/rcpms/test_rcpms_partition.py` | `4b215440f4eb917c` | `b339ee1f5f183425` |
| `opus5x_fable5x/ipmtc/ipmtc_ckernel.py` | `e0e8dcdbcf201c2a` | `e629c6fe791e9a09` |
| `opus5x_fable5x/ipmtc/ipmtc_core.py` | `50aafcf765575f25` | `3f2865534df30927` |
| `opus5x_fable5x/ipmtc/ipmtc_fast.py` | `81dcfc92b7f421ac` | `a73a4efdebc7cb0b` |
| `opus5x_fable5x/ipmtc/ipmtc_final_campaign.py` | `8b9e082e45c004ff` | `852395358a973d2e` |
| `opus5x_fable5x/ipmtc/ipmtc_kernel.c` | `2b7f41d77d3ee9e9` | `3cb854262df35a9c` |
| `opus5x_fable5x/ipmtc/ipmtc_pool.py` | `30d8668a520f9726` | `2bfe2cd9d145aaeb` |
| `opus5x_fable5x/ipmtc/ipmtc_preo2.py` | `e4bb7f90a4961fde` | `46f19ea49f3668b0` |
| `opus5x_fable5x/ipmtc/ipmtc_pt_reference_ii.py` | `c9cfb02b3e43d0db` | `e61eb696c7b4bfd3` |
| `opus5x_fable5x/ipmtc/ipmtc_table.py` | `1d9f20440a1a0036` | `6e668ccef6bcfda1` |
| `opus5x_fable5x/ipmtc/test_ipmtc.py` | `920111349d31cfaf` | `a612b21ac9034c5c` |
| `opus5x_fable5x/ipmtc/test_ipmtc_oracle.py` | `55c0e59f555b1748` | `2701c901d82739e7` |
| `opus5x_fable5x/npm/exact solver/exato16.py` | `14a667f742580423` | `75117b6a2f44c9ba` |
| `opus5x_fable5x/npm/exact solver/fable_eval.py` | `3bed5ce9cb73ab36` | `7f40cbfba195609b` |
| `opus5x_fable5x/npm/exact solver/gera_tabela_setI.py` | `4ae9d1aedbc939fa` | `e9ca9e52d10a2340` |
| `opus5x_fable5x/npm/exact solver/gera_ub_setI.py` | `57b7cc342ae60aaa` | `d42fa45f4c3dde50` |
| `opus5x_fable5x/npm/exact solver/gera_ub_setI_ts.py` | `aff2c4abc9811b47` | `b70cfd13f784df68` |
| `opus5x_fable5x/npm/exact solver/gera_ub_setI_ts_pxeo.py` | `d2c0bd6c2500da1a` | `d1f480d332432d50` |
| `opus5x_fable5x/npm/exact solver/mede_invariancia.py` | `5ae37104564179ef` | `4711c3b273ecd096` |
| `opus5x_fable5x/npm/exact solver/npmx.c` | `eadb44c7cfdc0075` | `63d6913a3e5f23fa` |
| `opus5x_fable5x/npm/exact solver/npmx.py` | `fa12bd25231801a6` | `8c2aab371bd2b25a` |
| `opus5x_fable5x/npm/exact solver/particao_exata.py` | `ea0c828daddd158b` | `b5ee57a184a12fcf` |
| `opus5x_fable5x/npm/exact solver/paths.py` | `81dad1bda6e3dca3` | `dda7143e37f8102d` |
| `opus5x_fable5x/npm/heuristic solver/campaign_common.py` | `8fc6fdedd58c87a7` | `d9f54757f96d729a` |
| `opus5x_fable5x/npm/heuristic solver/campanha_final.py` | `e75e6e05a9db10b3` | `5d2f23b399d6bf08` |
| `opus5x_fable5x/npm/heuristic solver/campanha_setII.py` | `d9ff6967386a1506` | `d55c9aa67eaa1f8f` |
| `opus5x_fable5x/npm/heuristic solver/fable_eval.py` | `3bed5ce9cb73ab36` | `fbefcdea751d7ca3` |
| `opus5x_fable5x/npm/heuristic solver/gera_tabela_setII.py` | `383dd1681b67477a` | `1541ccf61f83b392` |
| `opus5x_fable5x/npm/heuristic solver/npmx.c` | `eadb44c7cfdc0075` | `63d6913a3e5f23fa` |
| `opus5x_fable5x/npm/heuristic solver/npmx.py` | `fa12bd25231801a6` | `8c2aab371bd2b25a` |
| `opus5x_fable5x/npm/heuristic solver/paths.py` | `81dad1bda6e3dca3` | `3a2ffb38af58d428` |
| `opus5x_fable5x/npm/heuristic solver/pxeo.py` | `b498ffb190453568` | `99d7cbceab5bfe7e` |
| `opus5x_fable5x/npm/heuristic solver/pxeo2.py` | `d48fe5b5666a07b2` | `b143a79b80153d33` |
| `opus5x_fable5x/npm/heuristic solver/pxeo3.py` | `7c1c3bb20f7f0dfc` | `5855c000766c676b` |
| `opus5x_fable5x/npm/heuristic solver/pxeo3_tt.py` | `c8f206d91480e53e` | `9ea5215f576f1198` |
| `opus5x_fable5x/npm/heuristic solver/pxeo4.py` | `cc0700299968452e` | `49370ce173f07903` |
| `opus5x_fable5x/npm/heuristic solver/pxeo6.py` | `f0d6ae1c203e9b76` | `bd645938d2979ce0` |
| `rcpms_panel/campaign_common.py` | `8fc6fdedd58c87a7` | `d9f54757f96d729a` |
| `rcpms_panel/panel_campaign.py` | `651480b7dee62d68` | `7ec478770d781053` |
| `calibration_instances/make_training_split.py` | `f105d506774b72e2` | `d5d5e1edf09b0627` |
| `calibration_instances/make_training_split_npm.py` | `78190ba5ce30b9e8` | `a0c26e95ec07e5cf` |
| `gpt5_5_rcpms/code/panel_adapter.py` | `9e6584ce35730679` | `470e3b50f219b513` |
| `gpt5_5_rcpms/code/rcpms_ce_bcf.py` | `bd2a2d28a94d644b` | `12fb195001179971` |
| `gpt5_5_rcpms/code/rcpms_irace_runner.py` | `cf8b50b938e6f5b2` | `f17789cb93e44df7` |
| `gemini3_1_rcpms/code/gemini_irace_runner.py` | `d4fddd69d41b3165` | `7cec68222dee6e56` |
| `gemini3_1_rcpms/code/panel_adapter.py` | `fdddf7a744c45bc7` | `0f5c3cec2cd97267` |
| `gemini3_1_rcpms/code/rcpms_pa_vnd.py` | `e8c8a81bea599fdc` | `bf7f8ca0346c661b` |
| `opus4_6_rcpms/code/grasp_pt_rcpms.py` | `2612bc2a4a7b3396` | `67988bb661521698` |
| `opus4_6_rcpms/code/irace-runner.py` | `c25c7fe75876edf0` | `fd960e512a74e587` |
| `opus4_6_rcpms/code/panel_adapter.py` | `4a1de590bee02a7a` | `6c4a8ba2058f3d6c` |

Scripts written for the analyses and controls (`hardware_experiments/`, the ablation drivers, `calibration_instances/install_pt_samples.py`, `evaluation_instances/make_evaluation_split.py`) have no campaign manifest; their outputs are the files cited in the README of each results folder.
