# Calibration instances (the 10 % samples)

A method may inspect 10 % of an instance set before its campaign; the other 90 % tests generalisation. The sampled instances are not removed from the reported results (the PT study follows the same convention: irace on 10 %, results on the whole set). The instance files here are byte-identical copies of the originals in `calmels_pt_git/`; the manifests are what every script reads.

## Layout

```
rcpms/ours/                 18 of 180 RCPMS-II      manifest_rcpms.csv
rcpms/pt/                   18 of 180, the PT authors' calibration sample                      pt/manifest_rcpms.csv
ipmtc/ours/                 144 of 1440 IPMTC-II    manifest_ipmtc.csv
ipmtc/pt/                   144 of 1440, the PT authors' calibration sample                    pt/manifest_ipmtc.csv
npm/ssp-npm-set-i/ours/            16 of 160 SSP-NPM-I  (validation sample);  manifest: npm/ssp-npm-set-i/manifest_npm_setI.csv
npm/ssp-npm-set-ii/ours/npm_setII/ 48 of 480 SSP-NPM-II (development sample); manifest: npm/ssp-npm-set-ii/ours/manifest_npm_setII.csv
make_training_split.py      draws / checks the RCPMS and IPMTC samples
make_training_split_npm.py  materialises / checks the two SSP-NPM samples
pt_lists/                   the lists and SHA-256 hashes sent by the PT authors (pt_rcpms.txt, pt_ipmtc.txt, h_rcpms.txt, h_ipmtc.txt)
install_pt_samples.py  installs (--from-list) / checks the RCPMS and IPMTC PT samples
```

## Sampling rules

**RCPMS and IPMTC** (`make_training_split.py`, seed 20260803, fixed before any instance was opened): cells are `(job size, δ band)` with the bands used by the campaign drivers — RCPMS `[1,5] [6,56] [57,68]`, IPMTC `[1,5] [6,30] [31,68]`; every non-empty cell gets at least one instance; remaining slots are distributed proportionally to the unallocated mass of each cell (largest remainder, then larger cell), so that the total is exactly 10 %; inside a cell the draw is uniform without replacement under `random.Random(20260803)`.

| RCPMS-II: jobs | band | population | sample |
|---|---|---|---|
| 50 | high / mid | 44 / 1 | 3 / 1 |
| 100 | high / low / mid | 57 / 1 / 2 | 4 / 1 / 1 |
| 200 | high / low / mid | 47 / 14 / 14 | 4 / 2 / 2 |

| IPMTC-II: jobs | band | population | sample |
|---|---|---|---|
| 50 | high / low / mid | 181 / 130 / 49 | 18 / 13 / 5 |
| 100 | high / low / mid | 244 / 173 / 63 | 24 / 17 / 7 |
| 200 | high / low / mid | 293 / 222 / 85 | 29 / 22 / 9 |

**SSP-NPM** (`make_training_split_npm.py`, seed 20260815, two instances per cell of the reference study's factorial design): Set-II, 24 cells `(m, j, t, switch cost, density)` → 48 — the *development* sample, on which the regime thresholds and the constants of the engines were fixed; Set-I, 8 cells `(m, j, t)` → 16 — a *validation* sample drawn on 15 Sep 2026 after the algorithms were finished, used only for an A/B that kept `JT_MIN = 6000`. The two draws sorted the population differently before sampling (Set-II by file name, Set-I by instance number); `--check` uses the right order for each and confirms both redraw identically from the seed.

## Role of each sample

The three comparison RCPMS solvers (GPT-5.5, Gemini 3.1, Opus 4.6) are calibrated by irace on `rcpms/ours` (400 evaluations × 300 s, seed 20260803). Our own methods (BS-EO, BS-EO+CEM, PR-EO v2) receive no automatic configuration; their constants were checked on the same samples by a one-factor sweep and none was changed (records in `results/rcpms/fable5/full_16w_minipc/constant_selection` and `results/ipmtc/opus5/full_44w_xeon/constant_selection`; driver in `hardware_experiments/calibration_sensitivity/`). The SSP-NPM engine read five constants from `npm/ssp-npm-set-ii/ours` (see `opus5x_fable5x/npm/heuristic solver/README.md`).

## The PT samples

The PT study sampled 10 % of each instance set for its irace calibration. The two lists were sent by the PT authors and are installed here: `rcpms/pt` (18 of 180, with 3 of the 8 design cells empty, consistent with a uniform draw) and `ipmtc/pt` (144 of 1440, 48 of each job size). Every file was verified by SHA-256 against the authors' hash lists (`pt_lists/`) and against the originals in `calmels_pt_git/`. Overlap with our samples: 2 and 15 instances. Both calibration samples are excluded from the population of the evaluation samples (`evaluation_instances/`); `select_constants.py --sample pt` runs the constant sweep of our methods on these samples.

## Commands

```bash
cd calibration_instances
python make_training_split.py --check        # redraws from the seed and compares with the manifests and files (3 s)
python make_training_split_npm.py --check    # idem for the two SSP-NPM samples
python install_pt_samples.py --check   # PT samples: manifest vs files (7 s)
python make_training_split.py                # rewrites rcpms/ours, ipmtc/ours, the manifests and README_make_training_split.md (Portuguese, auto-generated)
python make_training_split_npm.py --write    # rewrites the SSP-NPM copies and manifests
python install_pt_samples.py --problem rcpms --from-list pt_lists/pt_rcpms.txt   # reinstalls the PT sample from the authors' list (idem ipmtc)
```

The `source` column of the manifests is the path of the original file relative to `calmels_pt_git/` (`PT-FMS/...`, `ILS_SSP-NPM/...`).
