# IPMTC-II — the PT authors' calibration sample

The 144 of the 1440 IPMTC-II instances on which the PT study calibrated its method, as sent by the PT authors (`../../pt_lists/pt_ipmtc.txt`, with their SHA-256 list `../../pt_lists/h_ipmtc.txt`). The instance files are byte-identical copies of the originals in `calmels_pt_git/PT-FMS/IPMTC/instance/ipmtc-ii/`, verified against the authors' hashes (144 of 144); `manifest_ipmtc.csv` has the same columns as `../manifest_ipmtc.csv` (`stem, n, m, l, C, delta, band, source`, `source` relative to `calmels_pt_git/`).

Composition: 48 instances of each job size (50, 100, 200), i.e. the draw was balanced by size (our sample is proportional, 36/48/60). By (jobs, δ band): 50: high 23, low 16, mid 9; 100: high 28, low 15, mid 5; 200: high 18, low 23, mid 7. Overlap with our sample (`../ours`): 15 instances.

This sample identifies the instances the PT authors used for their calibration; the sensitivity check of `hardware_experiments/calibration_sensitivity/README.md` compares our methods' results on our development instances with the rest of the benchmark.

```bash
cd calibration_instances
python install_pt_samples.py --check                                           # manifest vs files, and that this is the supplied list
python install_pt_samples.py --problem ipmtc --from-list pt_lists/pt_ipmtc.txt  # reinstalls this folder from the list
```
