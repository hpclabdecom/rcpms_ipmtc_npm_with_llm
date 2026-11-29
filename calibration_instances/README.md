# Development and calibration subsets

Every method of the study fixed its configuration on 10 % of its benchmark; the development instances remain in the reported evaluations. This folder holds our development subsets (`ours`) and the calibration subsets that the PT authors used for their irace calibration (`pt`), each with a manifest. The instance files are byte-identical copies of the originals in `calmels_pt_brkga_git/`.

| folder | instances | content |
|---|---|---|
| `rcpms/ours`, `rcpms/manifest_rcpms.csv` | 18 of 180 RCPMS-II | our development subset, shared by the four RCPMS models |
| `rcpms/pt` | 18 of 180 | the PT authors' calibration subset (uniform draw) |
| `ipmtc/ours`, `ipmtc/manifest_ipmtc.csv` | 144 of 1,440 IPMTC-II | our development subset |
| `ipmtc/pt` | 144 of 1,440 | the PT authors' calibration subset (48 per job count) |
| `npm/ssp-npm-set-ii/ours` | 48 of 480 SSP-NPM-II | our development subset, two per cell of the factorial design |
| `npm/ssp-npm-set-ii/pt` | 48 of 480 | the PT authors' calibration subset (10 % of each benchmark group) |
| `npm/ssp-npm-set-i/ours` | 16 of 160 SSP-NPM-I | the adaptation check of PX-EO, two per group |
| `pt_lists/` | | the instance lists and SHA-256 lists sent by the PT authors |

## Rules

* **Our RCPMS-II and IPMTC-II subsets** (`make_training_split.py`, seed 20260803, drawn before any instance was opened): cells are (job count, setup or tool-change time band) with bands RCPMS [1,5] [6,56] [57,68] and IPMTC [1,5] [6,30] [31,68]; every non-empty cell receives at least one instance and the remaining slots are distributed proportionally.
* **Our SSP-NPM subsets** (`make_training_split_npm.py`, from `opus5x_fable5x/npm/reference/sample_10pct*.json`): two instances per cell of the factorial design (SSP-NPM-II, 24 cells) or per group (SSP-NPM-I, 8 groups).
* **The PT authors' subsets** (`install_pt_samples.py`): installed from the lists in `pt_lists/` and verified against the authors' SHA-256 lists and the benchmark originals.

Our subsets and the PT authors' subsets share 2 RCPMS-II, 15 IPMTC-II and 6 SSP-NPM-II instances.

## Use

* The panel solvers CE-BCF, PA+VND and GRASP-PT/AC were configured by irace on `rcpms/ours`.
* BS-EO, BS-EO+CEM and PR-EO v2 carry design constants, screened one factor at a time on our subsets and on the PT authors' subsets (`hardware_experiments/calibration_sensitivity`).
* PX-EO reads its detector thresholds and one coefficient from `npm/ssp-npm-set-ii/ours`; the same quantities re-read on `npm/ssp-npm-set-ii/pt` are in `opus5x_fable5x/npm/heuristic solver treinoPT`.

## Commands

```bash
cd calibration_instances
python make_training_split.py --check        # redraws from the seed and compares with the manifests and files
python make_training_split_npm.py --check    # the SSP-NPM subsets
python install_pt_samples.py --check         # the PT authors' subsets
```

The `source` column of the manifests gives the path of each original relative to `calmels_pt_brkga_git/`.
