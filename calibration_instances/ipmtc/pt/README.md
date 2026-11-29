# IPMTC-II: the PT authors' calibration subset

The 144 IPMTC-II instances on which the PT study calibrated its method, as listed by the PT authors (`../../pt_lists/pt_ipmtc.txt`, SHA-256 list `../../pt_lists/h_ipmtc.txt`). Copies of the originals in `calmels_pt_brkga_git/PT-FMS/IPMTC/instance/ipmtc-ii/`.

Composition: 48 instances per job count (50, 100, 200); by (jobs, band): 50: high 23, low 16, mid 9; 100: high 28, low 15, mid 5; 200: high 18, low 23, mid 7. Fifteen instances are also in our subset (`../ours`, 36/48/60 by job count).

`python install_pt_samples.py --check` (from `calibration_instances/`) verifies the manifest and the copies.
