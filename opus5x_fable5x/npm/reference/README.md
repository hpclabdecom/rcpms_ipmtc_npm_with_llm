# Shared SSP-NPM reference data

| file | content | used by |
|---|---|---|
| `brkga_por_instancia.csv` | BRKGA+VND (Soares and Carvalho, 2024) per instance and objective, SSP-NPM-I and SSP-NPM-II: best and mean of the ten published runs, number of runs and mean seconds (`brkga_best`, `brkga_media`, `brkga_runs`, `brkga_tempo`), built from `results/npm/brkga_published_runs.csv` (the detailed results of the authors' public repository) | `exact solver` (optional published upper bound, tables), `heuristic solver` aggregator, significance tests |
| `reference_calmels_setii.csv` | Calmels' ILS class means on SSP-NPM-II | `heuristic solver` aggregator |
| `sample_10pct.json`, `sample_10pct_setI.json` | the two 10 % samples as drawn (`seed`, `per_cell`, cells → instance names); the manifests in `calibration_instances/npm` are materialised from them | `paths.sample_names()`, `campanha_final.py --select amostra`, `calibration_instances/make_training_split_npm.py` |
| `sample_heldout_setII.json` | 48 SSP-NPM-II instances outside the development sample, two per cell (`seed`, `rule`, cells → instance names) | `campanha_final.py --select reservada`, `campanha_brkga_minipc.py` (PX-EO at the BRKGA+VND time) |

`paths.py` in each NPM solver folder points `NPM_DIR` here.
