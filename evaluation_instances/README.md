# Evaluation samples of the hardware control

The reference methods were re-run on the machines of our campaigns over these samples, drawn with seed 20261015 before the runs.

| folder | instances | rule | used by |
|---|---|---|---|
| `rcpms/` | 18 of 180 RCPMS-II | stratified as our development subset, from the instances outside both calibration subsets | PT on the mini-PC |
| `ipmtc/` | 144 of 1,440 IPMTC-II | idem | PT on the Xeon |
| `npm/ssp-npm-set-ii/` | 48 of 480 SSP-NPM-II | two per cell of the factorial design, outside our development subset | BRKGA+VND on the mini-PC |
| `npm/ssp-npm-set-i/` | 16 of 160 SSP-NPM-I | two per group, outside the 16 instances of the adaptation check | BRKGA+VND on the mini-PC |

Each folder holds the instance files (copies of the originals in `calmels_pt_brkga_git/`) and a manifest whose `source` column gives the original path. `COMPOSITION.md` lists population, exclusions and draws per cell for RCPMS-II and IPMTC-II.

```bash
cd evaluation_instances
python make_evaluation_split.py --check     # redraws RCPMS-II, IPMTC-II and SSP-NPM-II from the seed and compares
```

The SSP-NPM-I sample is drawn and checked by `hardware_experiments/brkga_reference/run_brkga.py`.
