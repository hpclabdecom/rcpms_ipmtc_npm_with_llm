# rcpms_ipmtc_npm_with_llm

Companion repository for the manuscript *Scheduling parallel machines with shared molds and tool magazines: structural properties, optimality certificates and cooperative search from LLM-assisted algorithm design*. It contains the solvers, the prompts given to the language models, the benchmark instances and development subsets, the third-party programs used as references, the campaign records, and the scripts that produce the tables of the paper.

The repository archive supplied for peer review contains the code, data, and reproduction guide. Start with [REPRODUCE.md](REPRODUCE.md) to locate the records and scripts for a result.

## Problems, methods and folders

| problem | benchmark | method (paper name) | developed with | folder |
|---|---|---|---|---|
| RCPMS: identical machines, single-copy shared molds, setup on mold change; makespan | RCPMS-II, 180 instances | BS-EO, BS-EO+CEM; structural bound and certificates | Claude Fable 5 | `opus5x_fable5x/rcpms` |
| RCPMS, panel of models | RCPMS-II | CE-BCF, PA+VND, GRASP-PT/AC | GPT-5.5, Gemini 3.1, Claude Opus 4.6 | `gpt5_5_rcpms`, `gemini3_1_rcpms`, `opus4_6_rcpms`; driver `rcpms_panel` |
| IPMTC: identical machines, private tool magazines; makespan | IPMTC-II, 1,440 instances | PR-EO v2 | Claude Opus 5 | `opus5x_fable5x/ipmtc` |
| SSP-NPM: non-identical machines and magazines; makespan, total flow time (TFT), tool switches (TS) | SSP-NPM-I, 160 instances; Calmels (2022a), 140 instances | exact branch-and-bound over assignments | Claude Opus 5, Claude Fable 5.1 | `opus5x_fable5x/npm/exact solver` |
| SSP-NPM | SSP-NPM-II, 480 instances | PX-EO (engine `pxeo6`) | Claude Opus 5, Claude Fable 5.1 | `opus5x_fable5x/npm/heuristic solver` |

## Repository map

```
prompts/                    prompts given to the models (Portuguese originals and English translations)
provenance/                 dated development records: the technical review of 6 August 2026 and its response
papers_thesis/              list of the papers and thesis given to the models
calmels_pt_brkga_git/       third-party code and instances: PT (Almeida et al.), Calmels' SSP-NPM, BRKGA+VND (Soares and Carvalho)
validator_PT/               the PT authors' C++ evaluators and the harness2 wrapper that re-evaluates any schedule
calibration_instances/      development subsets (ours) and calibration subsets (PT authors'), with manifests and checks
evaluation_instances/       evaluation samples of the hardware control (outside both calibration subsets)
opus5x_fable5x/             our solvers: rcpms/, ipmtc/, npm/{exact solver, heuristic solver, heuristic solver treinoPT, reference}
                            new_instances/: the same solvers on new instances, with a time set by the instance configuration (not used in the paper)
gpt5_5_rcpms/ gemini3_1_rcpms/ opus4_6_rcpms/   the three panel solvers with their irace configuration
rcpms_panel/                common campaign driver of the RCPMS panel
hardware_experiments/       reference methods re-run on our machines, group tests, significance tests, calibration sensitivity
results/                    one JSON record per run, protocol manifests, aggregated tables (README in every folder)
CODE_PROVENANCE.md          hashes of the campaign sources recorded in the protocol manifests
```

Every folder listed above has a README with its content, the commands and the outputs.

## Requirements

* Python 3.10 or newer. `numpy` and `scipy` for the SSP-NPM exact method and the TFT bounds (`pip install numpy scipy`); all other scripts use the standard library.
* A C compiler for the two compiled kernels (`gcc`, `clang`, or `pip install ziglang`); they are built automatically on first use.
* `g++` to build the PT evaluators (`validator_PT/`) and, for the hardware control, the PT and BRKGA+VND programs.
* R with the `irace` package only to repeat the calibration of the three panel solvers.

## Quick check (minutes, any machine)

```bash
python opus5x_fable5x/rcpms/test_rcpms_partition.py
python opus5x_fable5x/ipmtc/test_ipmtc.py
python opus5x_fable5x/ipmtc/ipmtc_ckernel.py
cd calibration_instances && python make_training_split.py --check && python make_training_split_npm.py --check && python install_pt_samples.py --check && cd ..
cd evaluation_instances && python make_evaluation_split.py --check && cd ..
```

Short runs of every solver are listed in `REPRODUCE.md`, together with the command behind each table of the paper.

To run BS-EO, BS-EO+CEM, PR-EO v2 or PX-EO on instances outside the benchmarks, `opus5x_fable5x/new_instances/` reads the configuration of the instance and gives the solver the budget of its benchmark group or, for other configurations, the time predicted by a model fitted on those budgets, capped at 3600 s. These runs were not used in the paper.

## Protocol in brief

* Ten independent runs per instance; the seed of run `r` is derived from a fixed master seed; runs are executed in run-major order.
* Wall-clock allowances: RCPMS and IPMTC use the PT group times, computed from the PT execution logs released by its authors; SSP-NPM-II uses fixed group allowances; the exact SSP-NPM method has 3,600 s per instance.
* Development subsets: 10 % of each benchmark (18 RCPMS-II, 144 IPMTC-II, 48 SSP-NPM-II instances); development instances remain in the evaluations.
* Every returned schedule is re-evaluated by an independent evaluator (the PT authors' evaluators for RCPMS and IPMTC, a pure-Python KTNS evaluator for SSP-NPM) before it is recorded.
* RCPMS and SSP-NPM ran on a mini-PC (AMD Ryzen 7 5700, 16 threads, 16 workers); IPMTC on a Xeon E5-2696 v4 (44 threads, 44 workers).
* Comparisons with the reference studies use the values published in their papers, by group (`results/published_groups`). An additional comparison by instance uses the run records released by those studies and separates our development subsets from the rest of each benchmark (`results/archived_by_instance`).

## Licences

The third-party material in `calmels_pt_brkga_git/` and `validator_PT/` keeps the terms of its authors (see the README of each folder).
