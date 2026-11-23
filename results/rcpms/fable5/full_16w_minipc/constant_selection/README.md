# Constant sweep on our calibration sample (record of the a-priori constants)

Output of `select_constants.py` (working project `source/select_constants.py`, run on 6–7 Aug 2026; repository copy in `hardware_experiments/calibration_sensitivity/`) for BS-EO (`bseo`) and BS-EO+CEM (`cem`): one-factor-at-a-time sweep of six constants around the incumbent (12 alternative levels), 18 instances (all of `calibration_instances/rcpms/ours`), 2 runs, 25 % of the PT-matched budget, seed 20260805; a level is adopted only if the mean per-instance relative improvement exceeds the population standard deviation of those differences. **Nothing was adopted** (`"changed": {}`), so the campaigns in this folder ran with the a-priori constants and no `--params-file`. Best alternative: `tau` 1.05, +0.035 % (σ 0.13 %) for BS-EO and −0.001 % for BS-EO+CEM; 13 of the 18 instances return the same makespan in all 13 configurations. The sweeps took 4.5 and 4.6 h for the alternative levels.

| file | content |
|---|---|
| `bseo_sweep.csv` | one row per alternative level: `constant, level, mean, incumbent_mean, improvement_pct, paired_sigma_pct, decision, seconds` |
| `bseo_cache.jsonl` | the cached objective of every evaluation (`key` = method, configuration, instance, run, budget scale; `value`) |
| `bseo-selected.args`, `bseo-selected.json` | the selected configuration (= incumbent) as driver flags and as JSON (`incumbent`, `selected`, `changed`) |
| `cem_sweep.csv` | one row per alternative level: `constant, level, mean, incumbent_mean, improvement_pct, paired_sigma_pct, decision, seconds` |
| `cem_cache.jsonl` | the cached objective of every evaluation (`key` = method, configuration, instance, run, budget scale; `value`) |
| `cem-selected.args`, `cem-selected.json` | the selected configuration (= incumbent) as driver flags and as JSON (`incumbent`, `selected`, `changed`) |

Copied unchanged from the working project (`results/constant_selection/`). The caches hold every (configuration, instance, run) value (468 = 13 × 18 × 2 per method); copying a cache to a new folder and running `select_constants.py --method <m> --sample ours --out <folder>` reproduces the CSV (all columns except `seconds`), `.args` and `selected.json` exactly without running the solver (checked). The machine and walker count of the sweep were not recorded.
