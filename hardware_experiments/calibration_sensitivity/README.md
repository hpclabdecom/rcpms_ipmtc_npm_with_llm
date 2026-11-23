# Calibration sensitivity: did our 10 % development samples favour our methods?

Every method fixed its configuration on 10 % of the benchmark, following the reference study (PT), whose authors tuned with irace on 10 % samples of their own. Our samples are stratified (`calibration_instances/<problem>/ours`: 18 of 180 RCPMS-II, 144 of 1440 IPMTC-II, 48 of 480 SSP-NPM-II); the PT authors' are uniform draws (`calibration_instances/<problem>/pt`, RCPMS and IPMTC, files verified by SHA-256 against the authors' lists); the two overlap in 2 and 15 instances.

## Development instances against the rest of the benchmark (no new runs)

`development_vs_heldout.py` splits the per-instance tables of `significance_tests.py` (`results/significance/published/<problem>_<objective>_<method>_vs_<reference>-published.csv`) into the instances of the method's development sample and the other 90 %, and compares on the two groups the relative difference to the published runs of the reference method (PT for RCPMS and IPMTC, BRKGA+VND for SSP-NPM-II): means, their difference with a 95 % bootstrap confidence interval (10 000 resamples of each group), a two-sided Mann–Whitney p-value and the counts lower / equal / higher in best values. A method tuned to its sample would show a larger advantage on it. Output: `results/sensitivity_development_vs_heldout.csv` (one row per method, objective and statistic) and the table below (best values; negative = method better than the reference).

| problem | method | development: mean Δ % (n) | held-out: mean Δ % (n) | difference [95 % CI] | MW p |
|---|---|---|---|---|---|
| RCPMS-II | BS-EO | −0.030 (18) | −0.052 (162) | +0.021 [−0.024, +0.064] | 0.59 |
| RCPMS-II | BS-EO+CEM | −0.024 (18) | −0.055 (162) | +0.032 [−0.007, +0.071] | 0.77 |
| IPMTC-II | PR-EO v2 | −1.644 (144) | −1.816 (1296) | +0.171 [−0.088, +0.417] | 0.49 |
| SSP-NPM-II, makespan | PX-EO | −3.080 (48) | −2.955 (432) | −0.125 [−1.624, +1.228] | 0.94 |
| SSP-NPM-II, TFT | PX-EO | −3.926 (48) | −3.782 (432) | −0.144 [−1.374, +0.997] | 0.71 |

On RCPMS and IPMTC the advantage over the PT is smaller on the development instances than on the held-out ones (in means of runs the RCPMS difference is +0.19 % and +0.20 %, intervals above zero: the held-out instances are where BS-EO gains most); on SSP-NPM the advantage over BRKGA+VND is larger on the development instances by 0.1 %, well inside the interval. No method does better on the instances it was developed on.

## The constants of the methods

BS-EO, BS-EO+CEM and PR-EO v2 carry only design constants, fixed a priori and checked on our samples by the one-factor sweep of `select_constants.py` (`results/rcpms/fable5/full_16w_minipc/constant_selection`, `results/ipmtc/opus5/full_44w_xeon/constant_selection`: nothing adopted). PX-EO also reads five quantities from its development sample (four regime thresholds and `ALPHA0`; `opus5x_fable5x/npm/heuristic solver/README.md`).

## Files

| file | role |
|---|---|
| `development_vs_heldout.py` | the comparison above (reads the significance tables; 20 s) |
| `select_constants.py` | the one-factor sweep that checked the a-priori constants of BS-EO, BS-EO+CEM and PR-EO v2 (`--method`, `--sample ours\|pt`, `--smoke`, `--report`, `--dry-run`); IPMTC uses 18 of the 144 chosen by the fixed rule `ipmtc_sample` (cells of job size × δ band, at most two per cell, tight-magazine family first) |

```bash
cd hardware_experiments/calibration_sensitivity
python development_vs_heldout.py                               # table and results/sensitivity_development_vs_heldout.csv
python select_constants.py --report                            # adopted levels of the recorded sweeps (none)
```
