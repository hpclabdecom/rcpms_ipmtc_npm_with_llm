# Evaluation instances (the held-out 10 % samples of the hardware campaign)

The hardware experiment (`hardware_experiments/README.md`) runs the PT of the authors on the machine of each of our campaigns, on a 10 % sample of the RCPMS-II and IPMTC-II benchmarks. That sample is drawn here, with the stratification of our calibration samples, from the instances that belong to **neither** calibration sample (ours, `calibration_instances/<problem>/ours`, nor the PT authors', `calibration_instances/<problem>/pt`): no instance that any method inspected before its campaign enters the comparison. The instance files are byte-identical copies of the originals in `calmels_pt_git/`; the manifests are what every script reads.

## Layout

```
rcpms/                 18 of 180 RCPMS-II      manifest_rcpms.csv
ipmtc/                 144 of 1440 IPMTC-II    manifest_ipmtc.csv
make_evaluation_split.py   draws (default) / checks (--check) the two samples
COMPOSITION.md             population, excluded and drawn instances per cell, written by the draw
```

## Rule (seed 20261015, fixed before the draw)

* **Exclusion.** The union of the two calibration samples is removed from the population first: 34 of 180 RCPMS-II instances (ours 18 + PT 18, overlap 2), and 273 of 1440 IPMTC-II (144 + 144, overlap 15).
* **RCPMS-II and IPMTC-II** (`draw_cells`, the rule of `calibration_instances/make_training_split.py` applied to the remaining population): cells are `(job size, δ band)` with the drivers' bands; every non-empty cell gets at least one instance; the remaining slots are distributed proportionally to the unallocated mass of each cell (largest remainder, then larger cell) so that the total is exactly 10 % of the full set; inside a cell the draw is uniform without replacement under `random.Random(20261015)`. Three RCPMS-II cells (50/mid, 100/low, 100/mid: 1, 1 and 2 instances) are entirely inside the calibration samples and therefore have no evaluation instance.

The manifests have the columns of the corresponding calibration manifests (`stem, n, m, l, C, delta, band, source` for RCPMS/IPMTC) plus `role = evaluation`; `source` is relative to `calmels_pt_git/`.

## Commands

```bash
cd evaluation_instances
python make_evaluation_split.py --check     # redraws from the seed; compares with the manifests, the files and the exclusion (5 s)
python make_evaluation_split.py             # rewrites the two folders, the manifests and COMPOSITION.md
```

Readers: `hardware_experiments/pt_reference/run_pt.py --sample evaluation` (default), `rcpms_final_campaign.py --select evaluation`, `ipmtc_final_campaign.py --select evaluation`, and the analysis scripts `parse_pt_logs.py` / `analyze_hardware.py` (`--sample evaluation`, default).
