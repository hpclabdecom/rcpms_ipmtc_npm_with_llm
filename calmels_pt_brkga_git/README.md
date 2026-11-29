# Third-party code and instances

Verbatim copies of the material released by the authors of the reference studies. Nothing in this folder was edited. The scripts of this repository read the instances and the published execution logs from here, and the hardware control builds the PT and BRKGA+VND programs from these sources unchanged.

| folder | origin and version | used for |
|---|---|---|
| `PT-FMS/` | repository FMS of the parallel-tempering (PT) authors, Almeida, Lima and Carvalho; archive `FMS-main.zip`, commit `4aa5e57d12bd3d3a045111e45015115994cc3b50` | RCPMS-II instances (`RCPMS/instance/RCPMSII`, 180) and IPMTC-II instances (`IPMTC/instance/ipmtc-ii`, 1,440); the published PT execution logs (`*/result/exec_*`), from which the nominal budgets are computed; the PT sources built and run in the hardware control |
| `ILS_SSP-NPM/` | repository ILS_SSP-NPM of Calmels (2022) | SSP-NPM-I (160) and SSP-NPM-II (480) instances (`Heuristics/instances`); MILP results (`Math_Model/results`) |
| `MIP_SSP-NPM_instances/` | Mendeley dataset `10.17632/ggr36f5gd5.2` of Calmels (2022a), CC BY 4.0 | the 140 instances with two and three machines (seven groups of 20) of the second exact campaign; the two four-machine groups are not used |
| `ssp-npm/` | repository of Soares and Carvalho (2024), BRKGA+VND for SSP-NPM, `github.com/larback/ssp-npm`, commit `1a52f73c978731db2371e094ff327004f7845f19` | C++ sources (`delta/` for makespan, `TFT/`) built and run unchanged in the hardware control; `Detailed Results.xlsx`, the published runs, read into `results/npm/brkga_published_runs.csv` |

Content fingerprints (SHA-256 of the sorted list of file SHA-256 sums, first 16 hex digits), to identify the copies:

| folder | files | fingerprint |
|---|---|---|
| `PT-FMS/` | 38,579 | `72ecf6bec3d76781` |
| `ILS_SSP-NPM/` | 1,458 | `6f7eec98b97884ea` |
| `MIP_SSP-NPM_instances/` | 180 | `ed127479fbe849f5` |
| `ssp-npm/` | 25 | `623136523aa0d088` |

```bash
cd calmels_pt_brkga_git
for d in PT-FMS ILS_SSP-NPM MIP_SSP-NPM_instances ssp-npm; do echo "$d $(find $d -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum | sha256sum | cut -c1-16)"; done
```

The fingerprint depends on the paths, so run it from this folder.

## Terms

Each author's terms apply. The PT sources carry a copyright notice, and the evaluator code released by the same authors (`validator_PT/`) carries a GNU General Public License v2-or-later header. Calmels' repository and the BRKGA+VND repository carry no licence statement; their instances and results are used as published research data, with attribution. The Mendeley dataset is released under CC BY 4.0.
