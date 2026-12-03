# SSP-NPM reference data shared by the solvers

| file | content | used by |
|---|---|---|
| `sample_10pct.json` | our SSP-NPM-II development subset: 48 instances, two per cell of the factorial design | `paths.sample_names()`, `campanha_final.py --select amostra`, `calibration_instances/make_training_split_npm.py` |
| `sample_10pct_setI.json` | the 16 SSP-NPM-I instances of the adaptation check, two per group | `calibration_instances/make_training_split_npm.py` |
| `sample_heldout_setII.json` | 48 SSP-NPM-II instances outside the development subset, two per cell | `campanha_final.py --select reservada` |
| `brkga_por_instancia.csv` | values of the BRKGA+VND repository per instance and objective (best, mean, runs, seconds), from `results/npm/brkga_published_runs.csv` | aggregation scripts (display only), `hardware_experiments/archived_by_instance.py` |
| `reference_calmels_setii.csv` | Calmels' ILS values on SSP-NPM-II | `gera_tabela_setII.py` |

The group comparisons of the paper use the values published in the BRKGA+VND paper (`results/published_groups/brkga_npm.csv`). The additional comparison by instance uses `brkga_por_instancia.csv` (`results/archived_by_instance`).
