# SSP-NPM-II — PX-EO (`pxeo6`)

| folder | content | state |
|---|---|---|
| `full_16w_minipc/makespan`, `full_16w_minipc/tft` | 480 instances × 10 runs per objective, 16 walkers, budget = fixed wall-clock allowance per class (`campanha_setII.py`: the class mean running times of an unpublished method of our group for the same problem, fixed before the campaign), master seed 20260910; one JSON per (instance, run) `px-eo6_<instance>_r<u>.json` + `protocol_px-eo6.json` | complete: 4800 run JSONs per objective, 480 instances × 10 runs, every file parsed and carrying the folder's protocol hash (`7ead15c99c33a203` makespan, closed 30 Sep 2026; `4314ef9a9bbffc84` TFT, closed 13 Oct 2026; Python 3.14.5, Windows AMD64, 16 walkers, master seed 20260910); budget overrun mean +0.26 % (max +7.85 %) in makespan, +0.73 % (max +51.09 %) in TFT (`campanha_final.py --estado`) |
| `ablation_modes/{fmax,tft}/<mode>/` | ablation of the PX-EO/6 mode selector on the 48 instances of our development sample: every procedure the detector did not choose (`tight`, `hybrid`, `classic` for makespan; `tftsparse`, `classic` for TFT), 3 runs with the campaign seeds and allowances, 16 walkers, paired with the campaign run of the same (instance, seed); 288 + 144 JSONs, `ablation_modes_<obj>.csv` (per instance and forced mode) and `ablation_modes_<obj>_resumo.csv` (per cell detected → forced and per procedure fixed on the 48); driver and result table in `opus5x_fable5x/npm/heuristic solver/README.md` | complete (mini-PC, 15/11/2026) |
| `brkga_time_16w_minipc_heldout/{makespan,tft}` | PX-EO with the BRKGA+VND mean time of the group as allowance, on the 48 held-out instances of `opus5x_fable5x/npm/reference/sample_heldout_setII.json`, in rounds of one run per instance (campaign seeds, 16 walkers); `brkga_time_setII_heldout_<obj>.csv` per instance; driver `campanha_brkga_minipc.py` (`opus5x_fable5x/npm/heuristic solver/README.md`) | to run |

Reference: `gera_tabela_setII.py` reads `opus5x_fable5x/npm/reference/brkga_por_instancia.csv` (BRKGA+VND per instance, from `results/npm/brkga_published_runs.csv`) and the class values in `campanha_setII.py`.

Run JSON (campaign): `format`, `instance`, `run`, `objective`, `value`, `all`, `sequence`, `requested_budget`, `wall_seconds`, `overrun_pct`, `workers`, `seed`, `mode`, `evals`.

Commands (all resumable; each was rehearsed with a smoke or a preflight):

```bash
cd "opus5x_fable5x/npm/heuristic solver"
python campanha_final.py --obj fmax --motor pxeo6                 # -> full_16w_minipc/makespan
python campanha_final.py --obj tft  --motor pxeo6                 # -> full_16w_minipc/tft
python campanha_final.py --obj fmax --motor pxeo6 --estado        # progress
python gera_tabela_setII.py --obj fmax                           # aggregate against BRKGA+VND and Calmels (idem tft)


```

The two campaigns were run and closed with the working-project sources, whose hashes are the ones frozen in each `protocol_px-eo6.json`; the sources here are the same code stripped of comments (`CODE_PROVENANCE.md`), so they hash differently and the driver would not resume into these folders — they are complete and need no resumption. `campanha_final.py --obj <fmax|tft> --motor pxeo6 --estado` reads them (480 of 480 instances complete); `gera_tabela_setII.py` aggregates them against the BRKGA+VND and Calmels references.
