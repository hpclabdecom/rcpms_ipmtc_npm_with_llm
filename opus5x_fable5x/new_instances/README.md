# Running the solvers on new instances (not used in the paper)

**Nothing in this folder was used in the paper.** The campaigns of the paper gave each instance the budget of its configuration group, fixed in advance. This folder applies the same rule to instances outside the benchmarks, for the solvers developed with the Anthropic models:

| problem | method | solver called (unchanged) |
|---|---|---|
| RCPMS, makespan | BS-EO, BS-EO+CEM | `rcpms/bseo_par.solve_parallel` |
| IPMTC, makespan | PR-EO v2 | `ipmtc/ipmtc_pool.solve_pool` |
| SSP-NPM, makespan or total flow time | PX-EO | `npm/heuristic solver/pxeo6.run_parallel` |

The script reads the configuration from the instance file, so an instance of any size is accepted. For a benchmark configuration, the time is the budget of its group in the campaigns. For any other configuration, the time is the prediction of a model fitted on those budgets. Every time is capped at 3600 s. The solver runs with that fixed time, and the returned schedule is re-evaluated.

## Time model

`fit_time_model.py` fits ln(group time) = b0 + Σ b_i ln(x_i) on the budgets of the campaigns:

| problem | configuration x | time per group | groups | range of the groups |
|---|---|---|---|---|
| RCPMS | jobs n, machines m, molds l | PT group time (mean of the per-instance PT times) | 36 | n 50–200, m 3–10, l 4–17 |
| IPMTC | jobs n, machines m, tools l, capacity C | PT group time | 45 | n 50–200, m 3–10, l 30–40, C 10–30 |
| SSP-NPM, makespan / TFT | machines m, jobs j, tools t | PX-EO group allowance (SSP-NPM-I and SSP-NPM-II) | 14 per objective | m 2–6, j 10–120, t 10–120 |

Fitted models, t in seconds:

* RCPMS: t = e^−4.794 · n^1.403 · m^2.234 · l^−0.625
* IPMTC: t = e^−2.659 · n^1.437 · m^−0.023 · l^0.556 · C^−0.090
* SSP-NPM, makespan: t = e^0.609 · m^0.879 · j^1.150 · t^−0.286
* SSP-NPM, TFT: t = e^−2.737 · m^1.093 · j^1.259 · t^0.207

The fit is checked by leaving one group out at a time and predicting its time from the other groups:

| problem | R² over groups | relative error, left-out group: median / max | relative error, its instances: median / p90 |
|---|---|---|---|
| RCPMS | 0.982 | 0.12 / 0.76 | 0.15 / 0.51 |
| IPMTC | 0.984 | 0.09 / 0.29 | 0.09 / 0.24 |
| SSP-NPM, makespan | 0.959 | 0.25 / 0.48 | — |
| SSP-NPM, TFT | 0.988 | 0.24 / 0.36 | — |

The SSP-NPM allowances are one value per group, so there are no per-instance times to compare with. The allowances do not depend on the tool density of the instances, as in the campaigns.

`time_tables/` holds the statistics of every group: the number of instances, mean, median, standard deviation, quartiles and coefficient of variation of the per-instance PT times (RCPMS, IPMTC), and the allowance (SSP-NPM). `time_model.json` holds the coefficients, the ranges, the errors and the time of every group.

A configuration outside the range of the groups is an extrapolation, and the record says so. The times belong to the machines of the campaigns: the mini-PC (AMD Ryzen 7 5700, 16 workers) for RCPMS and SSP-NPM, and the Xeon E5-2696 v4 (44 workers) for IPMTC. With fewer workers, the same time gives less search.

## Lower bound

Each record also gives a lower bound of the instance (`bounds.py`) and whether the value reaches it, in which case the schedule is optimal. The bounds are L_struct for RCPMS, the processing-time bound for IPMTC, and for SSP-NPM the optimum without tool switches (TFT) or the per-job minimum processing times (makespan). `check_bounds.py` compares them with every campaign record in `results/`. No bound exceeds a recorded value, and the bound equals the best value in 74 of the 180 RCPMS-II instances. For IPMTC and SSP-NPM, the bound never equals the best value.

## Commands

From the repository root:

```bash
python opus5x_fable5x/new_instances/fit_time_model.py --check      # model and tables agree with the repository data
python opus5x_fable5x/new_instances/check_bounds.py

python opus5x_fable5x/new_instances/time_estimate.py rcpms <instance>
python opus5x_fable5x/new_instances/solve_new_instance.py rcpms <instance> --output run.json
python opus5x_fable5x/new_instances/solve_new_instance.py rcpms <instance> --method cem --output run.json
python opus5x_fable5x/new_instances/solve_new_instance.py ipmtc <instance.PMTC> --output run.json
python opus5x_fable5x/new_instances/solve_new_instance.py npm <instance.csv> --obj fmax --output run.json
```

* `--workers` sets the cooperative workers; the default is every core.
* `--run` sets the run number. The seed follows the campaign rule: master seed mod 100000 + run, with master 20260801 for RCPMS and IPMTC and 20260910 for SSP-NPM.
* `--seconds` replaces the estimate, still capped at 3600 s.

The instance formats are those of the benchmarks: the PT formats for RCPMS and IPMTC, and the SSP-NPM CSV format of Calmels.

## Output

| field | content |
|---|---|
| `value`, `schedule` | re-evaluated objective value and schedule |
| `seconds`, `seconds_source` | time given to the solver, and whether it came from a benchmark group, the model (possibly extrapolated) or `--seconds` |
| `time_estimate` | configuration, estimate, uncapped estimate, cap flag, reference machine and validation errors of the model |
| `lower_bound`, `optimal_certified` | bound of the instance, and whether the value equals it |
| `wall_seconds`, `workers`, `run`, `seed` | run data |
| `used_in_paper` | always false |

## Files

| file | content |
|---|---|
| `solve_new_instance.py` | command line: time estimate, solver call, re-evaluation, bound, JSON record |
| `time_estimate.py` | configuration of an instance and its time |
| `fit_time_model.py` | group statistics and fit of the time model |
| `time_model.json`, `time_tables/` | fitted model and group statistics |
| `bounds.py`, `check_bounds.py` | lower bounds and their check against the campaign records |
