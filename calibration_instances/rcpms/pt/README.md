# RCPMS-II: the PT authors' calibration subset

The 18 RCPMS-II instances on which the PT study calibrated its method, as listed by the PT authors (`../../pt_lists/pt_rcpms.txt`, SHA-256 list `../../pt_lists/h_rcpms.txt`). Copies of the originals in `calmels_pt_brkga_git/PT-FMS/RCPMS/instance/RCPMSII/`.

Composition by (jobs, band): 50/high 4; 100/high 6, 100/low 1, 100/mid 1; 200/high 6. Three cells of the design (50/mid, 200/low, 200/mid) have no instance, as expected from a uniform draw. Two instances are also in our subset (`../ours`).

`python install_pt_samples.py --check` (from `calibration_instances/`) verifies the manifest and the copies.
