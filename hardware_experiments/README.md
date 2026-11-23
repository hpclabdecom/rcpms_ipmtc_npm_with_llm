# Hardware experiment: the PT of the authors on the machine of each campaign

Our RCPMS and IPMTC campaigns give each run the wall clock that the PT needed on the PT authors' machine (two Xeon E5-2660 v2, 2 × 10 cores at 2.2 GHz; Almeida, Lima and Carvalho, 2025), while our solvers ran on other machines: RCPMS on the mini-PC (Ryzen 7 5700, 8 cores / 16 threads), IPMTC on the Xeon E5-2696 v4 (22 cores / 44 threads). This experiment answers one question: **what does the authors' PT, with its published configuration, reach on the same machine, the same instances and the same nominal budgets as our solver?** It re-runs the PT of `calmels_pt_git/PT-FMS` (compiled as distributed by `pt_reference/build_pt.py`) on the machine of each campaign and compares, instance by instance, the PT's objective and elapsed time there with (i) the published PT runs and (ii) our campaign values on those instances.

The experiment is deliberately minimal: one machine per problem (the machine of its campaign), the PT only. Our own solvers are not re-run: their campaign values on the evaluation instances already exist in the full campaigns (the drivers keep `--select evaluation` as a selection option). SSP-NPM is not part of it: its reference method is BRKGA+VND, compared through its published runs and through PX-EO runs at the BRKGA+VND time (`opus5x_fable5x/npm/heuristic solver/README.md`).

## Instances: the evaluation sample

`evaluation_instances/` (18 RCPMS-II and 144 IPMTC-II instances; `COMPOSITION.md`; seed 20261015) is a stratified 10 % sample, drawn with the same cells as the calibration samples from the instances that belong to **neither** our calibration sample nor the PT authors' calibration sample (`calibration_instances/`). The constants of every method were fixed on the calibration samples, so no method, ours or the PT, inspected these instances before its configuration was fixed. `python evaluation_instances/make_evaluation_split.py --check` verifies that the committed manifests, files and exclusion are the ones described.

## Design

| problem | evaluation sample | PT of the authors runs on | output | compared with |
|---|---|---|---|---|
| RCPMS | 18 (`evaluation_instances/rcpms`) | mini-PC | `results/rcpms/pt/evaluation_instances_minipc/makespan` | published `PT-FMS/RCPMS/result/exec_1..10`; BS-EO campaign `results/rcpms/fable5/full_16w_minipc/rcpms_10runs` (same machine, 16 walkers) |
| IPMTC | 144 (`evaluation_instances/ipmtc`) | Xeon | `results/ipmtc/pt/evaluation_instances_xeon/makespan` | published `PT-FMS/IPMTC/result/exec_1..10_N`; PR-EO v2 campaign `results/ipmtc/opus5/full_44w_xeon/ipmtc_10runs[_200jobs]` (same machine, 44 walkers) |

Ten runs per instance, the published PT configuration (`pt_reference/README.md`, flags and evidence per problem), run-major order, resumable. The PT's thread pool is its number of replicas (RCPMS 20, IPMTC 16), fixed by the published configuration, so the machine is the only factor varied for the PT. Each campaign uses the whole machine: one command at a time, nothing else running.

### What the comparison can and cannot say

The PT is **not** a fixed-work program, so its elapsed time here divided by the published elapsed time is not a pure hardware factor:

* *Two versions of the PT stopping rule.* The sources in `calmels_pt_git/PT-FMS` end a run after `PTL` temperature exchanges **or earlier**, when the best solution has not improved for `--STOP_PTL` exchanges (default `0.1·PTL`: `RCPMS/source/src/Node.cpp`, `IPMTC/source/src/Node.cpp`, which also keeps a 1.5× extension and a 3590 s ceiling). For RCPMS, the published elapsed times match full-`PTL` runs on the mini-PC within 25 % and are five to eight times the early-stopped ones, so the published RCPMS runs were made without the early stop. The experiment uses **`--STOP_PTL` equal to `--PTL`** (every run performs the `PTL` exchanges; folder `evaluation_instances_<machine>`) as the reference version, which gives the PT its full count of exchanges and makes the work per run fixed, and keeps the default of the sources as a second series (`run_pt.py --stop trigger`; folder `evaluation_instances_<machine>_trigger`) to show the effect of the early stop.
* *Run-to-run spread of the published times* (same instance, ten runs; `results/pt_runs.csv`): IPMTC coefficient of variation median 0.234 (max 0.411); RCPMS median 0.031 (max 0.131).
* *Build*: the published logs were written by an earlier build (Portuguese labels) than the sources in the authors' repository (`pt_reference/README.md`).
* *No work counter* in the logs (neither the number of exchanges executed nor the exchange of the best), so their time cannot be normalised per exchange.

What the experiment delivers is therefore: the distribution of the PT's objective on our machine under its published configuration, per instance (ten runs against the ten published runs), and the comparison of our solver with the PT **on the same machine and instances**, which removes the hardware difference from the main comparison for these instances. Compare distributions, not points: per instance, a rank test between the ten runs of each method and the per-instance median ratio, rather than a single mean. The elapsed-time ratio is reported as context, with the caveats above.

## Cost (published PT wall clock of the runs; the time here is this value times the unknown ratio)

| machine | problem | runs | published hours |
|---|---|---|---|
| mini-PC | PT RCPMS | 180 | 8.8 |
| Xeon | PT IPMTC | 1,440 | 177.8 |

## Pre-flight (mandatory on each machine) and campaign commands

Python ≥ 3.10 and a C++ compiler: on Windows `pip install ziglang` gives a self-contained toolchain and nothing else is needed; on Linux/macOS g++ or clang++ also work. From the repository root:

```bash
python setup_external.py                                     # once: the PT repository in calmels_pt_git/ (calmels_pt_git/README.md)
pip install ziglang                                          # once per machine (Windows); skip if g++/clang++ is installed
python hardware_experiments/pt_reference/build_pt.py        # once per machine, ~2 min; writes pt_reference/bin/*.exe (Windows) or bin/* (Linux)
python hardware_experiments/smoke_pt_campaign.py            # pre-flight: sample check, binaries, one short PT per problem, log validation, plan; prints GO / NO-GO
python hardware_experiments/smoke_pt_campaign.py --plan     # the same without running the PT
```

`smoke_pt_campaign.py` detects the machine from its hardware thread count (16 → mini-PC, 44 → Xeon), rebuilds `results/smoke/pt_<problem>/` from scratch, runs `run_pt.py --smoke --limit 1` for the problem of the machine, re-evaluates the smoke schedule with `harness2`, runs the `--dry-run` of the campaign command (pending runs, published hours) and `parse_pt_logs.py` / `analyze_hardware.py` on the smoke logs. It ends with GO or NO-GO and the campaign commands for that machine.

The campaign of a machine is one command, `run_pt_campaign.py`, which runs the items the machine owes (mini-PC: RCPMS makespan; Xeon: IPMTC makespan), skips the logs already on disk, retries a crashed `run_pt.py` up to five times, refuses a second copy on the same machine (lock file) and appends its progress to `results/pt_campaign_<machine>.log`. Stop it and run it again at any time; it resumes.

```bash
python hardware_experiments/run_pt_campaign.py --dry-run   # plan and published hours
python hardware_experiments/run_pt_campaign.py             # the campaign
python hardware_experiments/run_pt_campaign.py --status    # progress
```

The items can also be run one by one with `pt_reference/run_pt.py --problem rcpms` (mini-PC) and `--problem ipmtc` (Xeon). `run_pt.py` labels the folder with the machine of the problem and **refuses** to start when the computer's thread count does not match that machine; `--machine <label>` overrides this only for a deliberate run elsewhere, which is outside this campaign. Every command resumes from what is on disk.

## Our solver at the time of the early-stopped PT

Where the early-stopped PT needs substantially less time than the published allowances of our campaigns (RCPMS on the mini-PC: 0.17 of the published time), our solver is re-run on the evaluation sample with, as allowance, the mean elapsed time of the PT early-stop series on each instance, on the same machine, ten runs per instance. The campaign drivers take the allowance from `results/pt_summary.csv` (`--budget-series <series>`), refuse to write into a campaign folder, and record the allowance and its source in the protocol manifest and in every run record (`budget_source`). `analyze_hardware.py` reads these folders as the configuration `early_stop_time` and compares them with the PT early-stop series; `hardware_tables.py` adds the row to the per-problem table.

| problem | PT early-stop series | our solver, folder | command (from the repository root, nothing else running) |
|---|---|---|---|
| RCPMS | `results/rcpms/pt/evaluation_instances_minipc_trigger` | `results/rcpms/fable5/pt_early_stop_time_16w_minipc/bseo` and `cem` | `cd opus5x_fable5x/rcpms && python rcpms_final_campaign.py --select evaluation --budget-series evaluation_instances_minipc_trigger --workers 16 --out ../../results/rcpms/fable5/pt_early_stop_time_16w_minipc/bseo` (≈ 1.8 h; idem `--method cem --out .../cem`) |

## Results

Tables in `results/hardware_tables.md` (`hardware_tables.py`).

RCPMS on the mini-PC, complete. Reference version (full `PTL`, `evaluation_instances_minipc`): PT elapsed time 1.24× the published one (20 replica threads on 16 hardware threads; 10.6 h against 9.0 h), PT here vs published 0/15/3 (best values lower/equal/higher), +0.039 % (means +0.020 %), BS-EO vs PT here 5/13/0, −0.121 % (means −0.344 %). Early stop of the PT sources (`evaluation_instances_minipc_trigger`): elapsed time 0.17×, 1/14/3 (+0.065 %; means +0.295 %), BS-EO vs this series 5/13/0 (−0.146 %); BS-EO re-run with that time as allowance (35.4 s against 168.2 s) repeats its campaign best on 18/18 instances and stays 5/13/0 (−0.146 %; means −0.593 %), CEM 17/18 and 4/14/0 (−0.126 %).

IPMTC on the Xeon: the series is not in this repository yet (`results/ipmtc/pt` is added when it is complete).

## Analysis

```bash
python hardware_experiments/pt_reference/parse_pt_logs.py     # PT logs (ours and published) -> results/pt_runs.csv, results/pt_summary.csv
python hardware_experiments/analyze_hardware.py                # -> results/hardware_summary.csv and the comparison printed
python hardware_experiments/hardware_tables.py                 # -> results/hardware_tables.md (per problem; per instance RCPMS; per cell IPMTC)
```

`analyze_hardware.py` (standard library only) writes one row per problem, objective and evaluation instance with: the published PT runs (runs, best, mean, mean elapsed seconds); the PT on the campaign machine (`pt_here_*`, `pt_time_ratio` = our mean elapsed / published mean elapsed); and our campaign on that instance (`ours_campaign_*`: runs, best, mean, coefficient of variation, mean wall seconds). It prints the coverage of every series, the geometric mean of the PT time ratio per problem, and three pairwise comparisons over the evaluation instances: PT here vs PT published, **our campaign vs PT here (same machine, the comparison to report)** and our campaign vs PT published, each as the mean relative difference of per-instance best and mean values and the count of instances with lower / equal / higher best. With empty PT folders it prints what is missing and still writes the table. `--sample calibration` reads the calibration manifests instead; `--include-smoke` reads the smoke folders. `results/pt_*.csv` and `results/hardware_summary.csv` hold the published PT runs of the evaluation samples and the series available when they were generated (one published RCPMS log of the sample is missing in the PT repository: 179 of 180 runs).

## Significance tests of the main campaigns (`significance_tests.py`)

Standard library only; runs on any machine that has `results/` (our campaign JSONs) and `calmels_pt_git/PT-FMS` (the published PT logs):

```bash
python hardware_experiments/significance_tests.py                    # all problems vs the published runs of the reference method -> results/significance/published/
python hardware_experiments/significance_tests.py --problem ipmtc    # one problem
python hardware_experiments/significance_tests.py --reference here   # RCPMS and IPMTC vs the PT re-run on our machines (evaluation sample) -> results/significance/here/
```

Instances are the unit of analysis. Per comparison (BS-EO, BS-EO+CEM, CE-BCF, PA+VND, PT/AC vs the published PT on RCPMS-II; PR-EO v2 vs the published PT on IPMTC-II; PX-EO vs the published BRKGA+VND runs on SSP-NPM-II, makespan and total flow time; BS-EO+CEM vs BS-EO) it writes one CSV with a row per instance (best and mean of each method, relative differences, two-sided Mann-Whitney U on the two sets of runs with Holm correction) and, in `summary.md` / `summary.csv`, the paired tests across instances: Wilcoxon signed-rank on per-instance best and mean values (Pratt zeros, tie-corrected normal approximation, two-sided and one-sided), exact sign test, paired sign-flip permutation test on the mean relative difference (20,000 permutations, fixed seed), a percentile bootstrap 95 % interval of that mean (10,000 resamples of instances), counts of instances lower / equal / higher, and the number of instances individually significant.

## Files

| file | role |
|---|---|
| `smoke_pt_campaign.py` | pre-flight of the campaign on this machine (above) |
| `run_pt_campaign.py` | the campaign of this machine as one resumable command (above) |
| `pt_reference/build_pt.py` | compiles the two PT programs of `calmels_pt_git/PT-FMS` and `harness2` into `pt_reference/bin/` (git-ignored) with g++, clang++ or the `ziglang` toolchain, on Windows without MSYS2; the sources are compiled as distributed (empty `omp.h` and a `bits/stdc++.h` stand-in are supplied to toolchains that lack them, since no OpenMP symbol is used) |
| `pt_reference/build_pt.sh` | the same compile line as a bash script (g++ on Linux/MSYS2) |
| `pt_reference/pt_common.py` | repository root, manifests of the evaluation and calibration samples, the published PT configurations with the evidence for each, paths of the published logs, PT log parser |
| `pt_reference/run_pt.py` | runs the PT on a sample (`--sample evaluation`, default, or `calibration`): one temporary folder per run, log moved to `results/<problem>/pt/<sample>_instances_<machine>/<objective>/PT_<instance>_r<k>.txt`, `runs.csv` and `pt_run_manifest.json` (flags, binary hash, CPU, platform, sample, manifest) next to the logs; resumable |
| `pt_reference/parse_pt_logs.py` | PT logs → `pt_runs.csv` and `pt_summary.csv` (per instance and source: runs, best, mean, mean elapsed; published best/mean/elapsed; time ratio) |
| `pt_reference/validate_pt_log.py` | re-evaluates the schedule written in a PT log with `harness2` |
| `analyze_hardware.py` | builds `results/hardware_summary.csv` and prints the comparisons |
| `hardware_tables.py` | `results/hardware_tables.md` |
| `significance_tests.py` | paired tests of our solvers against the published runs of the reference methods over the full benchmarks (above) |
| `calibration_sensitivity/` | a different question — the sensitivity of our methods to the calibration sample — with its own README |

The configuration of each PT run and the evidence behind it are in `pt_reference/README.md`.
