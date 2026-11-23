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

`brkga_time_16w_minipc/{makespan,tft}`: the heuristic (`pxeo6`, 16 walkers, campaign seeds) on the 160 instances, 10 runs, with the BRKGA+VND mean time of the group as wall-clock allowance (1.4 to 19 s; `opus5x_fable5x/npm/exact solver/reference/brkga_vnd_setI_groups.csv`), to check whether the heuristic reaches the values proved above within that time. One JSON per (instance, run) + `protocol_px-eo6.json`; `brkga_time_setI_<obj>.csv` per instance (best, mean, runs at the exact value, BRKGA+VND best and mean). Driver: `campanha_brkga_minipc.py` (`opus5x_fable5x/npm/heuristic solver/README.md`). State: to run.
