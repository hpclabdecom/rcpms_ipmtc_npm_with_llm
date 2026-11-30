# Solvers with stopping criteria (not used in the paper)

**These versions were not used in the paper.** Every campaign of the paper gives each run its full budget, fixed in advance: the PT group times for RCPMS and IPMTC, and the fixed group allowances for SSP-NPM-II. The versions in this folder are for new instances, which have no budget known in advance. They add two stopping criteria to the solvers developed with the Anthropic models:

| problem | method | solver called |
|---|---|---|
| RCPMS, makespan | BS-EO, BS-EO+CEM | `rcpms/bseo_par.solve_parallel` |
| IPMTC, makespan | PR-EO v2 | `ipmtc/ipmtc_pool.solve_pool` |
| SSP-NPM, makespan or total flow time | PX-EO | `npm/heuristic solver/pxeo6.run_parallel` |

The exact SSP-NPM method is not included: it already stops when it proves optimality.

## Criteria

* **Target.** The run stops as soon as the shared incumbent reaches the target. The default target is a lower bound of the instance (`bounds.py`), so a run that stops for this reason holds an optimal schedule. `--target` also accepts a number, such as a best known value, or `none`.
* **Stagnation.** The run stops after `--stall` seconds, or `--stall-frac` of the budget, without improvement. The count starts at the first value the workers publish, never while the workers are still starting. This is the same kind of criterion as the early stop of the PT (`--STOP_PTL`).
* **Time.** The budget runs out (`--budget`), as in the campaigns.

With `--target none` and no stall option, a run follows the campaign protocol.

## How the solvers are stopped

The campaign solvers run unchanged. `triggers.py` replaces `time.time()` and `time.perf_counter()` in every process of the run. When a criterion is met, it moves the clock past every deadline, so each loop ends at its own budget check. The solver then returns, verifies and reports its best schedule, as after a full budget.

`triggers.py` observes the values that the workers publish to the shared dictionary of each solver. For PR-EO v2 it also observes the solution that each worker offers to the shared pool after every round, because PR-EO v2 publishes only improvements on its seed solutions. The returned value is re-evaluated with the evaluator of each problem (`rcpms_core.evaluate`, `ipmtc_core.machine_cost`, `fable_eval.evaluate`). It works with the fork start method (Linux) and the spawn start method (Windows).

The replacement clock costs about 0.3 µs per call, against 0.06 µs for the original. On RCPMS-II instance 100, with two workers and 15 s, the evaluations per run varied more between repetitions than between runs with and without the replacement.

## Output

One JSON record per run (`--output`; a summary is printed):

| field | content |
|---|---|
| `value`, `schedule` | re-evaluated objective value and schedule |
| `stop_reason` | `target`, `stagnation` or `time` |
| `stop_seconds` | time at which the criterion was met (null for `time`) |
| `wall_seconds` | time at which the solver returned |
| `time_to_best_seconds` | time at which the returned value was first published; the return time if the value came from the final polish of the solver (`best_published_during_search` false) |
| `lower_bound`, `target`, `optimal_certified` | bound of the instance, target used, and whether the value equals the bound |
| `trajectory` | improvements as (seconds, value) |
| `used_in_paper` | always false |

Times are seconds from the call of the solver. The bound is computed before that call (`bound_seconds`).

## Lower bounds

| problem | bound | best value of the paper's campaigns = bound |
|---|---|---|
| RCPMS | L_struct = min(C0, L1) of the paper | 74 of the 180 RCPMS-II instances |
| IPMTC | processing-time bound (`ipmtc_core.processing_lower_bound`) | 0 of 1,440 |
| SSP-NPM, TFT | optimum without tool switches (linear assignment of jobs to machine positions) | 0 of the SSP-NPM-I optima and of the 480 SSP-NPM-II instances |
| SSP-NPM, makespan | largest per-job minimum processing time and the average of these minima per machine | 0 |

`check_bounds.py` compares the bounds with the best values in `results/`: no bound exceeds a recorded value. For IPMTC and SSP-NPM, these bounds never equal the best values, so the default target does not end those runs. A target given as a number, or the stagnation criterion, does.

## Commands

From the repository root:

```bash
python opus5x_fable5x/early_stop/check_bounds.py

python opus5x_fable5x/early_stop/solve_with_triggers.py rcpms calmels_pt_brkga_git/PT-FMS/RCPMS/instance/RCPMSII/RCPMS_Instance_1_m=3_n=50_t=4 --budget 30 --workers 2
python opus5x_fable5x/early_stop/solve_with_triggers.py rcpms calmels_pt_brkga_git/PT-FMS/RCPMS/instance/RCPMSII/RCPMS_Instance_6_m=3_n=50_t=5 --method cem --budget 40 --workers 2 --stall 3
python opus5x_fable5x/early_stop/solve_with_triggers.py ipmtc calmels_pt_brkga_git/PT-FMS/IPMTC/instance/ipmtc-ii/50jobs/instanceLarge222_m=4_n=50_l=40_c=30_s=2.PMTC --budget 60 --workers 2 --stall-frac 0.1
python opus5x_fable5x/early_stop/solve_with_triggers.py npm "calmels_pt_brkga_git/ILS_SSP-NPM/Heuristics/instances/SSP-NPM-II/ins161_m=4_j=40_t=60_sw=l_dens=s_var=1.csv" --obj fmax --budget 30 --workers 2 --target 70
```

On a two-core machine, these four runs ended by target (instance 1 reaches its bound, 530, in 0.1 s), by stagnation, by stagnation, and by target. The seed of run `r` follows the campaign rule: master seed mod 100000 + r, with master 20260801 for RCPMS and IPMTC and 20260910 for SSP-NPM. At least two workers are required, because the criteria observe the incumbent that the workers share.

## Files

| file | content |
|---|---|
| `solve_with_triggers.py` | command line: bound, criteria, solver call, re-evaluation, JSON record |
| `triggers.py` | replacement clock, observation of the shared incumbent, stagnation monitor, summary of the run |
| `bounds.py` | lower bounds of the three problems |
| `check_bounds.py` | check of the bounds against the campaign records |
