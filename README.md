# rcpms_ipmtc_npm_with_llm

Implementation artifacts of a study in which large language models were used as a tool to design solvers for three NP-hard scheduling problems of flexible manufacturing systems: RCPMS (identical parallel machines with shared moulds), IPMTC (identical parallel machines with tool magazines) and SSP-NPM (job sequencing and tool switching on non-identical parallel machines). The repository holds the solvers, the campaign drivers, the prompts given to the models, the reference data extracted from the literature and one record per run of every campaign, so that each reported number can be traced to a file and recomputed. The researchers supplied the briefs, the reference material and the development subsets, and performed configuration, campaigns and validation.

## Problems, solvers, LLMs

| problem | benchmark | solver | LLM | folder | results |
|---|---|---|---|---|---|
| RCPMS — identical machines, single-copy shared moulds, setup on mould change; min makespan | RCPMS-II, 180 inst. (PT study) | BS-EO, BS-EO+CEM | Fable 5 | `opus5x_fable5x/rcpms` | `results/rcpms/fable5/full_16w_minipc` (1800 + 1800 runs) |
| RCPMS (LLM panel) | idem | CE-BCF / PA+VND / GRASP-PT/AC | GPT-5.5 / Gemini 3.1 / Opus 4.6 | `gpt5_5_rcpms`, `gemini3_1_rcpms`, `opus4_6_rcpms` (driver `rcpms_panel`) | `results/rcpms/{gpt5_5,gemini3_1,opus4_6}` (1800 runs each) |
| IPMTC — identical machines, private tool magazines, KTNS loading; min makespan | IPMTC-II, 1440 inst. (PT study) | PR-EO v2 | Opus 5 | `opus5x_fable5x/ipmtc` | `results/ipmtc/opus5/full_44w_xeon` (24 groups, 14,400 runs) |
| SSP-NPM Set-I — non-identical machines, machine-dependent switching; makespan, total flow time, switches | 160 inst. (Calmels, 2022) | exact branch-and-bound, 3,600 s × 16 processes | Opus 5 / Fable 5 | `opus5x_fable5x/npm/exact solver` | `results/npm/ssp-npm-set-i/full_16w_minipc/w16_3600` |
| SSP-NPM Set-II — makespan, total flow time | 480 inst. (Calmels, 2022) | PX-EO (`pxeo6`) | Fable 5 / Opus 5 | `opus5x_fable5x/npm/heuristic solver` | `results/npm/ssp-npm-set-ii/full_16w_minipc` (4800 runs per objective); ablation of the mode selector in `ablation_modes` |
| SSP-NPM Set-I, heuristic at the time of the reference method | 160 inst. | PX-EO with the BRKGA+VND time as allowance (1.4 to 19 s) | — | `opus5x_fable5x/npm/heuristic solver/campanha_brkga_minipc.py` | `results/npm/ssp-npm-set-i/brkga_time_16w_minipc`: proved optimum reached on 157 of 160 instances (makespan) and 144 of 144 (total flow time) |
| Calibration sensitivity | development samples against the other 90 % | every method | — | `hardware_experiments/calibration_sensitivity` | `results/sensitivity_development_vs_heldout.csv`: no method does better on the instances it was developed on |
| Significance tests | full benchmarks, instances as the unit | every method against the published runs of its reference method | — | `hardware_experiments/significance_tests.py` | `results/significance/published` |
| Hardware experiment: PT of the authors on the machine of each campaign | evaluation samples 18 / 144 (`evaluation_instances/`, held out from both calibration samples) | PT | — | `hardware_experiments/` | RCPMS on the mini-PC: `results/rcpms/pt`, `results/hardware_tables.md` |

Reference methods: the Parallel Tempering (PT) of Almeida, Lima and Carvalho (2025) for RCPMS and IPMTC, through its published runs and its sources; BRKGA+VND (Soares and Carvalho, 2024) for SSP-NPM, through its published runs; Calmels' MILP for the SSP-NPM exact study. The literature is listed in `papers_thesis/README.md`.

## Protocol

* Budget = wall clock. RCPMS and IPMTC: each run gets the mean elapsed time of the ten published PT runs of the same instance stratum (extracted from the PT logs in `calmels_pt_git/PT-FMS`); the reference method is not re-run in the campaigns (only in the hardware experiment). SSP-NPM: a fixed allowance per group, recorded in every run and below the BRKGA+VND time in every group.
* 10 independent runs per instance, seed of run `r` derived from a fixed master seed; run-major order, so any prefix is a balanced experiment.
* 10 % rule: a method may inspect 10 % of an instance set before its campaign (`calibration_instances/`); the sample is not removed from the reported results. The three RCPMS competitors are calibrated by irace on it; our methods receive no automatic configuration.
* Every schedule is re-decoded by an independent evaluator (literal ports of the PT authors' C++ evaluators for RCPMS/IPMTC, `validator_PT/`; pure-Python KTNS for SSP-NPM) before it is written.
* One problem, one machine: RCPMS and SSP-NPM on the mini-PC (Ryzen 7 5700, 16 threads, 16 walkers); IPMTC on the Xeon E5-2696 v4 (22 cores / 44 threads, 44 walkers). The PT ran on a dual-socket Xeon, 2 × 10 cores, 2.2 GHz.
* Every campaign writes one JSON per (instance, run) as it finishes plus a protocol manifest with source hashes; re-running resumes. `CODE_PROVENANCE.md` maps the hashes in the manifests (the sources that ran, with comments) to the files here (comments and docstrings removed, paths re-pointed; algorithms unchanged).

## Map

```
calmels_pt_git/      copies of the third-party repositories (PT authors': instances, published runs, sources; Calmels': instances, MILP results; BRKGA authors': sources and detailed results), with origin and commit in its README
setup_external.py    checks calmels_pt_git/ against the fingerprints of the instance sets (GO / NO-GO per problem) and can fetch a missing folder again
validator_PT/        the PT authors' C++ evaluators (GPL v2+) and our harness2 wrapper (sources only; build with g++)
calibration_instances/   the 10 % calibration samples: ours (RCPMS, IPMTC, SSP-NPM) and the PT authors' (RCPMS, IPMTC); sampling scripts with --check
evaluation_instances/    the held-out 10 % samples of the hardware experiment (drawn outside both calibration samples); make_evaluation_split.py --check
prompts/             the prompts given to the LLMs (Portuguese originals + English translations)
papers_thesis/       the literature, as a list
rcpms_panel/         the single campaign driver of the RCPMS panel + campaign_common.py
gpt5_5_rcpms/ gemini3_1_rcpms/ opus4_6_rcpms/   the three competitor solvers: code/, irace/, irace-output/, scripts_irace/
opus5x_fable5x/rcpms | ipmtc | npm/{exact solver, heuristic solver, reference}
hardware_experiments/   PT of the authors re-run on the machine of each campaign (pt_reference/, smoke_pt_campaign.py, analyze_hardware.py); significance tests; sensitivity to the calibration sample (calibration_sensitivity/)
results/<problem>/<llm>/<campaign>/   one JSON per run + protocol; README at every level with state and counts
results/rcpms/pt/evaluation_instances_<machine>/   logs of the PT re-run on the campaign machine (hardware experiment)
results/smoke/       scratch (git-ignored)
```

## Getting started (seconds each; Python ≥ 3.10, `pip install numpy scipy`, a C compiler or `pip install ziglang`)

```bash
python setup_external.py --check                             # optional: verifies the third-party material in calmels_pt_git/; ends with GO for the three problems
cd opus5x_fable5x/rcpms  && python test_rcpms_partition.py && python rcpms_final_campaign.py --select smoke --runs 1 --workers 2 --scale 0.5 --limit 1 --sizes 50 --out ../../results/smoke/rcpms_smoke
cd ../ipmtc              && python ipmtc_ckernel.py && python test_ipmtc.py && python ipmtc_final_campaign.py --select smoke --runs 1 --workers 2 --scale 0.02 --limit 2 --sizes 50 --out ../../results/smoke/ipmtc_smoke
cd "../npm/exact solver" && python npmx.py && python exato16.py --obj fmax --ids 1,2 --time 20 --workers 2 --kernel-time 2 --ub-file reference/setI_ub_fmax_heur.json --tag smoke
cd "../heuristic solver" && python campanha_final.py --obj fmax --motor pxeo6 --tag smoke --time 5 --workers 2 --forcar-workers --limite 1
cd ../../../rcpms_panel  && python panel_campaign.py --method cebcf --select smoke --runs 1 --workers 2 --budget-scale 0.3 --dry-run   # plan only; without --dry-run the panel smoke is 21 instances x 0.3 budget, ~12 min per method
cd ../calibration_instances && python make_training_split.py --check && python make_training_split_npm.py --check && python install_pt_samples.py --check
cd ../evaluation_instances && python make_evaluation_split.py --check
cd ../hardware_experiments/calibration_sensitivity && python select_constants.py --method bseo --sample pt --smoke --workers 2
```

irace smoke (needs R): from a competitor project root, `Rscript scripts_irace/install-irace.R` once, then `IRACE_RCPMS_OUT_DIR=../results/smoke/irace_<project> IRACE_RCPMS_TIME_LIMIT=3 IRACE_RCPMS_RECOVER=0 Rscript scripts_irace/run-irace.R` (the output-dir variable keeps the reported calibration in `irace-output/` untouched; on Linux set `targetRunner = "scripts_irace/target-runner.sh"` in the scenario; see each project's README).

Validating a schedule with the authors' evaluators: build `validator_PT/harness2` (`g++`, see `validator_PT/README.md`) and run `harness2 rcpms|ipmtc <instance> <three-line solution>`; the `EVAL` printed must equal the JSON's `makespan`.

## Hardware experiment

* The PT of the authors (`calmels_pt_git/PT-FMS`, published configuration, sources unchanged) re-run on the machine of each of our campaigns — RCPMS on the mini-PC, IPMTC on the Xeon — over the evaluation samples (`evaluation_instances/`, 10 % stratified, held out from both calibration samples), 10 runs per instance. It gives the PT's objective distribution on the same machine, instances and nominal budgets as our solver, so that comparison no longer depends on the hardware difference; the reference version performs the full `PTL` exchanges in every run (`--STOP_PTL` equal to `--PTL`), and the early stop of the PT sources is kept as a second series.
* Pre-flight on each machine: `python hardware_experiments/pt_reference/build_pt.py`, then `python hardware_experiments/smoke_pt_campaign.py` (sample check, binaries, one short PT with log validation, plan, GO / NO-GO). Campaign: `python hardware_experiments/run_pt_campaign.py`.
* Analysis: `parse_pt_logs.py`, `analyze_hardware.py` → `results/hardware_summary.csv`, then `hardware_tables.py` → `results/hardware_tables.md`. RCPMS on the mini-PC, reference version (full `PTL`): the PT took 1.24 of its published time (10.6 h against 9.0 h) and returned the published best value on 15 of 18 instances (0/15/3 lower/equal/higher; +0.039 %), and BS-EO is lower than the PT on the same machine in 5 instances, equal in 13 (−0.121 % in best values, −0.344 % in means); with the early stop of the PT sources the PT finished in 0.17 of the published time with means +0.30 % above the published ones (1/14/3).
* Details, caveats and commands per machine: `hardware_experiments/README.md`.

Each solver folder README gives the algorithm, the role of every file, the parameters and their origin, the full-campaign commands, where results are written and how to validate a schedule with the authors' validator.
