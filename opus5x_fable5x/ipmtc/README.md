# IPMTC — PR-EO v2 (Opus 5)

## Problem

Identical parallel machines, each with a private tool magazine of capacity `C`; every job needs a set of tools and a machine that lacks a tool must load it (switch cost). The tool loading of a sequence is decided by the GPCA/KTNS rule of the reference study. Objective: minimise the makespan (processing plus switches on the busiest machine). Benchmark: the 1440 IPMTC-II instances of the PT study (`calmels_pt_git/PT-FMS/IPMTC/instance/ipmtc-ii/{50,100,200}jobs`, 45 `(n, m, l, C)` strata).

## Algorithm

Two properties of the executable decoder drive the design. (P1) The GPCA/KTNS decoder is prefix-monotone: the cost of the first `k` positions depends on the prefix alone, so partial sequences have exact costs and can be extended incrementally (`ipmtc_fast.GPCAState`). (P2) The cost of a machine sequence is invariant under reversal, and the raw tool demand is a constant of the instance, so minimising insertions is the same as maximising retention. PR-EO v2 (prefix-reusable extremal optimisation) keeps one sequence per machine, builds initial solutions by three constructions (regret insertion, path cover over tool-overlap, Hamiltonian tour), improves them with an exact descent (Or-opt / 2-opt with exact prefix-state costs, compiled in `ipmtc_kernel.c`), moves jobs between machines (`migrate`, `reassign`), re-cuts a machine order with an exact minimax split recurrence (`exact_split`), and escapes with an EO rank-power kick (`eo_kick`, exponent `tau`). Restarts choose among five arms (`regret`, `cover`, `tour`, `incumbent`, `pool`) with a UCB1 bandit. One run is a cooperating pool of walkers sharing an incumbent and a signature-deduplicated elite pool (`ipmtc_pool.py`).

## Files

| file | role |
|---|---|
| `ipmtc_core.py` | `IPMTCInstance`, `load_instance` (PMTC format), `gpca_switches` (literal port of the authors' `IPMTC.cpp` decoder), `machine_cost`, `evaluate_sequences`, `validate_sequences`, `flatten`/`unflatten` (machine lists ↔ permutation + cuts), `segment_cost_table`, `optimal_contiguous_cuts`, `processing_lower_bound`, `write_solution`, `write_oracle_input` (validator format) |
| `ipmtc_fast.py` | `GPCAState` (incremental decoder state), `sequence_cost`, `prefix_costs`, `exact_split` (exact minimax cut recurrence), `ToolGeometry`/`build_geometry` (tool-overlap candidate lists), `machine_floor`, `distinct_tool_floor` |
| `ipmtc_kernel.c` | compiled inner loop: reference decode, exact Or-opt/2-opt descent, cheapest insertion |
| `ipmtc_ckernel.py` | builds the kernel on first import (`cc`/`gcc`/`clang`/`ziglang`, `-O3 -march=native`), names the binary after the host, caches a `.build.json`, and refuses to enable it unless `selftest` reproduces the Python decoder on random sequences; `diagnose()` |
| `ipmtc_preo2.py` | **PR-EO v2**: `DEFAULTS`, `Bandit` (UCB1 over `ARMS`), `Solution`, `Builder` (`seed_partition`, `order_machine`, `tour`, `path_cover`, `build_regret`, `build_from_cover`, `build_from_tour`), `descend_sequence`, `intra_descent`, `migrate`, `reassign`, `exact_resplit`, `eo_kick`, `signature`, `solve`, `solve_parallel` |
| `ipmtc_pool.py` | `Hooks` (publish/offer/adopt against the shared incumbent and pool), `_walker`, `solve_pool(instance, budget, run_seed, workers)`; `RESTART_P`, `POOL_CAP`, `POLL_SECONDS` |
| `ipmtc_pt_reference_ii.py` | reads the published PT runs (`calmels_pt_git/PT-FMS/IPMTC/result`) and writes `reference/pt_reference_ipmtc_ii.csv` and `reference/pt_budgets_ipmtc_ii.csv` |
| `ipmtc_final_campaign.py` | campaign driver: inventory of the 1440 instances (cached in `reference/.inventory_ipmtc_ii.csv`), smoke selection, PT-matched budgets, run-major order, resumption, protocol manifest, re-evaluation of every schedule, `instance_summary.csv` / `group_summary.csv` |
| `ipmtc_table.py` | aggregation by benchmark group (S*, μ per `(m, n, l)` group, 24 groups, against the published PT values) from `results/ipmtc/opus5/full_44w_xeon/ipmtc_10runs` and `ipmtc_10runs_200jobs` |
| `test_ipmtc.py` | property tests (reversal invariance, prefix monotonicity, cut recurrence) |
| `test_ipmtc_oracle.py` | differential test of the Python decoder against the compiled `harness2` (`validator_PT/harness2.exe` if present, else `validator_PT/harness2`) |
| `reference/` | PT reference and budget CSVs |

## Parameters (`ipmtc_preo2.DEFAULTS`, fixed a priori; `params_file: a-priori`, `use_prior: False` in the campaign manifest)

| parameter | value | role |
|---|---|---|
| `stall_restart` | 40 | rounds without gain before a restart |
| `tau` | 1.4 | EO rank exponent of the kick |
| `seed_box` | 0.04 | share of the budget per multi-start polish |
| `round_box` | 0.015 | share of the budget per polish round |
| `resplit_period` | 6 | exact cut recurrence every k kicks |
| `regret_noise` | 0.35 | noise of the regret construction on restart |
| `bandit_c` | √2 | UCB1 exploration weight |

`ipmtc_pool.py`: `RESTART_P = {incumbent: 0.20, pool: 0.30}`, `POOL_CAP = 24`. A one-factor sweep on 18 instances of the 144-instance calibration sample (chosen by a fixed rule) adopted none of the 12 alternative levels (record: `results/ipmtc/opus5/full_44w_xeon/constant_selection`; script: `hardware_experiments/calibration_sensitivity/select_constants.py`). The `--use-prior` option of the driver needs `ipmtc_prime_bandit.py`, which is not part of this repository (it was never used in a reported campaign); leave it off.

## How to run

```bash
pip install ziglang           # only if no C compiler is on PATH
cd opus5x_fable5x/ipmtc
python ipmtc_ckernel.py       # expects "compiled kernel ACTIVE" and "selftest ... PASS"
python test_ipmtc.py
python ipmtc_pt_reference_ii.py   # once, if reference/*.csv need rebuilding

# smoke (seconds)
python ipmtc_final_campaign.py --select smoke --runs 1 --workers 2 --scale 0.02 --limit 2 --sizes 50 --out ../../results/smoke/ipmtc_smoke

# campaign (Xeon, 44 walkers); both parts complete
python ipmtc_final_campaign.py --sizes 50,100 --workers 44        # -> results/ipmtc/opus5/full_44w_xeon/ipmtc_10runs (complete)
python ipmtc_final_campaign.py --sizes 200 --workers 44 --out ../../results/ipmtc/opus5/full_44w_xeon/ipmtc_10runs_200jobs   # -> ipmtc_10runs_200jobs (complete)
python ipmtc_final_campaign.py --report [--out ...]
python ipmtc_table.py
```

Protocol: 1440 instances × 10 runs, one run at a time with 44 walkers, budget per run = mean elapsed time of the ten published PT runs of the same stratum, seed of run `r` = `20260801 % 100000 + r`, run-major order. Output: one JSON per (instance, run), `protocol.json`; re-running resumes. The driver refuses to start without the compiled kernel and refuses `--select smoke` / `--scale != 1` into the campaign directory. There is no `--dry-run`; `--limit N` bounds a rehearsal. `--select evaluation` restricts a run to the 144 instances of `evaluation_instances/ipmtc/manifest_ipmtc.csv` and `--select calibration` to those of `calibration_instances/ipmtc/manifest_ipmtc.csv` (selection only, see `CODE_PROVENANCE.md`). The hardware experiment (`hardware_experiments/README.md`) re-runs only the PT of the authors on the Xeon over the evaluation sample; the PR-EO v2 values it is compared with are those of this campaign.

## Validating a schedule

Each result JSON stores `machine_schedules`, a list of dicts (`machine`, `jobs`, `processing`, `switches`, `completion`); the job sequences are `[m["jobs"] for m in j["machine_schedules"]]`. `ipmtc_core.write_oracle_input` writes the three-line format (permutation, cut start, cut end) read by `harness2`, our wrapper around the authors' `IPMTC::evaluate` (the authors' `mainIPMTC.cpp` is the PT's own `main`, not a checker):

```bash
cd validator_PT && g++ -O2 -o harness2 harness2.cpp example/RCPMS.cpp example/IPMTC.cpp example/SSP.cpp && cd ../opus5x_fable5x/ipmtc
python3 -c "import json,sys; from ipmtc_core import load_instance, write_oracle_input; j=json.load(open(sys.argv[1])); write_oracle_input(sys.argv[3], [m['jobs'] for m in j['machine_schedules']], load_instance(sys.argv[2]))" ../../results/ipmtc/opus5/full_44w_xeon/ipmtc_10runs/instanceLarge100_m=3_n=50_l=40_c=30_s=0_r1.json ../../calmels_pt_git/PT-FMS/IPMTC/instance/ipmtc-ii/50jobs/instanceLarge100_m=3_n=50_l=40_c=30_s=0.PMTC sol.txt
../../validator_PT/harness2 ipmtc ../../calmels_pt_git/PT-FMS/IPMTC/instance/ipmtc-ii/50jobs/instanceLarge100_m=3_n=50_l=40_c=30_s=0.PMTC sol.txt     # EVAL 1662 = "makespan" of the JSON
python test_ipmtc_oracle.py        # 40 random schedules against harness2 (harness2.exe or harness2 in validator_PT)
```

The `instance` field of the campaign JSONs holds the absolute path of the machine where the campaign ran (`C:\Users\...`); it is a historical record, not a path any script reads.
