# Third-party repositories (not redistributed here)

The instance sets and the reference data of the benchmarks belong to their authors and are read from clones of the authors' public repositories placed in this folder. Nothing in those repositories is modified. Everything in this folder except this file is ignored by git.

| folder to create | origin | version used | what this repository reads from it |
|---|---|---|---|
| `calmels_pt_git/ILS_SSP-NPM/` | <https://github.com/TerhiS/ILS_SSP-NPM> — Calmels (2022), *An iterated local search procedure for the job sequencing and tool switching problem with non-identical parallel machines* (R implementation of the ILS, GAMS MILP and its results) | branch `master`, commit `b1a9f7b58c214e53ba7c4ee9fb89b70d830521c5` (5 October 2021); the instance files are also identified by the fingerprints below | the SSP-NPM-I (160) and SSP-NPM-II (480) instances in `Heuristics/instances/`, and the MILP results `Math_Model/results/results_math_{fmax,tft,ts}.csv` (reference of the Set-I exact study) |

```bash
git clone https://github.com/TerhiS/ILS_SSP-NPM calmels_pt_git/ILS_SSP-NPM     # from the repository root
git -C calmels_pt_git/ILS_SSP-NPM checkout b1a9f7b58c214e53ba7c4ee9fb89b70d830521c5
python "opus5x_fable5x/npm/heuristic solver/campanha_brkga_minipc.py" --plan   # checks the two instance folders (count and fingerprint)
```

Fingerprints of the instance folders (SHA-256 over the sorted file names and the contents with line ends normalised, first 16 hex digits; `campanha_brkga_minipc.fingerprint`): `SSP-NPM-I` `5441670809764704`, `SSP-NPM-II` `ace350064fc923ea`.

The scripts resolve these paths from the repository root (`paths.py` in each solver folder), so the folder names above must be kept.

## Data taken from other public repositories and kept here in extracted form

| file here | origin | version used |
|---|---|---|
| `results/npm/brkga_published_runs.csv` (and its per-instance summary `opus5x_fable5x/npm/reference/brkga_por_instancia.csv`) | `Detailed Results.xlsx` of <https://github.com/larback/ssp-npm>, the repository released with Soares and Carvalho (2024), *Biased random-key genetic algorithm for the job sequencing and tool switching problem with non-identical parallel machines* (sheets `Cmax_small`, `Cmax_big`, `TFT_small`, `TFT_big`) | branch `main`, commit `1a52f73c978731db2371e094ff327004f7845f19` |

Licences: Calmels' repository has no licence file or licence statement (its README only notes that the MILP needs a CPLEX licence); its instances and results are used as published research data, with attribution to Calmels (2022). Redistribution terms remain those of the original authors, which is why the repositories are referenced and not copied.
