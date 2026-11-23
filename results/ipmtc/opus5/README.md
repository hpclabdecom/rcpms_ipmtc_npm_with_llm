# IPMTC — PR-EO v2 (Opus 5)

| folder | content | state |
|---|---|---|
| `full_44w_xeon/ipmtc_10runs` | IPMTC-II, 50- and 100-job instances (840 of 1440) × 10 runs, Xeon, 44 walkers, PT-matched budgets, seed 20260801, `params_file: a-priori`, `use_prior: False`; protocol `b0ef594a21950e78` | complete: 8400 run JSONs (3600 for 50 jobs, 4800 for 100 jobs) + `protocol.json` + `instance_summary.csv`, `group_summary.csv` |
| `full_44w_xeon/ipmtc_10runs_200jobs` | the 600 200-job instances × 10 runs, same protocol and hash (`protocol.json`), campaign finished on the Xeon on 22 Oct 2026 | complete: 6000 run JSONs + `protocol.json` + `instance_summary.csv`, `group_summary.csv` (0 verification mismatches; overrun mean +0.17 %, max +0.40 %) |
| `full_44w_xeon/runs_index.csv` | one row per run of both folders (14,400): `stem, run, makespan, verified, wall_seconds, budget_seconds, overrun_pct` | complete |
| `full_44w_xeon/pt_published_runs_index.csv` | one row per PT run log of the authors (`calmels_pt_git/PT-FMS/IPMTC/result`, 14,387 rows: `stem, run, value, elapsed_ms`); ten instances have fewer than ten logs | complete |
| `full_44w_xeon/constant_selection` | the one-factor constant sweep of PR-EO v2 on 18 of our 144 calibration instances (caches, CSV, selected configuration) | complete: nothing adopted (record of the a-priori constants) |

Run JSON (`ipmtc-solution-v3-pool`): `instance` (absolute path on the campaign machine, `C:\Users\...`, a historical record not read by any script), `machines`, `jobs`, `makespan`, `verified_makespan` (re-decoded by the literal port of the authors' decoder), `processing_lower_bound`, `assignment_floor`, `runtime_seconds`, `wall_seconds`, `pt_budget_seconds`, `overrun_pct`, `seed`, `run_seed`, `run`, `workers`, `restarts`, `kicks`, `resplits`, `retention`, `bandit` (arm statistics), `machine_schedules` (the job sequence of each machine), `winning_walker`, `walker_makespans`.

Regenerate the summaries: `cd opus5x_fable5x/ipmtc && python ipmtc_final_campaign.py --report` (default `--out` is `ipmtc_10runs`); by benchmark group: `python ipmtc_table.py` reads both folders (24 groups).

Campaign commands (both complete):

```bash
cd opus5x_fable5x/ipmtc
python ipmtc_ckernel.py                 # kernel ACTIVE + selftest PASS on the campaign machine
python ipmtc_final_campaign.py --sizes 50,100 --workers 44
python ipmtc_final_campaign.py --sizes 200 --workers 44 --out ../../results/ipmtc/opus5/full_44w_xeon/ipmtc_10runs_200jobs
```

Over the 24 groups PR-EO v2 has a lower S* and a lower μ than PT and BRKGA in every group; mean group gap in S* −1.91 % (−2.67 / −1.53 / −1.76 % for 50 / 100 / 200 jobs), per-instance best-of-ten gap −1.80 % with 1336 wins, 11 ties, 93 losses against the PT run logs.

Hardware experiment (`../../../hardware_experiments/README.md`): the PT of the authors re-run on this Xeon over the 144 evaluation instances (`evaluation_instances/ipmtc/manifest_ipmtc.csv`), is in `../pt/evaluation_instances_xeon/` (run 1 of 10 complete; `../pt/README.md`) and is compared with the values of this campaign on the same instances: PR-EO v2 −2.08 % in means against the PT given its full 75,000 exchanges on this machine, which took 6.6× the published time. Nothing of PR-EO v2 is re-run for it; `--select evaluation` remains available in the driver (selection only).
