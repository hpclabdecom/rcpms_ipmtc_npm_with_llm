# rcpms_ipmtc_npm_with_llm

Implementation artifacts of a study in which large language models were used as a tool to design solvers for three NP-hard scheduling problems of flexible manufacturing systems: RCPMS (identical parallel machines with shared moulds), IPMTC (identical parallel machines with tool magazines) and SSP-NPM (job sequencing and tool switching on non-identical parallel machines). The repository holds the solvers, the campaign drivers, the reference data extracted from the literature and one record per run of every campaign, so that each reported number can be traced to a file and recomputed. The researchers supplied the briefs, the reference material and the development subsets, and performed configuration, campaigns and validation.

## SSP-NPM

| study | benchmark | method | folder | results |
|---|---|---|---|---|
| exact | SSP-NPM-I, 160 instances (Calmels, 2022); makespan, total flow time, tool switches | parallel branch-and-bound, 3,600 s × 16 processes | `opus5x_fable5x/npm/exact solver` | `results/npm/ssp-npm-set-i/full_16w_minipc/w16_3600` |
| heuristic | SSP-NPM-II, 480 instances (Calmels, 2022); makespan, total flow time | PX-EO (`pxeo6`), 16 walkers, 10 runs | `opus5x_fable5x/npm/heuristic solver` | `results/npm/ssp-npm-set-ii/full_16w_minipc` |
| ablation of the mode selector | 48 instances of the development sample | every procedure the detector did not choose | `opus5x_fable5x/npm/heuristic solver/ablation_modes.py` | `results/npm/ssp-npm-set-ii/ablation_modes` |
| heuristic at the time of the reference method | SSP-NPM-I (160) and 48 held-out instances of SSP-NPM-II | PX-EO with the BRKGA+VND time as allowance | `opus5x_fable5x/npm/heuristic solver/campanha_brkga_minipc.py` | `results/npm/ssp-npm-set-{i,ii}/brkga_time_16w_minipc*` |

Reference method: BRKGA+VND (Soares and Carvalho, 2024), through its published runs (`results/npm/brkga_published_runs.csv`); Calmels' MILP for the exact study. Each folder has a README with the algorithm, the role of every file, the parameters and their origin, the commands and the state of the results.

## Protocol

* Wall-clock allowance per run, fixed before each campaign and recorded in every run record; 10 independent runs per instance, seed of run `u` derived from a fixed master seed; run-major order, so any prefix of a campaign is a balanced experiment.
* 10 % rule: a method may inspect a stratified 10 % sample of an instance set before its campaign (`opus5x_fable5x/npm/reference/sample_10pct*.json`); the sample is not removed from the reported results. No automatic configuration was used for the SSP-NPM methods.
* Every schedule is recomputed by an independent evaluator (`fable_eval.py`, pure-Python KTNS) before it is written; a run whose solver value disagrees with it is not recorded.
* One machine per problem: SSP-NPM ran on a mini-PC (Ryzen 7 5700, 8 cores / 16 threads, 16 walkers).
* Every campaign writes one JSON per (instance, run) as it finishes plus a protocol manifest with the hashes of the sources; running the same command again resumes.

## Map

```
calmels_pt_git/      where the third-party repositories are cloned (instances, reference results); only its README is versioned
opus5x_fable5x/npm/{exact solver, heuristic solver, reference}
results/npm/         one record per run + protocol manifests; README at every level with state and counts
results/smoke/       scratch (git-ignored)
```

## Getting started (Python ≥ 3.10, `pip install numpy scipy`, a C compiler or `pip install ziglang`)

```bash
git clone https://github.com/TerhiS/ILS_SSP-NPM calmels_pt_git/ILS_SSP-NPM     # instances and MILP results (calmels_pt_git/README.md)
cd "opus5x_fable5x/npm/exact solver" && python npmx.py && python exato16.py --obj fmax --ids 1,2 --time 20 --workers 2 --kernel-time 2 --ub-file reference/setI_ub_fmax_heur.json --tag smoke
cd "../heuristic solver" && python campanha_final.py --obj fmax --motor pxeo6 --tag smoke --time 5 --workers 2 --forcar-workers --limite 1
python campanha_brkga_minipc.py --plan
```
