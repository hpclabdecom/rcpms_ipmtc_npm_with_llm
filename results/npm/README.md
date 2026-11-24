# SSP-NPM results

| folder | content | state |
|---|---|---|
| `ssp-npm-set-i/full_16w_minipc/w16_3600` | the exact solver on the 160 SSP-NPM-I instances, three objectives, 3600 s × 16 processes | complete: makespan 160/160 proved, TFT 144/160, switches 160/160 (three JSONL files + protocol manifests) |
| `ssp-npm-set-ii/full_16w_minipc/{makespan,tft}` | PX-EO (`pxeo6`) on the 480 SSP-NPM-II instances, 10 runs, 16 walkers, fixed wall-clock allowance per class (`campanha_setII.py`: the class mean running times of an unpublished method of our group for the same problem, fixed before the campaign), both objectives | complete: 480 × 10 runs per objective (4800 + 4800 JSONs + protocol manifests) |
| `ssp-npm-set-i/brkga_time_16w_minipc/{makespan,tft}` | PX-EO on the 160 SSP-NPM-I instances, 10 runs, 16 walkers, wall-clock allowance = BRKGA+VND mean time of the group (1.4 to 19 s, start-up included) | complete: 1,600 runs per objective; the best run equals the proved optimum on 157 of 160 instances (makespan) and 144 of 144 (total flow time) |

Set-I exact results are compared with Calmels' MILP (`calmels_pt_git/ILS_SSP-NPM/Math_Model/results`); the heuristic results of both sets with BRKGA+VND per instance (`opus5x_fable5x/npm/reference/brkga_por_instancia.csv`) and, for Set-II, with Calmels' ILS class means.

## BRKGA+VND published runs

`brkga_published_runs.csv` (`set`, `objective`, `instance`, `run`, `value`, `seconds`): the 12,800 runs of BRKGA+VND (Soares and Carvalho, 2024) read from `Detailed Results.xlsx` of the authors' public repository (sheets `Cmax_small`, `Cmax_big`, `TFT_small`, `TFT_big`; copy in `calmels_pt_git/ssp-npm`, origin and commit in `calmels_pt_git/README.md`): 160 + 480 instances, makespan and TFT, ten runs each. The group means of the per-instance best values, of all runs and of the run times computed from this file equal the group values used in the project (for example SSP-NPM-II makespan, 4/40/60: 303.59, 305.26, 727.62 s); `opus5x_fable5x/npm/reference/brkga_por_instancia.csv` is its per-instance summary. Stopping rule in the released code (`samplecode.cpp`): 1,000 generations, 20,000 generations without improvement or 3,600 s, with four decoding threads.
