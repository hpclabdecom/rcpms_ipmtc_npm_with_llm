# RCPMS-II — the PT authors' calibration sample

The 18 of the 180 RCPMS-II instances on which the PT study calibrated its method, as sent by the PT authors (`../../pt_lists/pt_rcpms.txt`, with their SHA-256 list `../../pt_lists/h_rcpms.txt`). The instance files are byte-identical copies of the originals in `calmels_pt_git/PT-FMS/RCPMS/instance/RCPMSII/`, verified against the authors' hashes (18 of 18); `manifest_rcpms.csv` has the same columns as `../manifest_rcpms.csv` (`stem, n, m, l, C, delta, band, source`, `source` relative to `calmels_pt_git/`).

Composition by (jobs, δ band): 50/high 4; 100/high 6, 100/low 1, 100/mid 1; 200/high 6 — three of the eight non-empty cells of the design (50/mid, 200/low, 200/mid) have no instance, consistent with a uniform draw. Overlap with our stratified sample (`../ours`): 2 instances.

This sample identifies the instances the PT authors used for their calibration; the sensitivity check of `hardware_experiments/calibration_sensitivity/README.md` compares our methods' results on our development instances with the rest of the benchmark.

```bash
cd calibration_instances
python install_pt_samples.py --check                                           # manifest vs files, and that this is the supplied list
python install_pt_samples.py --problem rcpms --from-list pt_lists/pt_rcpms.txt  # reinstalls this folder from the list
```
