# RCPMS panel driver

`panel_campaign.py` runs the five RCPMS methods under one protocol — the same 180 instances, the same PT-matched wall-clock budget per stratum (`opus5x_fable5x/rcpms/reference/pt_budgets_rcpms_ii.csv`), the same seed rule (run `r` uses `20260801 % 100000 + r`), the same validation (every schedule is re-decoded by `rcpms_core.evaluate`, the replica of the authors' evaluator; a method cannot score with an infeasible schedule) and the same output (one JSON per (method, instance, run) plus `protocol.json`). Each solver runs in its own subprocess through the `panel_adapter.py` of its project:

| method | project / adapter | output directory |
|---|---|---|
| `cebcf` | `gpt5_5_rcpms/code/panel_adapter.py` | `results/rcpms/gpt5_5/cebcf` |
| `pavnd` | `gemini3_1_rcpms/code/panel_adapter.py` | `results/rcpms/gemini3_1/pavnd` |
| `grasppt` | `opus4_6_rcpms/code/panel_adapter.py` | `results/rcpms/opus4_6/grasppt` |
| `bseo`, `cem` | `opus5x_fable5x/rcpms/panel_adapter.py` | `results/rcpms/fable5/panel_bseo`, `panel_cem` (the reported BS-EO / BS-EO+CEM campaigns were run by `rcpms_final_campaign.py` instead, into `full_16w_minipc/`) |

`campaign_common.py` (shared with `opus5x_fable5x/rcpms`, `ipmtc` and copied into the NPM folders): atomic JSON writes, `protocol_manifest` (method, fields, source hashes), `bind_protocol` (freezes the protocol of a directory and refuses a mismatching run), `completed_runs` (damaged files are recomputed), `overrun_pct`.

```bash
cd rcpms_panel
python panel_campaign.py --method cebcf --select smoke --runs 1 --workers 2 --budget-scale 0.3 --dry-run     # plan only
python panel_campaign.py --method cebcf --select smoke --runs 1 --workers 2 --budget-scale 0.3               # smoke with the solver: 21 instances x 0.3 of the PT budget, ~12 min per method (there is no --limit) -> results/smoke/panel_cebcf_smoke_scaled
python panel_campaign.py --method cebcf   --workers 16 --params-file ../gpt5_5_rcpms/irace-output/irace-best-configuration.args
python panel_campaign.py --method pavnd   --workers 16 --params-file ../gemini3_1_rcpms/irace-output/irace-best-configuration.args
python panel_campaign.py --method grasppt --workers 16 --params-file ../opus4_6_rcpms/irace-output/irace-best-configuration.args
python panel_campaign.py --report        # results/rcpms/instance_panel.csv and group_panel.csv (S*, μ, σ per stratum)
```

Anything that is not the campaign (`--select smoke` or `--budget-scale != 1`) is written under `results/smoke/`, never into a campaign directory. Re-running a campaign command resumes it. The three competitor campaigns are complete (1800 runs each, ~85 h per method on the mini-PC with 16 workers).
