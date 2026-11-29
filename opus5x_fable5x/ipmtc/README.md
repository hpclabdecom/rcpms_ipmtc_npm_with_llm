# IPMTC: PR-EO v2

Developed with Claude Opus 5 from the prompts in `prompts/prompts ipmtc EN.md`.

**Problem.** Identical parallel machines, each with a private tool magazine of capacity C; every job needs a set of tools, and the loading of a machine sequence is computed by GPCA, which gives the minimum number of tool insertions. Machine cost = processing time + tool-change time x insertions. Objective: makespan. Benchmark: the 1,440 IPMTC-II instances of the PT study (`calmels_pt_brkga_git/PT-FMS/IPMTC/instance/ipmtc-ii`).

**Method.** The GPCA decoder state after a prefix of jobs depends on that prefix alone, so a stored state can be continued with a different suffix and returns the exact cost (prefix determinacy). This gives exact incremental evaluation and an exact dynamic program that cuts a fixed permutation into machine segments. PR-EO v2 builds initial solutions by regret insertion, a tool-overlap path cover and the exact cut of a tool-overlap tour; polishes them by within-machine descent (compiled kernel), migration and reassignment; repartitions the current permutation exactly every six kicks; perturbs by extremal-optimization kicks on the machine chosen by completion-time rank (tau = 1.4); and restarts from the source chosen by a UCB1 bandit. Workers cooperate through a shared incumbent and pool.

## Files

| file | content |
|---|---|
| `ipmtc_core.py` | instance reader, GPCA evaluation (port of the PT authors' decoder), PT representation, exact cuts, lower bound |
| `ipmtc_fast.py` | incremental decoder state `GPCAState`, exact segment repartitioning `exact_split`, tool geometry |
| `ipmtc_kernel.c`, `ipmtc_ckernel.py` | compiled kernel (GPCA cost, within-machine descent, best insertion) and its loader; built on first use and self-tested against the Python decoder |
| `ipmtc_preo2.py` | PR-EO v2 worker; `DEFAULTS` holds the configuration used in the paper |
| `ipmtc_pool.py` | cooperative parallel driver |
| `ipmtc_final_campaign.py` | campaign driver |
| `ipmtc_pt_reference_ii.py` | budgets from the PT execution logs: `reference/pt_budgets_ipmtc_ii.csv` |
| `ipmtc_table.py` | group table S* and mu against the BRKGA and PT values published in the PT study |
| `ablation_preo.py`, `ablation_preo_arms.py`, `ABLATION_PREO_XEON.bat` | ablation of the periodic repartitioning on 48 development instances (`reference/ablation_sample_48.json`) |
| `prefix_reuse_benchmark.py` | decoder work saved by prefix reuse in the segment-cost table and in a neighborhood scan |
| `test_ipmtc.py`, `test_ipmtc_oracle.py` | unit checks and agreement with the PT authors' evaluator (`validator_PT/harness2`) |

## Configuration

`ipmtc_preo2.DEFAULTS`: `stall_restart` 40, `tau` 1.4, `seed_box` 0.04, `round_box` 0.015, `resplit_period` 6, `regret_noise` 0.35, `bandit_c` sqrt(2); `ipmtc_pool`: restart from the incumbent 0.20, from the pool 0.30, pool size 24. Design values, retained by the one-factor screens on our development subset and on the PT authors' calibration subset (`hardware_experiments/calibration_sensitivity`).

## Commands

```bash
cd opus5x_fable5x/ipmtc
python ipmtc_ckernel.py              # builds the kernel; prints "compiled kernel ACTIVE"
python test_ipmtc.py
python ipmtc_pt_reference_ii.py      # rebuild reference/*.csv from the PT logs

# short run: 2 instances, 1 run, 2 workers, 2 % of the nominal budget
python ipmtc_final_campaign.py --select smoke --runs 1 --workers 2 --scale 0.02 --limit 2 --sizes 50 --out ../../results/smoke/ipmtc

# campaign of the paper (Xeon, 44 workers)
python ipmtc_final_campaign.py --sizes 50,100 --workers 44
python ipmtc_final_campaign.py --sizes 200 --workers 44 --out ../../results/ipmtc/opus5/full_44w_xeon/ipmtc_10runs_200jobs
python ipmtc_table.py                # group table; --latex for the LaTeX body

# ablation and prefix reuse
python ablation_preo.py --plan
python ablation_preo.py --report
python prefix_reuse_benchmark.py
```

Protocol: 1,440 instances, 10 runs each, one run at a time with 44 workers; budget of a run = mean PT time of its (n, m, l, C) class; seed of run r = 20260801 mod 100000 + r. Output: one JSON per (instance, run) with `machine_schedules` and the re-evaluated makespan, plus `protocol.json`. The `instance` field records the path on the campaign machine.

## Checking a schedule with the PT authors' evaluator

```bash
cd validator_PT && g++ -O2 -o harness2 harness2.cpp example/RCPMS.cpp example/IPMTC.cpp example/SSP.cpp && cd ../opus5x_fable5x/ipmtc
python test_ipmtc_oracle.py          # random schedules evaluated by both evaluators
```

For a campaign record, `ipmtc_core.write_oracle_input` writes the three-line input of `harness2 ipmtc <instance> <file>`.
