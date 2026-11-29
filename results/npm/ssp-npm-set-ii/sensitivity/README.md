# SSP-NPM-II: PX-EO configured on the PT authors' calibration subset

Re-read on the PT authors' 48 SSP-NPM-II calibration instances, the detector thresholds of PX-EO assign every instance to the same procedure, and the coefficient `ALPHA0` of the hybrid procedure moves from 0.45 to 0.418435 (`opus5x_fable5x/npm/heuristic solver treinoPT`). The coefficient acts on four instances of our development subset (ins575, ins579, ins610, ins615, makespan).

| folder | content |
|---|---|
| `treinoPT_full_budget/treinoPT/` | the re-read configuration on the four instances, ten runs each at the campaign allowance and with the campaign seeds, on the mini-PC |
| `treinoPT_full_budget/treinoPT_vs_controle_amostra.csv`, `..._resumo.csv` | each run paired with the campaign run of the same instance and seed: mean paired difference −0.027 % (95 % bootstrap interval over instances −0.077 % to 0.022 %), 16 runs higher, 8 equal, 16 lower, exact sign test p = 1.0 |
| `control_published_hybrid4/` | the published configuration re-run on the same instances, seeds and allowance: +0.04 % against the campaign, 20 of the 40 runs identical (`pares.csv`) |

Script: `opus5x_fable5x/npm/heuristic solver treinoPT/treinoPT_avalia.py --relatorio --escopo amostra --bracos treinoPT`.
