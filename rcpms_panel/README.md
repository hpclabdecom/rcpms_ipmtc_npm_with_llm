# RCPMS panel driver

`panel_campaign.py` runs the RCPMS solvers under one protocol: the 180 RCPMS-II instances, the PT group time as nominal budget (`opus5x_fable5x/rcpms/reference/pt_budgets_rcpms_ii.csv`), ten runs per instance with seed 20260801 mod 100000 + r, 16 workers, and re-evaluation of every schedule with the port of the PT evaluator. Each solver is called through the `panel_adapter.py` of its folder.

| method | solver | adapter | results |
|---|---|---|---|
| `cebcf` | CE-BCF (GPT-5.5) | `gpt5_5_rcpms/code/panel_adapter.py` | `results/rcpms/gpt5_5/cebcf` |
| `pavnd` | PA+VND (Gemini 3.1) | `gemini3_1_rcpms/code/panel_adapter.py` | `results/rcpms/gemini3_1/pavnd` |
| `grasppt` | GRASP-PT/AC (Opus 4.6) | `opus4_6_rcpms/code/panel_adapter.py` | `results/rcpms/opus4_6/grasppt` |
| `bseo`, `cem` | BS-EO, BS-EO+CEM (Fable 5) | `opus5x_fable5x/rcpms/panel_adapter.py` | the campaigns of these two solvers use `opus5x_fable5x/rcpms/rcpms_final_campaign.py` |

`campaign_common.py`: atomic JSON records, protocol manifests with source hashes, resumption.

```bash
cd rcpms_panel
python panel_campaign.py --method cebcf --select smoke --runs 1 --workers 2 --budget-scale 0.3 --dry-run   # plan
python panel_campaign.py --method cebcf --select smoke --runs 1 --workers 2 --budget-scale 0.3             # 21 instances at 30 % of the budget (minutes)
python panel_campaign.py --method cebcf   --workers 16 --params-file ../gpt5_5_rcpms/irace-output/irace-best-configuration.args
python panel_campaign.py --method pavnd   --workers 16 --params-file ../gemini3_1_rcpms/irace-output/irace-best-configuration.args
python panel_campaign.py --method grasppt --workers 16 --params-file ../opus4_6_rcpms/irace-output/irace-best-configuration.args
python panel_campaign.py --report         # results/rcpms/instance_panel.csv and group_panel.csv
```

Runs with `--select smoke` or a budget scale other than 1 are written under `results/smoke/`.
