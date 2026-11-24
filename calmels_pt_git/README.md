# Third-party repositories (copies; nothing here was written for this repository)

Copies of the public repositories whose instances, published runs and sources this repository reads, kept here so that every script runs right after the clone. They belong to their authors; the origin and the commit of each copy are below.

| folder | origin | commit | what this repository reads from it |
|---|---|---|---|
| `PT-FMS/` (`RCPMS/`, `IPMTC/`, `README.md`) | <https://github.com/ALBA-CODES/FMS> — the repository of the Parallel Tempering (PT) study of Almeida, Lima and Carvalho (2025): C++ sources, instances and result logs of the PT | `4aa5e57d12bd3d3a045111e45015115994cc3b50` (branch `main`) | **RCPMS-II instances** `RCPMS/instance/RCPMSII` (180) and the ten published PT runs `RCPMS/result/exec_1..10`; **IPMTC-II instances** `IPMTC/instance/ipmtc-ii/{50,100,200}jobs` (1,440) and the published PT runs `IPMTC/result/exec_*`; the PT sources `RCPMS/source` and `IPMTC/source`, compiled unchanged by `hardware_experiments/pt_reference/build_pt.py` |
| `ILS_SSP-NPM/` | <https://github.com/TerhiS/ILS_SSP-NPM> — Calmels (2022), *An iterated local search procedure for the job sequencing and tool switching problem with non-identical parallel machines* (R implementation of the ILS, GAMS MILP and its results) | `b1a9f7b58c214e53ba7c4ee9fb89b70d830521c5` (branch `master`) | the SSP-NPM-I (160) and SSP-NPM-II (480) instances in `Heuristics/instances/`, and the MILP results `Math_Model/results/results_math_{fmax,tft,ts}.csv` (reference of the Set-I exact study) |
| `ssp-npm/` | <https://github.com/larback/ssp-npm> — BRKGA+VND of Soares and Carvalho (2024), *Biased random-key genetic algorithm for the job sequencing and tool switching problem with non-identical parallel machines*: sources and detailed results | `1a52f73c978731db2371e094ff327004f7845f19` (branch `main`) | `Detailed Results.xlsx` (sheets `Cmax_small`, `Cmax_big`, `TFT_small`, `TFT_big`), from which `results/npm/brkga_published_runs.csv` and `opus5x_fable5x/npm/reference/brkga_por_instancia.csv` were extracted; the stopping rule in `samplecode.cpp` |
| `BRKGA-IPMTC/` | <https://github.com/larback/BRKGA-IPMTC> — BRKGA of Soares and Carvalho (2020), *Biased random-key genetic algorithm for scheduling identical parallel machines with tooling constraints* | `063bfea827e28d7382ca6dfd8c6c259032eb6092` (branch `master`) | kept for reference; no script reads it |

Differences from the origin, all in `PT-FMS/`: the IPMTC instance folders are grouped as `IPMTC/instance/ipmtc-i/{8,15,25}jobs` and `IPMTC/instance/ipmtc-ii/{50,100,200}jobs` (the origin has the six folders directly under `IPMTC/instance/`); the macOS metadata file `.DS_Store` of `RCPMS/instance/RCPMSII` and 21 result logs of 8- and 15-job IPMTC-I instances are absent; the folder `SSP` of the origin (single-machine problem) is not included. Every other file under `RCPMS/` and `IPMTC/` is identical to the commit above.

```bash
python setup_external.py --check    # from the repository root: GO / NO-GO per problem
```

`setup_external.py --check` compares every instance set with its fingerprint (SHA-256 over the sorted file names and the contents with line ends normalised, first 16 hex digits); without `--check` it also fetches `PT-FMS/` or `ILS_SSP-NPM/` again from the origin, at the commit above, if the folder is missing.

| set | files | fingerprint |
|---|---:|---|
| RCPMS-II | 180 | `72be5eeca621d880` |
| IPMTC-II | 1,440 | `c5376a690974fb84` |
| SSP-NPM-I | 160 | `5441670809764704` |
| SSP-NPM-II | 480 | `ace350064fc923ea` |

The scripts resolve these paths from the repository root (`paths.py` / `ROOT` in each solver folder), so the folder names must be kept. The wall-clock allowances of the RCPMS and IPMTC campaigns are read from the `Elapsed time was:` lines of the published PT logs (`opus5x_fable5x/<problem>/<problem>_pt_reference_ii.py` regenerates `reference/pt_budgets_*.csv` and `reference/pt_reference_*.csv` from `PT-FMS/`).

## Licences

The FMS repository ships no licence file; its sources carry a copyright notice (`Copyright 2021 André Luis`, `*/source/main*.cpp`). The evaluation code of the same authors kept in `validator_PT/` carries a GNU General Public License v2-or-later header. Calmels' repository has no licence file or licence statement (its README only notes that the MILP needs a CPLEX licence). The two BRKGA repositories are kept as released by their authors. The material is used as published research data and code, with attribution; redistribution terms remain those of the original authors.
