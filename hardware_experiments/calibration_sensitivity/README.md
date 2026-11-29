# Configuration repeated on the PT authors' calibration subsets

Every method of the study fixed its configuration on 10 % of its benchmark. This folder repeats our configuration procedure on the 10 % subsets that the PT authors used for their own calibration (`calibration_instances/<problem>/pt`) and compares the result with the configuration of the campaigns.

## BS-EO, BS-EO+CEM and PR-EO v2: one-factor screen of the design constants

`select_constants.py` varies six constants per method, two alternative levels each; every level is evaluated on 18 instances with two runs at 25 % of the nominal allowance (seed 20260805) and adopted only when the mean paired improvement over the incumbent exceeds the standard deviation of the paired differences. RCPMS uses the 18 instances of the subset; IPMTC uses 18 of the 144, two per cell of job count and insertion-time band (every cell of the PT authors' subset holds at least five).

| method | subset | adopted | largest mean improvement | mean paired SD | records |
|---|---|---|---|---|---|
| BS-EO | ours | 0 of 12 | +0.035 % | 0.074 % | `results/rcpms/fable5/full_16w_minipc/constant_selection` |
| BS-EO | PT authors' | 0 of 12 | +0.056 % | 0.084 % | `results/rcpms/fable5/full_16w_minipc/constant_selection_pt` |
| BS-EO+CEM | ours | 0 of 12 | −0.001 % | 0.138 % | `results/rcpms/fable5/full_16w_minipc/constant_selection` |
| BS-EO+CEM | PT authors' | 0 of 12 | +0.039 % | 0.080 % | `results/rcpms/fable5/full_16w_minipc/constant_selection_pt` |
| PR-EO v2 | ours | 0 of 12 | +0.290 % | 0.672 % | `results/ipmtc/opus5/full_44w_xeon/constant_selection` |
| PR-EO v2 | PT authors' | 0 of 12 | −0.077 % | 0.633 % | `results/ipmtc/opus5/full_44w_xeon/constant_selection_pt` |

On both subsets the screen keeps the configuration of the campaigns. Every evaluation is stored in the `*_cache.jsonl` file of the record folder, so a screen is replayed from its cache without running the solvers.

```bash
python hardware_experiments/calibration_sensitivity/select_constants.py --report                          # adopted levels of the six screens
python hardware_experiments/calibration_sensitivity/select_constants.py --method bseo --sample pt --dry-run   # plan and hours of a screen
python hardware_experiments/calibration_sensitivity/select_constants.py --method bseo --sample pt --smoke --workers 2   # one short evaluation into results/smoke
```

## PX-EO: the quantities read from the development subset

PX-EO reads five quantities from its subset. Re-read on the PT authors' SSP-NPM-II subset, the four detector thresholds assign every instance to the same procedure and the hybrid coefficient moves from 0.45 to 0.418; the re-read configuration, run on the four instances where it acts, differs from the campaign by −0.027 % (95 % interval −0.077 % to 0.022 %, sign test p = 1.0). Code: `opus5x_fable5x/npm/heuristic solver treinoPT`; records: `results/npm/ssp-npm-set-ii/sensitivity`.
