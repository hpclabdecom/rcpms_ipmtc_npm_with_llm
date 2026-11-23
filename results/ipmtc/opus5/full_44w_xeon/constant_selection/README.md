# Constant sweep on our calibration sample (record of the a-priori constants)

Output of `select_constants.py` (working project `source/select_constants.py`, run on 6–7 Aug 2026; repository copy in `hardware_experiments/calibration_sensitivity/`) for PR-EO v2 (`preo2`): one-factor-at-a-time sweep of six constants around the incumbent (12 alternative levels), 18 instances (18 of the 144 of `calibration_instances/ipmtc/ours`, chosen by the fixed rule `ipmtc_sample`), 2 runs, 25 % of the PT-matched budget, seed 20260805; a level is adopted only if the mean per-instance relative improvement exceeds the population standard deviation of those differences. **Nothing was adopted** (`"changed": {}`), so the campaigns in this folder ran with the a-priori constants and no `--params-file`. Best alternative: `regret_noise` 0.20, +0.29 % with σ 0.87 % (9–7 instances); the median relative range across configurations is 0.93 %. The sweep took 11.1 h for the alternative levels. It is stored next to the Xeon campaign because it fixed that campaign's constants, not because it ran on the Xeon.

| file | content |
|---|---|
| `preo2_sweep.csv` | one row per alternative level: `constant, level, mean, incumbent_mean, improvement_pct, paired_sigma_pct, decision, seconds` |
| `preo2_cache.jsonl` | the cached objective of every evaluation (`key` = method, configuration, instance, run, budget scale; `value`) |
| `preo2-selected.args`, `preo2-selected.json` | the selected configuration (= incumbent) as driver flags and as JSON (`incumbent`, `selected`, `changed`) |

Copied unchanged from the working project (`results/constant_selection/`). The caches hold every (configuration, instance, run) value (468 = 13 × 18 × 2 per method); copying a cache to a new folder and running `select_constants.py --method <m> --sample ours --out <folder>` reproduces the CSV (all columns except `seconds`), `.args` and `selected.json` exactly without running the solver (checked). The machine and walker count of the sweep were not recorded.
