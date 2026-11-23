# SSP-NPM Set-I — exact solver (Opus 5 / Fable 5)

## Problem

Job sequencing and tool switching on non-identical parallel machines (SSP-NPM, Calmels 2022): each machine has its own magazine capacity, processing times and tool-insertion times; a job may be assigned to any machine whose magazine holds its tool set; tool loading on a machine follows the KTNS rule. Three objectives are solved separately: makespan (`fmax`), total flow time (`tft`) and number of tool switches (`ts`). Benchmark: SSP-NPM-I, 160 instances (`calmels_pt_git/ILS_SSP-NPM/Heuristics/instances/SSP-NPM-I`, eight `(m, j, t)` configurations of 20).

## Algorithm

The exact switch count of a machine depends only on the *set* of jobs assigned to it and on their order, and machine costs are independent, so the problem separates into an assignment of jobs to machines (outer branch-and-bound over partitions, jobs entered in decreasing `|R_j|`) and, per machine, a single-machine sequencing subproblem solved exactly by a compiled branch-and-bound (`npmx.c`: KTNS evaluation, tool-switch and TFT bounds of Tang–Denardo / Crama / Locatelli type). Partial partitions are pruned with per-machine bounds memoised by bit mask (minimum-union bound, Abel-type switch bound, assignment bound for TFT via a Hungarian relaxation), the incumbent is a feasible schedule exhibited by the heuristic (`reference/setI_ub_*.json`), and the tree is cut at a depth chosen so that surviving prefixes are distributed over `W` processes with a shared absolute deadline (`exato16.py`). A proof (`status OPT`) means no assignment has a leaf below the incumbent; the exhibited sequence is re-evaluated by an independent Python evaluator (`fable_eval.evaluate`) before being written.

## Files

| file | role |
|---|---|
| `particao_exata.py` | `Particao`: the partition search (`solve`, `_rec`), machine bounds (`lb_machine`, `lb_tft`, `lb_switch_abel`, `lb_tft_assign`, `bound`), exact single-machine optima via the kernel (`zstar`, `tftstar`), `leaf_cost` |
| `exato16.py` | `ParticaoRapida` (incremental assignment bound, memoised machine bounds, prefix cutting `resolve_prefixo`), `prefixos`, multiprocess driver `main` (`--obj`, `--ids`, `--time`, `--workers`, `--kernel-time`, `--ub-file`, `--tag`, `--relatorio`); writes one JSONL line per instance and a protocol manifest |
| `npmx.c` / `npmx.py` | single-machine kernel: `Kernel.ktns`, `Kernel.cost`, `Kernel.ssp_exact` (switch-minimal order), `Kernel.tft_exact`, `best_insertion`, `local_search`; `npmx.build()` compiles on first import (gcc / ziglang / MSVC), `python npmx.py` runs a selftest against `fable_eval` |
| `fable_eval.py` | independent evaluator: `parse`, `ktns_insertions`, `evaluate` (returns `ts`, `tft`, `fmax` of a schedule), `tft_exact` (DP), `load_ref` (Calmels' MILP results) |
| `paths.py` | repository-root discovery and all shared paths (instances, Calmels' `Math_Model/results`, `../reference`, the results folder) |
| `gera_ub_setI.py` | builds `reference/setI_ub_{fmax,tft}_heur.json` = best of the ten heuristic runs per instance, each re-evaluated (input: a Set-I heuristic campaign, not shipped) |
| `gera_ub_setI_ts.py` | `reference/setI_ub_ts_agendas.json`: `ts` bound from the proved makespan/TFT schedules (loose) |
| `gera_ub_setI_ts_pxeo.py` | `reference/setI_ub_ts_pxeo.json`: tight `ts` bound obtained by running PX-EO (`../heuristic solver`) on `ts`; the bound used by the final `ts` campaign |
| `gera_tabela_setI.py` | aggregator: reads the three final JSONL files and prints the aggregates of the Set-I study as JSON (counts of proved instances, agreement with the MILP and with BRKGA+VND, per-group values, protocol checks); `--tag final` is the default |
| `mede_invariancia.py` | measures the union-tight property on the proved schedules (`--fonte exato`), used by `gera_tabela_setI.py` |
| `CAMPANHA_EXATA_FINAL.bat` | the makespan and TFT campaigns (3600 s × 16 processes, kernel time 30 s, single bound source) |
| `CAMPANHA_EXATA_TS.bat` | the `ts` campaign, same protocol, with four pre-flight checks |
| `reference/` | the upper-bound files above |

## Parameters

No tuned parameter. Protocol constants (frozen in each `protocol_setI_exato_<obj>_final.json`): wall-clock limit 3600 s per instance, 16 processes, `kernel-time` 30 s (cap of one single-machine exact call), `por-processo` 20 subtrees, depth chosen automatically, bound source = the JSON named in `--ub-file`.

## How to run

```bash
pip install numpy scipy        # scipy gives the assignment bound for TFT
cd "opus5x_fable5x/npm/exact solver"
python npmx.py                                          # compiles the kernel, selftest 200/200
# smoke (seconds): two instances, 2 processes, output in results/smoke/npm_setI_exact
python exato16.py --obj fmax --ids 1,2 --time 20 --workers 2 --kernel-time 2 --ub-file reference/setI_ub_fmax_heur.json --tag smoke
python exato16.py --relatorio --obj fmax --tag smoke
# full campaigns (Windows batch; the python lines inside are portable)
CAMPANHA_EXATA_FINAL.bat        # fmax then tft, --tag final
CAMPANHA_EXATA_TS.bat           # ts, --tag final
python gera_tabela_setI.py --tag final --json           # aggregate (~50 s)
```

Results go to `results/npm/ssp-npm-set-i/full_16w_minipc/w16_3600/setI_<obj>_final.jsonl` (one line per instance: `instance`, `obj`, `ref`, `best`, `status`, `nodes`, `seconds`, `workers`, `depth`, `subtrees`, `ub`, `ub_origem`, `sequence`, `all`) with `protocol_setI_exato_<obj>_final.json`. A tag that starts with `smoke` is redirected to `results/smoke/npm_setI_exact/`. Re-running skips instances whose line has `status OPT`; `--time`, `--workers` and `--kernel-time` must not change between runs of the same tag (protocol mismatch is refused). State: fmax 160/160 proved, tft 144/160 (the 16 open ones are certified by `setI_ub_tft_abertas.json`), ts 160/160.

## Validating a schedule

`fable_eval.evaluate(parse(instance), sequence)` recomputes `ts`, `tft` and `fmax` with pure-Python KTNS, independently of the kernel; every written line has already passed it. The authors' validator (`validator_PT/mainSSP.cpp`, `harness2 ssp`) evaluates single-machine SSP sequences (switch count) for the classical benchmark format and is not applicable to the non-identical-machine instances; the Calmels reference values are in `calmels_pt_git/ILS_SSP-NPM/Math_Model/results/results_math_{fmax,tft,ts}.csv`.

## Ablation of the exact search (`ablation_exact.py`)

The branch-and-bound of `exato16.py` run in a single process, with the proven optimum + 1 as initial bound, on two instances per (m, j, t) group of SSP-NPM-I, with its mechanisms switched off one at a time: `full` (the campaign search), `no-memo` (per-machine optima and lower bounds recomputed at every node), `weak-bound` (no assignment bound and no Abel bound; TFT only, since makespan and TS use the workload/union bounds in every arm), `no-bound` (enumeration with the incumbent test at the leaves). Records nodes, leaves, seconds and whether the search finished within `--time`. Output `results/npm/ssp-npm-set-i/ablation_exact/ablation_exact.csv`; needs scipy for the TFT assignment bound of the `full` arm.

```bash
python ablation_exact.py --obj fmax,ts --arms full,no-memo,no-bound --time 300
python ablation_exact.py --obj tft --arms full,no-memo,weak-bound,no-bound --time 300
```
