# SSP-NPM: PX-EO with its quantities re-read on the PT authors' calibration subset

PX-EO reads five quantities from its development subset: the three ratio thresholds and the size threshold of the procedure detector, and the coefficient `ALPHA0` of the hybrid ranking model. This folder holds the PX-EO tree with these quantities re-read, by the same rules, on the 48 SSP-NPM-II instances the PT authors used for their own calibration (`calibration_instances/npm/ssp-npm-set-ii/pt`), and the scripts that compare it with the published configuration.

| quantity | file | published (`../heuristic solver`) | re-read on the PT authors' subset |
|---|---|---|---|
| `TIGHT_MAX_RATIO` | `pxeo2.py` | 1.05 | 1.055587 |
| `HYBRID_MAX_RATIO` | `pxeo2.py` | 1.40 | 1.469672 |
| `SPARSE_MAX_RATIO` | `pxeo4.py` | 1.80 | 2.027973 |
| `JT_MIN` | `pxeo4.py` | 6000 | 6000 |
| `ALPHA0` | `pxeo3.py` | 0.45 | 0.418435 |

The re-read thresholds assign each of the 480 instances to the same procedure as the published ones, for both objectives. The two configurations therefore differ only through `ALPHA0`, which acts in the hybrid procedure (makespan, 40 of the 480 instances, four of them in our development subset). Applied to our own subset, the rule for `ALPHA0` returns 0.446.

## Files

| file | content |
|---|---|
| `pxeo*.py`, `npmx.*`, `fable_eval.py`, `paths.py`, `campaign_common.py` | the PX-EO tree; `pxeo2.py`, `pxeo3.py` and `pxeo4.py` differ from `../heuristic solver` only in the constants above |
| `campanha_final.py`, `campanha_setII.py` | campaign helpers of this tree |
| `treinoPT_calibra.py` | re-reads the five quantities on a subset and compares the two configurations |
| `treinoPT_avalia.py` | runs the re-read configuration on the instances where it acts, paired by seed with the campaign runs |
| `config_publicada.json`, `config_treinoPT.json` | the constants and source hashes of the two configurations |
| `reference/regime_setII.json` | detector statistics of the 480 instances, input of the re-reading |

## Commands

```bash
cd "opus5x_fable5x/npm/heuristic solver treinoPT"
python treinoPT_calibra.py --compara                                        # the two configurations side by side
python treinoPT_avalia.py --preflight --escopo amostra --bracos treinoPT    # checks both trees and the planned runs
python treinoPT_avalia.py --roda --escopo amostra --bracos treinoPT         # 4 instances x 10 runs at the campaign allowance (about 8.7 h on the mini-PC)
python treinoPT_avalia.py --relatorio --escopo amostra --bracos treinoPT    # paired report
```

Results: `results/npm/ssp-npm-set-ii/sensitivity/` (see its README).
