# SSP-NPM Set-II — PX-EO heuristic (`pxeo6`, Fable 5 / Opus 5)

## Problem

Job sequencing and tool switching on non-identical parallel machines (SSP-NPM): machine-dependent processing times, magazine capacities and tool-insertion times, KTNS loading per machine; objectives makespan (`fmax`) and total flow time (`tft`). Benchmark: SSP-NPM-II, 480 instances (`calmels_pt_git/ILS_SSP-NPM/Heuristics/instances/SSP-NPM-II`, 24 cells `(m, j, t, switch cost, density)` of 20). Reference values: BRKGA+VND per instance (`../reference/brkga_por_instancia.csv`), Calmels' ILS per class (`../reference/reference_calmels_setii.csv`).

## Algorithm

PX-EO (partition extremal optimisation) treats the assignment of jobs to machines as the search variable and sequences each machine exactly or near-exactly inside the evaluation (`npmx` kernel: KTNS, branch-and-bound on the switch count, local search). Machine costs are independent, so the cost of a move is the cost of the two machines it touches. `pxeo6.run_parallel` is the engine that ran the campaigns; it classifies the instance by two deterministic statistics measured on cheap solutions (`tight_ratio`: true cost / union bound, `sparse_ratio_tft`, `j·t`) and dispatches to one of four engines:

| mode | when (statistic ≤ threshold) | engine | idea |
|---|---|---|---|
| `tight` | `fmax`, `tight_ratio ≤ TIGHT_MAX_RATIO` | `pxeo2.tight_run` | the union bound `(|U(S)| − C_k)⁺` is exact: target-driven descent on the bound with an exact pair-of-machines neighbourhood (`pair_split`) |
| `hybrid` | `fmax`, `TIGHT_MAX_RATIO < tight_ratio ≤ HYBRID_MAX_RATIO` | `pxeo3_tt.tt_run` (via `pxeo3`) | descent on the true cost, candidates ordered by a corrected model (`ALPHA0` = extra switches per job) |
| `tftsparse` | `tft`, `sparse_ratio ≤ SPARSE_MAX_RATIO` and `j·t ≥ JT_MIN` | `pxeo6.sparse_tft_run` | prefix relaxation of the TFT (exact in the union-tight regime, no fitted weight) as surrogate, bursts of kicks on the surrogate, true evaluation of the survivors |
| `classic` | otherwise | `pxeo.Walker` | plain PX-EO: EO rank-power kicks (`TAU`), restarts after `STALL` rounds, cooperating walkers |

Every engine runs 16 cooperating walkers (processes) sharing an incumbent; every returned schedule is re-evaluated by `fable_eval.evaluate` before it is written.

## Files

| file | role |
|---|---|
| `pxeo.py` | base PX-EO: `Estado`, constructions (`construir_afinidade`, `construir_lpt`, `construir_concentrada`), `Walker`, `run_parallel`; `TAU`, `STALL`, `NODE_CAP` |
| `pxeo2.py` | regime detector `tight_ratio`, `decide_mode`; `tight` engine: `TS` (target state), `build_greedy`, `pair_split`, `descend_target`, `perturb`, `Sequencer`, `tight_run`; `TIGHT_MAX_RATIO`, `HYBRID_MAX_RATIO`, `PAIR_NODES`, `STALL_RESTART` |
| `pxeo3.py` | `hybrid` mode wrapper: `TSC` (corrected model), `Eval`, `tight2_run`, `decide_mode`, `run_parallel` (dispatches `tight` / `hybrid` / `classic`); `ALPHA0`, `HYBRID_FRAC`, `MOTOR = "tt"` |
| `pxeo3_tt.py` | `tt_run`: true-target hybrid engine (`CAND`, `CAND_SWAP`, `INTENS_EVERY`, `KICK_STALL`), `hybrid_worker` |
| `pxeo4.py` | TFT detector `sparse_ratio_tft`; positional-surrogate TFT engine (`PS`, `Seqr`, `descend_hat`, `kick_hat`, `move_cacho_tool`, `descend_true`, `sparse_tft_run`); `SPARSE_MAX_RATIO`, `JT_MIN`, `FRAC_SURR`, `RAJADA`, `TOL`, `N_REFINO`, profiles `PERFIS` |
| `pxeo6.py` | **the campaign engine**: `PR` (prefix-relaxation state), `sparse_tft_run`, `run_parallel` (dispatch described above), `decide_mode` |
| `npmx.c` / `npmx.py` | single-machine kernel (`Kernel.ktns`, `cost`, `ssp_exact`, `tft_exact`, `local_search`), compiled on first import |
| `fable_eval.py` | independent evaluator (`parse`, `ktns_insertions`, `evaluate`, `tft_exact`) |
| `paths.py` | repository-root discovery; instance and reference paths |
| `campaign_common.py` | atomic JSON writes, protocol manifest with source hashes, `bind_protocol` (refuses a mismatching protocol), `load_valid_json` |
| `campanha_setII.py` | group tables per class (`GRUPO_FMAX`, `GRUPO_TFT`: BRKGA+VND mean of best values, mean and seconds; wall-clock allowance of a PX-EO run), `classe`, `semente_run` (seed of run `u` = `master % 100000 + u`) |
| `campanha_final.py` | **the campaign driver**: `--obj`, `--motor`, `--set`, `--select {todas,amostra}`, `--tag`, `--time`, `--estado`, `--listar`, `--limite`; one JSON per (engine, instance, run), resumable. Note: `--listar` (and any run) freezes `protocol_px-eo6.json` in the output folder before listing; `--estado` does not |
| `gera_tabela_setII.py` | aggregator: re-evaluates every run, then per-class S*/μ against BRKGA+VND and Calmels and per-instance differences with bootstrap intervals; prints a text report (`--json` for JSON) |
| `campanha_brkga_minipc.py`, `CAMPANHA_BRKGA_MINIPC.bat` | PX-EO at the BRKGA+VND time on the mini-PC as one resumable command (plan, rehearsal, campaign, status, report); the `.bat` runs the rehearsal and, only if it ends with GO, the campaign; see the section below |

## Parameters and their origin

| constant | value | origin |
|---|---|---|
| `TIGHT_MAX_RATIO` (pxeo2) | 1.05 | measured separation on the 48-instance development sample (`calibration_instances/npm/ssp-npm-set-ii/ours`) |
| `HYBRID_MAX_RATIO` (pxeo2) | 1.40 | idem |
| `SPARSE_MAX_RATIO` (pxeo4) | 1.80 | idem |
| `JT_MIN` (pxeo4) | 6000 | idem |
| `ALPHA0` (pxeo3) | 0.45 | slope of the model error per job, measured on the 4 `hybrid` instances of the sample |
| `TAU`, `STALL`, `NODE_CAP` (pxeo) | 1.4, 40, 60000 | inherited from PR-EO (IPMTC), not tuned |
| `HYBRID_FRAC`, `FRAC_SURR`, `RAJADA`, `TOL`, `N_REFINO`, `PAIR_NODES`, `PAIR_NODES_DEEP`, `STALL_RESTART`, `CAND`, `CAND_SWAP`, `INTENS_EVERY`, `KICK_STALL`, profile `b` | see files | design values, fixed without search |

No iRACE. The same constants are used for Set-I and Set-II and for both objectives; the campaign manifest records `jt_min`, `sparse_max_ratio`, the seed rule and the budget source.

## How to run

```bash
pip install numpy scipy
cd "opus5x_fable5x/npm/heuristic solver"
python npmx.py                                  # compile + selftest
# smoke (seconds): 1 run, 5 s budget, 2 walkers, output in results/smoke/npm_ssp-npm-set-ii_smoke/
python campanha_final.py --obj fmax --motor pxeo6 --tag smoke --time 5 --workers 2 --forcar-workers --limite 1
python gera_tabela_setII.py --obj fmax --algo px-eo6 --dir ../../../results/smoke/npm_ssp-npm-set-ii_smoke/makespan --json

# full campaign (mini-PC, 16 walkers, 39 h per run of the 480 instances for fmax, 31 h for tft, 10 runs; complete)
python campanha_final.py --obj fmax --motor pxeo6       # -> results/npm/ssp-npm-set-ii/full_16w_minipc/makespan
python campanha_final.py --obj tft  --motor pxeo6       # -> results/npm/ssp-npm-set-ii/full_16w_minipc/tft
python campanha_final.py --obj fmax --motor pxeo6 --estado      # progress, budget overruns
python gera_tabela_setII.py --obj fmax --algo px-eo6             # report against BRKGA+VND and Calmels (--json for JSON); idem tft
```

Protocol: 480 instances × 10 runs × 2 objectives, one instance at a time with 16 walkers (the driver refuses another count unless `--forcar-workers`), wall-clock budget per run = the fixed allowance of the class (`campanha_setII.py`; the allowances are the class mean running times of an unpublished method of our group for the same problem, fixed before the campaign), master seed 20260910. Output: `results/npm/ssp-npm-set-ii/<campaign>/<makespan|tft>/px-eo6_<instance>_r<u>.json` + `protocol_px-eo6.json`, where `<campaign>` is `full_16w_minipc` unless `--tag` names another folder; a tag starting with `smoke` goes to `results/smoke/`. Re-running the same command resumes; truncated files are recomputed. Fields of a run JSON: `format`, `instance`, `run`, `objective`, `value`, `all` (`ts`, `tft`, `fmax`), `sequence`, `requested_budget`, `wall_seconds`, `overrun_pct`, `workers`, `seed`, `mode`, `evals`.

`--select amostra` restricts a run to the development sample (selection only). To only list the pending runs of any selection use `--listar` with a smoke tag (`--tag smoke_list`), because `--listar` freezes the protocol manifest in the output folder.

`--set I` runs the same engine on SSP-NPM-I (the measured start-up cost of the 16 processes is discounted from the allowance of every Set-I run, because the allowances are of a few seconds).

## Validating a schedule

`fable_eval.evaluate(parse(instance), sequence)` recomputes the three objectives from the machine sequences with pure-Python KTNS, independently of the compiled kernel; the driver aborts a run whose solver value disagrees with it.

## PX-EO at the BRKGA+VND time (`campanha_brkga_minipc.py`)

The campaigns above give PX-EO less time than BRKGA+VND (Soares and Carvalho, 2024) used: in total, the BRKGA+VND time is 9.8 times the allowance for makespan and 6.0 times for total flow time on SSP-NPM-II. This experiment gives PX-EO the BRKGA+VND time: the wall-clock allowance of each run is the mean time of BRKGA+VND on the group `(m, j, t)` of the instance, computed from the published runs (`results/npm/brkga_published_runs.csv`; Set-I groups in `../exact solver/reference/brkga_vnd_setI_groups.csv`, 1.4 to 19 s; Set-II groups in the third entry of the tables of `campanha_setII.py`, 188 to 3,661 s). Driver, engine and protocol are those of the campaigns (`campanha_final.py --orcamento-ref brkga`, 16 walkers, master seed 20260910, every schedule re-evaluated), so run `u` of an instance starts from the seed of run `u` of the campaign.

| item | instances | runs | allowance in total | output |
|---|---|---|---|---|
| SSP-NPM-I, makespan | 160 | 10 | 3.7 h | `results/npm/ssp-npm-set-i/brkga_time_16w_minipc/makespan` |
| SSP-NPM-I, total flow time | 160 | 10 | 2.7 h | `results/npm/ssp-npm-set-i/brkga_time_16w_minipc/tft` |
| SSP-NPM-II, held-out sample, makespan | 48 | one per round | 38.1 h per round | `results/npm/ssp-npm-set-ii/brkga_time_16w_minipc_heldout/makespan` |
| SSP-NPM-II, held-out sample, total flow time | 48 | one per round | 18.6 h per round | `results/npm/ssp-npm-set-ii/brkga_time_16w_minipc_heldout/tft` |

On SSP-NPM-I the question is whether the heuristic, within the BRKGA+VND time, reaches the values the exact solver proved (`results/npm/ssp-npm-set-i/full_16w_minipc/w16_3600`): the report counts, per group, the instances whose best run equals the proved optimum, the instances where the ten runs do, and the runs that do. The whole of SSP-NPM-II at this allowance is 381 h (makespan) plus 186 h (total flow time) per run of the 480 instances, so the experiment uses a sample: `../reference/sample_heldout_setII.json`, two instances per cell `(m, j, t, switch cost, density)` drawn with seed 20261123 from the instances outside the development sample (the constants of the method were fixed on the development sample; `campanha_brkga_minipc.draw_heldout` is the rule, and every command checks that the committed file is that draw). The sample runs in rounds: round `u` is run `u` of the 48 instances under makespan, then under total flow time, so the data are a complete design after every round; `--rounds` (default 3, at most 10) sets how many, and a larger value later extends the same folders. The report uses the complete rounds only and compares, per instance, with the ten published BRKGA+VND runs and with the campaign runs of the same instances and seeds.

```bash
python campanha_brkga_minipc.py --plan        # items, runs on disk, pending runs, hours of allowance; writes nothing
python campanha_brkga_minipc.py --rehearsal   # checks the inputs and the sample, compiles the kernel, makes one short run per item into results/smoke/, reports on them; ends with GO or NO-GO
python campanha_brkga_minipc.py               # the campaign: Set-I makespan, Set-I total flow time, then the rounds of Set-II
python campanha_brkga_minipc.py --status      # progress and the last lines of results/npm/brkga_time_campaign_minipc.log
python campanha_brkga_minipc.py --report      # tables printed; per-instance CSVs brkga_time_setI_<obj>.csv and brkga_time_setII_heldout_<obj>.csv next to the run folders
```

On Windows, double-clicking `CAMPANHA_BRKGA_MINIPC.bat` does the rehearsal and then the campaign. The campaign can be stopped and started again at any time: every item is one call of `campanha_final.py`, which skips the runs already on disk and recomputes truncated files; a failed call is retried up to five times; a second copy on the same machine is refused (lock file; `--no-lock` starts without it); the machine must have at least 16 hardware threads and nothing else running. Nothing has to be downloaded: the instances are in `calmels_pt_git/ILS_SSP-NPM`.

## Ablation of the mode selector (`ablation_modes.py`)

The detector (`pxeo6.decide_mode`) sends each instance to one procedure: `tight`, `hybrid` or `classic` for makespan, `tftsparse` or `classic` for TFT. `ablation_modes.py` runs, on the 48 instances of our development sample, every procedure the detector did not choose, with the campaign protocol (16 walkers, campaign group allowance, campaign seeds) and pairs each run with the campaign run of the same (instance, seed), which is the detector's choice. Output `results/npm/ssp-npm-set-ii/ablation_modes/<objective>/<mode>/`, report with per-instance and per-cell (detected → forced) paired differences, bootstrap intervals and sign tests.

```bash
python ablation_modes.py --preflight --obj both --runs 3     # 288 + 144 runs, 23.4 + 9.3 h of allowance on the mini-PC
python ablation_modes.py --roda --obj both --runs 3          # resumable; nothing else running
python ablation_modes.py --relatorio --obj both --runs 3     # -> ablation_modes_<obj>.csv, ablation_modes_<obj>_resumo.csv
python ablation_modes.py --resumo --obj both                 # summaries again from the per-instance CSVs, no solver import
```

Result (mini-PC, 288 + 144 runs, elapsed time at most 1.4% above the allowance). Mean over instances of the paired difference of the forced procedure from the detector's choice, in percent (positive: the forced procedure is worse), 95% bootstrap interval over instances, instances worse/equal/better:

| objective | detected → forced | instances | mean dif. (%) | 95% interval | worse/equal/better |
|---|---|---:|---:|---|---|
| makespan | tight → hybrid | 20 | −0.013 | [−0.069, +0.043] | 3/13/4 |
| makespan | tight → classic | 20 | +1.142 | [+0.516, +1.906] | 14/6/0 |
| makespan | hybrid → tight | 4 | +8.582 | [+7.165, +9.603] | 4/0/0 |
| makespan | hybrid → classic | 4 | +3.525 | [+2.210, +4.839] | 4/0/0 |
| makespan | classic → tight | 24 | +3.482 | [+1.747, +5.655] | 17/7/0 |
| makespan | classic → hybrid | 24 | +0.185 | [+0.042, +0.351] | 9/12/3 |
| makespan | `tight` fixed on the 48 | 48 | +2.456 | [+1.330, +3.760] | 21/27/0 |
| makespan | `hybrid` fixed on the 48 | 48 | +0.087 | [+0.008, +0.182] | 12/29/7 |
| makespan | `classic` fixed on the 48 | 48 | +0.769 | [+0.391, +1.221] | 18/30/0 |
| TFT | classic → tftsparse | 36 | +2.572 | [+1.760, +3.446] | 25/4/7 |
| TFT | tftsparse → classic | 12 | +1.905 | [+1.011, +2.890] | 11/0/1 |
| TFT | `tftsparse` fixed on the 48 | 48 | +1.929 | [+1.230, +2.663] | 25/16/7 |
| TFT | `classic` fixed on the 48 | 48 | +0.476 | [+0.174, +0.838] | 11/36/1 |

In the `fixed` rows the difference is zero on the instances where the procedure is the detector's choice. On this sample the detector follows density and size: makespan, dense → `classic` (24), sparse → `tight` (20) or, with 120 jobs, `hybrid` (4); TFT, sparse with j·t ≥ 6000 → `tftsparse` (12), the rest → `classic` (36). Reading: the choice between `tight` and `classic` matters (no instance improves when the other is forced), `hybrid` alone is within 0.09% of the detector for makespan, and for TFT each procedure loses about 2% on the other's instances; on the 12 sparse instances with j·t < 6000, which the size condition sends to `classic`, `tftsparse` is equal or up to 0.40% lower (−0.11% on average). The thresholds were fixed on these 48 instances, so this checks the selection where it was configured. The `*_resumo.csv` files carry the counts and the sign test per run (`pior/igual/melhor`, `p_sinal`) and per instance (`inst_*`, `p_sinal_inst`).
