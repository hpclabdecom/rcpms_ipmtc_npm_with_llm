# Third-party repositories (not redistributed here)

The instance sets, the published runs of the reference method and its sources belong to their authors and are read from clones of the authors' public repositories placed in this folder. Everything in this folder except this file is ignored by git.

```bash
python setup_external.py            # from the repository root: clones what is missing at the commits below, arranges, checks; GO / NO-GO
python setup_external.py --check    # checks only
```

| folder | origin | version used | what this repository reads from it |
|---|---|---|---|
| `calmels_pt_git/PT-FMS/` | <https://github.com/ALBA-CODES/FMS> — the repository of the Parallel Tempering (PT) study of Almeida, Lima and Carvalho (2025): C++ sources, instances and result logs of the PT for RCPMS, IPMTC and SSP | branch `main`, commit `4aa5e57d12bd3d3a045111e45015115994cc3b50` | **RCPMS-II instances** `RCPMS/instance/RCPMSII` (180) and the ten published PT runs `RCPMS/result/exec_1..10`; **IPMTC-II instances** (1,440; `IPMTC/instance/{50,100,200}jobs`, addressed here as `IPMTC/instance/ipmtc-ii/...`) and the published PT runs `IPMTC/result/exec_*`; the PT sources `RCPMS/source` and `IPMTC/source`, compiled unchanged by `hardware_experiments/pt_reference/build_pt.py` |
| `calmels_pt_git/ILS_SSP-NPM/` | <https://github.com/TerhiS/ILS_SSP-NPM> — Calmels (2022), *An iterated local search procedure for the job sequencing and tool switching problem with non-identical parallel machines* (R implementation of the ILS, GAMS MILP and its results) | branch `master`, commit `b1a9f7b58c214e53ba7c4ee9fb89b70d830521c5` | the SSP-NPM-I (160) and SSP-NPM-II (480) instances in `Heuristics/instances/`, and the MILP results `Math_Model/results/results_math_{fmax,tft,ts}.csv` (reference of the Set-I exact study) |

What `setup_external.py` does besides cloning: it copies `IPMTC/instance/{50,100,200}jobs` to `IPMTC/instance/ipmtc-ii/` inside the clone (the scripts of this repository address the IPMTC-II set by that path) and deletes the macOS metadata file `.DS_Store` from `RCPMS/instance/RCPMSII` (the scripts take every file of that folder as an instance). No instance, result or source file is changed. It then compares every instance set with its fingerprint (SHA-256 over the sorted file names and the contents with line ends normalised, first 16 hex digits):

| set | files | fingerprint |
|---|---:|---|
| RCPMS-II | 180 | `72be5eeca621d880` |
| IPMTC-II | 1,440 | `c5376a690974fb84` |
| SSP-NPM-I | 160 | `5441670809764704` |
| SSP-NPM-II | 480 | `ace350064fc923ea` |

The scripts resolve these paths from the repository root (`paths.py` / `ROOT` in each solver folder), so the folder names above must be kept. The wall-clock allowances of the RCPMS and IPMTC campaigns are read from the `Elapsed time was:` lines of the published PT logs (`opus5x_fable5x/<problem>/<problem>_pt_reference_ii.py` regenerates `reference/pt_budgets_*.csv` and `reference/pt_reference_*.csv` from the clone).

## Data taken from other public repositories and kept here in extracted form

| file here | origin | version used |
|---|---|---|
| `results/npm/brkga_published_runs.csv` (and its per-instance summary `opus5x_fable5x/npm/reference/brkga_por_instancia.csv`) | `Detailed Results.xlsx` of <https://github.com/larback/ssp-npm>, the repository released with Soares and Carvalho (2024), *Biased random-key genetic algorithm for the job sequencing and tool switching problem with non-identical parallel machines* (sheets `Cmax_small`, `Cmax_big`, `TFT_small`, `TFT_big`) | branch `main`, commit `1a52f73c978731db2371e094ff327004f7845f19` |

## Licences

The FMS repository ships no licence file; its sources carry a copyright notice (`Copyright 2021 André Luis`, `*/source/main*.cpp`). The evaluation code of the same authors kept in `validator_PT/` carries a GNU General Public License v2-or-later header. Calmels' repository has no licence file or licence statement (its README only notes that the MILP needs a CPLEX licence); its instances and results are used as published research data, with attribution to Calmels (2022). Redistribution terms remain those of the original authors, which is why the repositories are referenced and not copied.
