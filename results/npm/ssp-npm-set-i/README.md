# SSP-NPM-I — exact solver and PX-EO at the BRKGA+VND time

`full_16w_minipc/w16_3600/` holds the final exact campaign (`opus5x_fable5x/npm/exact solver/exato16.py`, protocol: 3600 s wall clock per instance × 16 processes, kernel time 30 s, single upper-bound source, mini-PC); the folder name records the protocol (16 processes, 3600 s):

| file | objective | protocol hash | proved |
|---|---|---|---|
| `setI_fmax_final.jsonl` + `protocol_setI_exato_fmax_final.json` | makespan | `cdb5c99419f52500` | 160/160 |
| `setI_tft_final.jsonl` + `protocol_setI_exato_tft_final.json` | total flow time | `5e661ebff2cc8b11` | 144/160 (the 16 open ones, ins141–160 configuration 3/20/20, are certified feasible values in `setI_ub_tft_abertas.json`) |
| `setI_ts_final.jsonl` + `protocol_setI_exato_ts_final.json` | tool switches | `699b859e085230c3` | 160/160 |

One JSONL line per instance: `instance` (number), `obj`, `ref`, `best`, `status` (`OPT` / `TIMEOUT`), `nodes`, `seconds`, `workers`, `depth`, `subtrees`, `ub`, `ub_origem`, `sequence` (job lists per machine), `all` (`ts`, `tft`, `fmax` of the sequence). Upper bounds came from the best of ten heuristic runs (`setI_ub_{fmax,tft}_heur.json`) and, for `ts`, from PX-EO (`setI_ub_ts_pxeo.json`), all in `opus5x_fable5x/npm/exact solver/reference`. `setI_heur_tft_open.jsonl` (200 lines) holds ten heuristic runs on each of the 20 TFT instances of configuration 3/20/20 under a fixed wall-clock allowance per instance; it is read by the aggregator (the script that produced it is not shipped).

Regenerate the aggregates (JSON): `cd "opus5x_fable5x/npm/exact solver" && python gera_tabela_setI.py`; reproduce a proof: `python exato16.py --obj tft --ids 101 --time 3600 --workers 16 --kernel-time 30 --ub-file reference/setI_ub_tft_heur.json --tag final` (resumes: proved instances are skipped).

## PX-EO at the BRKGA+VND time

`brkga_time_16w_minipc/{makespan,tft}`: the heuristic (`pxeo6`, 16 walkers, campaign seeds) on the 160 instances, 10 runs, with the BRKGA+VND mean time of the group as wall-clock allowance (1.4 to 19 s; `opus5x_fable5x/npm/exact solver/reference/brkga_vnd_setI_groups.csv`; the measured start-up of the 16 processes is discounted, so the elapsed time including it is the BRKGA+VND time). 1,600 run JSONs + `protocol_px-eo6.json` per objective (hashes `b4e9eb1e08bff9ec` makespan, `f85b91a85fe71f71` total flow time; mini-PC, 24 Nov 2026, Python 3.14.5, Windows AMD64); `brkga_time_setI_<obj>.csv` per instance (best, mean, worst, runs at the exact value, BRKGA+VND best and mean, allowance, mean elapsed time).

| | makespan | total flow time |
|---|---|---|
| instances with a proved optimum | 160 | 144 |
| best of the ten runs equals the optimum | 157 | 144 |
| the ten runs equal the optimum | 155 | 144 |
| runs at the optimum | 1,565 of 1,600 | 1,440 of 1,440 |
| best lower / equal / higher than the BRKGA+VND best | 0 / 157 / 3 | 4 / 156 / 0 |

Makespan: instances 72, 73 and 149 return the optimum plus one in the ten runs; 148 and 118 reach the optimum in 6 and 9 runs. Total flow time: on the 16 instances without a proved optimum the best run equals the best value of the exact campaign. Driver and discussion: `campanha_brkga_minipc.py` (`opus5x_fable5x/npm/heuristic solver/README.md`); `python campanha_brkga_minipc.py --report` re-evaluates the 3,200 schedules and prints the table by group.
