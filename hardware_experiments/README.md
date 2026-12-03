# Controls and statistical analyses

| path | content |
|---|---|
| `group_tests.py` | comparison with the values published by the reference studies, by group: our S* and mu rounded to the published precision, mean relative difference with a bootstrap interval over groups, Wilcoxon, sign and sign-flip permutation tests; output in `results/published_groups/` |
| `significance_tests.py` | instance-level tests between two of our solvers (BS-EO+CEM against BS-EO); output in `results/significance/ours/` |
| `archived_by_instance.py` | comparison with the archived reference runs by instance, inside and outside our development subsets: paired differences, group values without the development instances, the inside-minus-outside contrast against 10,000 redraws of the subsets, and the RCPMS-II certificates obtained with the archived PT schedules; output in `results/archived_by_instance/` |
| `archived_pt_schedules.py` | decodes the machine sequences of the 1,798 RCPMS-II logs archived with the PT study, checks job coverage and recomputes every makespan; output in `results/archived_by_instance/` |
| `pt_reference/` | the PT of the reference study re-run on our machines over the evaluation samples (RCPMS-II on the mini-PC, IPMTC-II on the Xeon) |
| `brkga_reference/` | the BRKGA+VND of the reference study re-run on the mini-PC over the SSP-NPM evaluation samples |
| `run_pt_campaign.py`, `smoke_pt_campaign.py` | the PT control of a machine as one resumable command, and its pre-flight check |
| `hardware_control.py` | the hardware table of the paper and its per-instance and per-class tables, from the runs above, the published group times and our campaign records |
| `calibration_sensitivity/` | one-factor screens of the design constants on our development subsets and on the PT authors' calibration subsets |

## Hardware control

The campaigns gave each run a nominal wall-clock allowance derived from the published times of the reference methods, measured on other hardware. The control runs the reference implementations, unchanged and with their published configurations, on the machine of each campaign over samples that lie outside every development and calibration subset (`evaluation_instances/`), and compares them with our campaign solver on the same instances and machine. Elapsed times are compared with the published time of each instance's group.

```bash
python hardware_experiments/smoke_pt_campaign.py            # pre-flight on this machine: sample, binaries, one short PT run per problem
python hardware_experiments/run_pt_campaign.py --dry-run    # plan of the PT control of this machine
python hardware_experiments/pt_reference/parse_pt_logs.py   # results/pt_runs.csv, results/pt_summary.csv
python hardware_experiments/hardware_control.py             # results/hardware_control*.csv
```

## Group-level comparison with the published values

```bash
python hardware_experiments/group_tests.py                  # results/published_groups/group_values.csv, group_tests.csv, group_tests.md
python hardware_experiments/significance_tests.py           # results/significance/ours/
```

## Instance-level comparison with the archived reference runs

The published tables give group values. The run records released by the reference studies allow a comparison by instance, which separates our development subsets from the rest of each benchmark.

```bash
python hardware_experiments/archived_by_instance.py          # results/archived_by_instance/
python hardware_experiments/archived_by_instance.py --check  # recomputes and compares with the stored files
python hardware_experiments/archived_pt_schedules.py --check # re-evaluates the archived PT schedules of RCPMS-II
```
