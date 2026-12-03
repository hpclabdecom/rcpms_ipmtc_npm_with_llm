# SSP-NPM: PX-EO

Developed with Claude Opus 5 and Claude Fable 5.1 from the instruction in `prompts/prompts npm EN.md`. The campaign engine is `pxeo6.py`; `pxeo.py` to `pxeo4.py` are the layers it builds on.

**Problem.** As in `../exact solver/README.md`; objectives makespan (`fmax`) and total flow time (`tft`). Benchmark: SSP-NPM-II, 480 instances (`calmels_pt_brkga_git/ILS_SSP-NPM/Heuristics/instances/SSP-NPM-II`); the same engine also runs on SSP-NPM-I.

**Method.** PX-EO searches assignments of jobs to machines, guided by order-invariant relaxations of the machine costs, and evaluates explicit sequences with KTNS (compiled kernel) before accepting an incumbent. A construction-based detector measures the ratio between evaluated and relaxed costs and selects one procedure per instance and objective:

| procedure | selected when | module |
|---|---|---|
| set-guided (`tight`) | makespan, ratio up to `TIGHT_MAX_RATIO` = 1.05 | `pxeo2.py` |
| hybrid (`hybrid`) | makespan, ratio above 1.05 and up to `HYBRID_MAX_RATIO` = 1.40 | `pxeo3.py`, `pxeo3_tt.py` |
| prefix-guided (`tftsparse`) | TFT, n l at least `JT_MIN` = 6000 and insertion ratio up to `SPARSE_MAX_RATIO` = 1.80 | `pxeo4.py`, `pxeo6.py` |
| direct sequence search (`classic`) | otherwise | `pxeo.py` |

All procedures run 16 cooperating workers that share an incumbent, and every returned schedule is re-evaluated by `fable_eval.evaluate` before it is written.

## Files

| file | content |
|---|---|
| `pxeo.py` | direct sequence search: state, constructions, cooperative walker (`TAU` 1.4, `STALL` 40, `NODE_CAP` 60000) |
| `pxeo2.py` | detector and set-guided makespan search (`pair_split`, `PAIR_NODES` 4000, `PAIR_NODES_DEEP` 150000, `STALL_RESTART` 60) |
| `pxeo3.py`, `pxeo3_tt.py` | hybrid procedure: corrected ranking model (`ALPHA0` 0.45, `HYBRID_FRAC` 0.45) and descent on evaluated costs |
| `pxeo4.py` | TFT detector and prefix-guided search (`FRAC_SURR` 0.85, `RAJADA` 6, `TOL` 1.01, `N_REFINO` 300) |
| `pxeo6.py` | campaign engine: explicit-order relaxed state and dispatch to the selected procedure |
| `npmx.c`, `npmx.py`, `fable_eval.py`, `paths.py` | kernel, independent evaluator and paths (identical to `../exact solver`) |
| `detector_denominators.py` | numerator, denominator and value of the two construction ratios that select the procedure, for the 160 + 480 makespan cases and the 240 TFT cases with n l at least 6000; all 880 denominators are positive (`results/npm/detector_denominators.csv`) |
| `campaign_common.py` | atomic JSON records, resumption, protocol manifests |
| `campanha_setII.py` | SSP-NPM-II group data and the fixed group allowances |
| `campanha_final.py` | campaign driver |
| `gera_tabela_setII.py` | aggregation of the SSP-NPM-II campaign, re-evaluation of every run, union-bound equality |
| `campanha_brkga_minipc.py`, `CAMPANHA_BRKGA_MINIPC.bat` | PX-EO on SSP-NPM-I with the published BRKGA+VND group times as allowances |
| `ablation_modes.py` | ablation of the procedure selection on the 48 development instances |
| `ablation_size_guard.py`, `ABLATION_SIZE_GUARD_MINIPC.bat` | size guard of the TFT selector (`JT_MIN` 6000 against 0) on the 24 evaluation instances with n·l < 6000 |

The detector thresholds and `ALPHA0` were read from our 48-instance development subset (`calibration_instances/npm/ssp-npm-set-ii/ours`); the other constants are design values. The same constants serve both objectives and both instance sets.

## Commands

```bash
pip install numpy scipy
cd "opus5x_fable5x/npm/heuristic solver"
python npmx.py                       # builds the kernel and runs its self-test

# short run: 1 instance, 1 run, 2 workers, 5 s
python campanha_final.py --obj fmax --motor pxeo6 --tag smoke --time 5 --workers 2 --forcar-workers --limite 1

# campaigns of the paper (mini-PC, 16 workers, 480 instances, 10 runs, fixed group allowances)
python campanha_final.py --obj fmax --motor pxeo6
python campanha_final.py --obj tft  --motor pxeo6
python gera_tabela_setII.py --obj fmax --json
python gera_tabela_setII.py --obj tft --json

# SSP-NPM-I with the BRKGA+VND group times
python campanha_brkga_minipc.py --plan
python campanha_brkga_minipc.py --report

# ablation of the procedure selection
python ablation_modes.py --preflight --obj both --runs 3
python ablation_modes.py --relatorio --obj both --runs 3

# size guard of the TFT selector, out of sample (mini-PC, 144 runs, about 3 h 23 min)
python ablation_size_guard.py --preflight
python ablation_size_guard.py --run
python ablation_size_guard.py --report
```

Protocol: one instance at a time with 16 workers; allowance of a run = fixed allowance of its group (last column of `campanha_setII.GRUPO_FMAX` and `GRUPO_TFT`); seed of run u = 20260910 mod 100000 + u. Output: one JSON per (instance, run) with the schedule, its value and its re-evaluated objectives, plus `protocol_px-eo6.json`, in `results/npm/ssp-npm-set-ii/full_16w_minipc/{makespan,tft}`. `--set I` runs the engine on SSP-NPM-I; `--select amostra` restricts a run to the development subset.
