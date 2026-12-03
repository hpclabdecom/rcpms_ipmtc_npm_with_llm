# Comparison with the values published in the reference studies, by group

The PT study (Almeida et al., 2025) publishes, for each group (m, n, l) of RCPMS-II (Table 8) and IPMTC-II (Table 5),
S* (mean of the per-instance best values), mu (mean of all runs) and the mean time per run, for PT and BRKGA. The
group comparisons of the paper with PT use these published values, with the group as the unit of analysis; nothing in
this folder is read from the authors' run logs. The additional comparison by instance with the archived runs is in
`results/archived_by_instance`.

| file | content |
|---|---|
| `pt_rcpms_ii.csv` | Table 8 of the PT study: m, n, l, BRKGA S* and mu, PT S*, mu and seconds (36 groups) |
| `pt_ipmtc_ii.csv` | Table 5 of the PT study: m, n, l, BRKGA S*, mu and seconds, PT S*, mu and seconds (24 groups) |
| `brkga_npm.csv` | Tables 5 and 6 of Soares and Carvalho (2024): per group, the reference values (ARV), S* of BRKGA_Cmax and BRKGA_TFT for both objectives (integers) and their mean seconds; the study publishes no mean over runs |
| `ours_<problem>_<solver>.csv` | cache of our runs per instance (stem, the ten run values), written from the campaign JSONs (IPMTC: from `results/ipmtc/opus5/full_44w_xeon/runs_index.csv`, verified values) |
| `group_values.csv` | our S* and mu per group and solver, next to the published PT and BRKGA values |
| `group_tests.csv`, `group_tests.md` | per solver and statistic: mean relative difference over groups with its 95 % bootstrap interval (10,000 resamples of groups), median, groups lower/equal/higher (two decimals, as published), two-sided Wilcoxon signed-rank, exact sign and sign-flip permutation p-values, and counts against BRKGA |

Every value of the two published tables was checked against the text of the PT study. Regenerate:
`python hardware_experiments/group_tests.py`.

Allowances. The RCPMS allowances (`opus5x_fable5x/rcpms/reference/pt_budgets_rcpms_ii.csv`) were computed from the
PT logs; they equal the published group times in 34 of 36 groups and differ by at most 0.14 % in (7,200,11) and
(10,200,11). The IPMTC allowances (`opus5x_fable5x/ipmtc/reference/pt_budgets_ipmtc_ii.csv`) were computed from the PT
logs within capacity classes; their mean over each group equals the published group time within 0.2 %.

Hardware control. The elapsed times of the PT re-run on our machines are compared with the published PT time of each
instance's group (columns `pt_seconds`), not with the run logs. `pt_here_ipmtc_xeon_trigger_runs.csv` holds the value and
elapsed time of the 1,440 runs of the early-stopped PT on the Xeon (`results/ipmtc/pt/evaluation_instances_xeon_trigger`),
parsed with `hardware_experiments/pt_reference/pt_common.parse_log`. The hardware table of the paper is computed by `hardware_experiments/hardware_control.py`.
