# Comparison with the archived reference runs, by instance

The reference studies released their run records: the PT logs of repository FMS (`calmels_pt_brkga_git/PT-FMS`, commit
`4aa5e57d`, ten runs per instance) and the workbook of the BRKGA+VND repository (`calmels_pt_brkga_git/ssp-npm`, commit
`1a52f73c`, ten runs per instance and objective). The group comparisons of the paper use the values printed in the
published tables (`results/published_groups`). The files here pair our campaign records with the archived runs on the
instance name and separate our development subsets from the rest of each benchmark.

| file | content |
|---|---|
| `paired_summary.csv` | per solver and instance subset: number of instances, mean relative difference 100 (ours - reference) / reference of the per-instance best and of the per-instance mean of ten runs, and instances with a lower, equal and higher best value. Subsets: all instances with ten reference runs, our development subset, the instances outside it, the instances outside it and outside the PT authors' calibration subset, and all instances with the available reference runs (two RCPMS-II and ten IPMTC-II instances have fewer than ten PT runs) |
| `groups.csv` | per solver and benchmark group (m, n, l): instances, development instances, S* of our solver and of the reference on all instances and on those outside development, and the two relative differences; over the instances with ten reference runs, the mean paired difference of the per-instance best values (all and outside development) and the instances with a lower, equal and higher best value |
| `group_means.csv` | per solver: mean of the group differences with and without the development instances, the largest group shifts in both directions, and the groups in which our S* is lower |
| `development_redraws.csv` | per solver: mean paired difference inside development minus the mean outside it (percentage points), the mean and the 2.5 % and 97.5 % quantiles of the same contrast over 10,000 redraws of the development subset, and the two-sided randomization probability |
| `printed_vs_archived.csv` | per benchmark group: the reference S* printed in the published tables and the mean of the archived per-instance best values rounded half up to the printed precision; they agree in 36 of 36 RCPMS-II groups, 21 of 24 IPMTC-II groups, six of six SSP-NPM-II groups for makespan and five of six for TFT |
| `run_variation.csv` | variation across the ten runs of each instance for our solvers (all instances, and the instances with ten archived reference runs) and for the archived PT and BRKGA+VND runs: mean coefficient of variation (sample standard deviation over the instance mean), mean-to-best and worst-to-best differences, instances with a constant value, the mean standard deviation and its ratio to the mean value (the statistic printed in the BRKGA+VND article: 2.67, 0.35 % for makespan and 272.47, 1.14 % for TFT; the workbook gives 2.68, 0.36 % and 272.47, 1.14 %) |
| `rcpms_certificates.csv` | per RCPMS-II instance: the workload-and-setup bound and the structural bound (`results/rcpms/fable5/full_16w_minipc/structural_certificates_180.csv`), the best archived PT makespan and the best campaign makespan, and whether each makespan attains each bound |
| `rcpms_pt_schedules.csv` | one row per archived PT log of RCPMS-II (1,798 logs of the ten run series): instance, series, logged makespan, makespan recomputed from the logged machine sequences with `opus5x_fable5x/rcpms/rcpms_core.evaluate`, job-coverage flag and agreement flag (`hardware_experiments/archived_pt_schedules.py`) |
| `rcpms_pt_schedules_summary.csv` | logs, logs with full job coverage, logs whose recomputed makespan equals the logged value (1,798 of 1,798), and instances whose best archived schedule attains each bound (54 and 70) |
| `rcpms_certificate_counts.csv` | instances certified by each bound with the archived PT schedules (54 and 70) and with the campaign schedules (58 and 74) |

Redraws follow the rule that drew each subset: `calibration_instances/make_training_split.py` with seeds 20261203 to
20271202 for RCPMS-II and IPMTC-II (stratified by job count and time band), and two instances per cell of the factorial
design for SSP-NPM-II (`random.Random(20261202)`). The script first checks that the rule returns the stored subsets.

Sources: `results/published_groups/ours_<problem>_<solver>.csv` (our runs per instance),
`opus5x_fable5x/{rcpms,ipmtc}/reference/pt_reference_*_ii.csv` and `opus5x_fable5x/npm/reference/brkga_por_instancia.csv`
(archived reference per instance), and the manifests in `calibration_instances/`.

```bash
python hardware_experiments/archived_by_instance.py            # writes the eight files
python hardware_experiments/archived_by_instance.py --check    # recomputes and compares with the stored files
python hardware_experiments/archived_pt_schedules.py --check   # re-evaluates the 1,798 archived PT schedules
```
