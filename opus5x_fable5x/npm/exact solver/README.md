# SSP-NPM: exact method

Developed with Claude Opus 5 and Claude Fable 5.1 from the instruction in `prompts/prompts npm EN.md`.

**Problem.** Job sequencing and tool switching on non-identical parallel machines (Calmels, 2022): each machine has its own magazine capacity, processing times and tool-insertion time; tools are loaded by KTNS. Objectives: makespan (`fmax`), total flow time (`tft`) and tool switches (`ts`). Benchmarks: SSP-NPM-I, 160 instances (`calmels_pt_brkga_git/ILS_SSP-NPM/Heuristics/instances/SSP-NPM-I`), and the 140 instances of Calmels (2022a) with two and three machines (`calmels_pt_brkga_git/MIP_SSP-NPM_instances`).

**Method.** With private magazines, the optimal cost of a machine depends only on the set of jobs assigned to it. The search is a branch-and-bound over assignments of jobs to machines (jobs in decreasing order of tool count) whose leaves are evaluated by exact single-machine solvers, memoized by (machine, job set). Partial assignments are bounded by order-invariant relaxations: distinct tools minus capacity, the spanning-tree bound of Crama et al., the minimum-union positional bound and, for TFT, a linear assignment bound. The tree is split at a fixed depth into prefixes solved by parallel processes from a common upper bound. An instance is proved when every prefix closes and every leaf optimum is proved.

## Files

| file | content |
|---|---|
| `exato16.py` | the exact method of the paper (prefix decomposition, incremental bounds, multiprocess driver) |
| `particao_exata.py` | base branch-and-bound and bounds used by `exato16.py` |
| `npmx.c`, `npmx.py` | compiled kernel (KTNS, costs, exact single-machine solvers, insertion, local search) and its loader |
| `fable_eval.py` | independent pure-Python evaluator; every recorded schedule is re-evaluated with it |
| `paths.py` | instance, reference and result paths |
| `gera_ub_setI.py` | initial upper bounds for makespan and TFT: best of the ten PX-EO runs per instance (`results/npm/ssp-npm-set-i/heuristic_16w_minipc`) |
| `gera_ub_setI_ts.py`, `gera_ub_setI_ts_pxeo.py` | upper bounds for TS from the proved schedules and from PX-EO runs under TS |
| `gera_tabela_setI.py` | tables of the SSP-NPM-I study |
| `mede_invariancia.py` | equality with the cumulative union bound in proved and heuristic schedules |
| `ablation_exact.py` | ablation of bounds and memoization on 16 instances |
| `campanha_exata_calmels2022a.py` | campaign on the 140 instances of Calmels (2022a) |
| `CAMPANHA_EXATA_FINAL.bat`, `CAMPANHA_EXATA_TS.bat`, `CAMPANHA_EXATA_CALMELS2022A.bat` | the campaigns of the paper as single commands (Windows; the Python lines inside run on any system) |
| `reference/` | upper-bound files and the published BRKGA+VND group times of SSP-NPM-I |

## Commands

```bash
pip install numpy scipy
cd "opus5x_fable5x/npm/exact solver"
python npmx.py                       # builds the kernel and runs its self-test

# short run: two instances, 2 processes, 20 s
python exato16.py --obj fmax --ids 1,2 --time 20 --workers 2 --kernel-time 2 --ub-file reference/setI_ub_fmax_heur.json --tag smoke

# campaigns of the paper (mini-PC, 16 processes, 3,600 s per instance, 30 s per machine search)
python exato16.py --obj fmax --ids todas --time 3600 --workers 16 --kernel-time 30 --ub-file reference/setI_ub_fmax_heur.json --tag final
python exato16.py --obj tft  --ids todas --time 3600 --workers 16 --kernel-time 30 --ub-file reference/setI_ub_tft_heur.json --tag final
python exato16.py --obj ts   --ids todas --time 3600 --workers 16 --kernel-time 30 --ub-file reference/setI_ub_ts_pxeo.json --tag final
python campanha_exata_calmels2022a.py --plan          # then without --plan to run, --report to summarize

python gera_tabela_setI.py --tag final --json         # tables of the SSP-NPM-I study
python mede_invariancia.py --fonte exato              # union-bound equality in the proved schedules
python ablation_exact.py --report                                     # summarize the stored 300-second file; runs nothing
python ablation_exact.py --report --out ../../../results/npm/ssp-npm-set-i/ablation_exact/ablation_exact_3600.csv
python ablation_exact.py --obj fmax,ts --arms full,no-memo,no-bound --time 300          # the stored configuration: runs only what is missing
python ablation_exact.py --obj tft --arms full,no-memo,weak-bound,no-bound --time 300
python ablation_exact.py --out ../../../results/smoke/ablation_new.csv --time 60 --ids 1,2 --obj tft   # a new configuration goes to a new file
```

Output: `results/npm/ssp-npm-set-i/full_16w_minipc/w16_3600/setI_<obj>_final.jsonl` (one line per instance: value, status `OPT` or `TIMEOUT`, nodes, seconds, upper bound and its origin, schedule, and the three objectives of the schedule) with `protocol_setI_exato_<obj>_final.json`; `results/npm/calmels2022a/full_16w_minipc/w16_3600/` for the 140 instances; `results/npm/ssp-npm-set-i/ablation_exact/` for the ablation.

## Checking a schedule

`fable_eval.evaluate(parse(instance_file), sequence)` returns `fmax`, `tft` and `ts` of a schedule (one job list per machine) with pure-Python KTNS, independently of the kernel.
