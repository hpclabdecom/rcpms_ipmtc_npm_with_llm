# RCPMS: BS-EO, BS-EO+CEM and the structural certificates

Developed with Claude Fable 5 from the prompts in `prompts/prompts rcpms EN.md`.

**Problem.** Identical parallel machines process jobs; each job needs one mold, each mold exists in a single copy, and a machine that changes mold pays a setup. Objective: makespan. Benchmark: the 180 RCPMS-II instances of the PT study (`calmels_pt_brkga_git/PT-FMS/RCPMS/instance/RCPMSII`).

**Method.** Reordering jobs inside a mold block, or blocks inside a machine, leaves the makespan unchanged when every mold forms a single block. The search therefore moves blocks: a solution is a set of blocks (a mold and a subset of its jobs) placed on the machines. BS-EO combines best-improvement descent over block moves (move, re-slice, swap, reorder, merge, exact repacking of two machines, fine re-slicing) with extremal-optimization kicks that pick a candidate by power-law rank, and restarts from new packings. BS-EO+CEM samples restart structures from a cross-entropy model learned from elite local optima. Workers cooperate through a shared incumbent and elite pool.

**Certificates.** C0 is the exact optimum of the unfragmented regime (each used mold forms one block, which reduces the problem to partitioning mold workloads plus setups among the machines); L1 bounds the fragmented regime; L_struct = min(C0, L1) is a global lower bound. A schedule whose makespan equals L_struct is optimal.

## Files

| file | content |
|---|---|
| `rcpms_core.py` | instance reader and makespan evaluator (port of the PT authors' C++ evaluator) |
| `solver_v2.py` | block-structured solution, constructive packings, subset-sum slicing, base EO loop |
| `solver_v3.py` | block move set, descent, extremal kicks, restarts |
| `solver_v4.py` | exact repacking of two machines (added to the move set on import) |
| `bseo.py` | BS-EO: final move set with fine re-slicing |
| `bseo_cem.py` | cross-entropy model of BS-EO+CEM |
| `bseo_par.py` | cooperative parallel driver; `DEFAULTS` holds the configuration used in the paper |
| `rcpms_final_campaign.py` | campaign driver (budgets, seeds, resumption, protocol manifest, re-evaluation, summaries) |
| `rcpms_pt_reference_ii.py` | budgets from the PT execution logs: `reference/pt_budgets_rcpms_ii.csv` |
| `rcpms_aggregate.py` | structural values C0, L1, L_struct and the exact partition routine |
| `structural_certificates.py` | certificates of the 180 instances and the comparison with the baseline bound L_base |
| `test_rcpms_partition.py` | randomized check of the exact partition routine against brute force |
| `panel_adapter.py` | entry point used by the panel driver `rcpms_panel/panel_campaign.py` |
| `reference/` | PT budgets per group and PT reference values per instance |

## Configuration

`bseo_par.DEFAULTS`: `tau` 1.15 (EO rank exponent), `stall` 18, `lpt_noise` 0.25, `restart_incumbent` 0.20, `restart_pool` 0.30, `pool_cap` 24; CEM only: `beta` 0.70, `elite_cap` 60, `rho` 0.01, `model_update_every` 25. These are design values, retained by the one-factor screens on our development subset and on the PT authors' calibration subset (`hardware_experiments/calibration_sensitivity`).

## Commands

```bash
cd opus5x_fable5x/rcpms
python test_rcpms_partition.py
python rcpms_pt_reference_ii.py                     # rebuild reference/*.csv from the PT logs

# short run: 1 instance, 1 run, 2 workers, half of the nominal budget
python rcpms_final_campaign.py --select smoke --runs 1 --workers 2 --scale 0.5 --limit 1 --sizes 50 --out ../../results/smoke/rcpms_bseo
python rcpms_final_campaign.py --method cem --select smoke --runs 1 --workers 2 --scale 0.5 --limit 1 --sizes 50 --out ../../results/smoke/rcpms_cem

# campaign of the paper (mini-PC, 16 workers, about 85 h per method)
python rcpms_final_campaign.py --workers 16
python rcpms_final_campaign.py --method cem --workers 16 --out ../../results/rcpms/fable5/full_16w_minipc/rcpms_10runs_cem

python structural_certificates.py                   # results/rcpms/fable5/full_16w_minipc/structural_certificates_180.csv
```

Protocol: 180 instances, 10 runs each, one run at a time with 16 workers; budget of a run = PT group time; seed of run r = 20260801 mod 100000 + r. Output: one JSON per (method, instance, run) with the schedule (`permutation`, `cut_start`, `cut_end`) and its re-evaluated makespan, plus `protocol_<method>.json`. `--select calibration` and `--select evaluation` restrict a run to the development subset or to the evaluation sample of the hardware control.

## Checking a schedule with the PT authors' evaluator

```bash
cd validator_PT && g++ -O2 -o harness2 harness2.cpp example/RCPMS.cpp example/IPMTC.cpp example/SSP.cpp && cd ..
python -c "import json,sys; j=json.load(open(sys.argv[1])); open(sys.argv[2],'w').write('\n'.join(' '.join(map(str,j[k])) for k in ('permutation','cut_start','cut_end'))+'\n')" results/rcpms/fable5/full_16w_minipc/rcpms_10runs/bseo_RCPMS_Instance_100_m=6_n=200_t=11_r1.json sol.txt
validator_PT/harness2 rcpms calmels_pt_brkga_git/PT-FMS/RCPMS/instance/RCPMSII/RCPMS_Instance_100_m=6_n=200_t=11 sol.txt
```

The printed `EVAL` equals the `makespan` of the JSON record.
