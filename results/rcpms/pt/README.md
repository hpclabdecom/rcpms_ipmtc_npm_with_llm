# PT of the authors on the mini-PC (Ryzen 7 5700), the machine of the BS-EO campaign — two stopping rules

Hardware experiment (`hardware_experiments/README.md`): the PT of `calmels_pt_git/PT-FMS` (sources unchanged, built by `hardware_experiments/pt_reference/build_pt.py`) with the published configuration (20 replicas, MCL 500, PTL 400, temperatures 0.1–0.5, exponential distribution, 2-opt, acceptance-rate update every 50 exchanges) on the 18 instances of `evaluation_instances/rcpms/manifest_rcpms.csv`, 10 runs each, on the mini-PC (Windows 11, 16 hardware threads). Compared with `PT-FMS/RCPMS/result/exec_1..10` (179 of the 180 published runs of these instances exist) and with `../fable5/full_16w_minipc/rcpms_10runs` (BS-EO) on the same instances.

| folder | stopping rule | state |
|---|---|---|
| `evaluation_instances_minipc/makespan` | **reference version**: `--STOP_PTL 400` = `PTL`, every run performs the 400 exchanges (the PT version of the published runs) | complete, 28 Oct 2026 (00:20–10:54): 180 logs, 180/180 validated by harness2; elapsed time 1.24 of the published one (10.6 h in total against 9.0 h; 20 replica threads on 16 hardware threads); best values 0/15/3 (lower/equal/higher) against the published runs, +0.039 %, means +0.020 %; BS-EO lower on 5 instances (97, 102, 143, 164, 177) and equal on 13 against this series, −0.121 % in best values and −0.344 % in means |
| `evaluation_instances_minipc_trigger/makespan` | default of the PT sources: the run ends after 40 exchanges (0.1·PTL) without improvement | complete, 21 Oct 2026: 180 logs, 180/180 validated by harness2; elapsed time 0.17 of the published one (1.8 h in total against 9.0 h); best values 1/14/3 (lower/equal/higher) against the published runs, +0.065 %; BS-EO lower on 5 instances and equal on 13 against this series |

Files per folder: `PT_<instance>_r<k>.txt` (the PT's own log, unchanged), `runs.csv` (instance, run, value, elapsed ms, wall seconds, finish time), `pt_run_manifest.json` (flags, `stop`, binary hash, threads, CPU, platform, sample). Tables: `../../hardware_tables.md`.

```bash
python hardware_experiments/run_pt_campaign.py                 # mini-PC: complete (nothing to do)
python hardware_experiments/run_pt_campaign.py --stop trigger  # the early-stop series (complete; nothing to do)
python hardware_experiments/pt_reference/validate_pt_log.py --problem rcpms results/rcpms/pt/evaluation_instances_minipc/makespan/PT_*.txt
python hardware_experiments/pt_reference/parse_pt_logs.py && python hardware_experiments/analyze_hardware.py && python hardware_experiments/hardware_tables.py
```
