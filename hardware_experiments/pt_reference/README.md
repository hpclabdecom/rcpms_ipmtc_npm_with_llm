# PT of the reference study on our machines

Runs the parallel tempering (PT) of `calmels_pt_brkga_git/PT-FMS`, built from the authors' sources without changes and with the configuration of their published runs, on the evaluation samples (`evaluation_instances/`), ten runs per instance: RCPMS-II on the mini-PC and IPMTC-II on the Xeon.

## Files

| file | content |
|---|---|
| `build_pt.sh`, `build_pt.py` | build the PT programs and `harness2` into `bin/` with the authors' compile line (`g++ main*.cpp ./src/*.cpp -std=c++20 -Wshadow -Wall -O3 -Wno-unused-result -lpthread`) |
| `pt_common.py` | paths, configurations per problem, sample manifests, PT input conversion and log parser |
| `run_pt.py` | runs a sample, one log per run, with a run manifest (machine, binary hash, flags) |
| `parse_pt_logs.py` | collects the logs into `results/pt_runs.csv` and `results/pt_summary.csv` |
| `validate_pt_log.py` | re-evaluates the schedule of a log with `validator_PT/harness2` |

## Configurations of the published runs

| problem | flags | published logs |
|---|---|---|
| RCPMS | `--TEMP_INIT 0.1 --TEMP_FIM 0.5 --N_REPLICAS 20 --MCL 500 --PTL 400 --TEMP_DIST 3 --MOV_TYPE 1 --MOV_FORCE 1 --TYPE_UPDATE 1 --TEMP_UPDATE 50` | `RCPMS/result/exec_1..10` |
| IPMTC | `--TEMP_INIT 0.1 --TEMP_FIM 0.5 --N_REPLICAS 16 --MCL 400 --PTL 75000 --TEMP_DIST 1 --MOV_TYPE 1 --MOV_FORCE 1 --TYPE_UPDATE 2 --TEMP_UPDATE 20000` | `IPMTC/result/exec_1_N..exec_10_N` |

The flags come from the authors' start scripts (`RCPMS/start.sh`, `IPMTC/start.sh`); the temperatures, replicas, `MCL` and `PTL` recorded in the published logs agree with them.

**Stopping rule.** The sources end a run after `PTL` exchanges or earlier, when the best value has not improved for `--STOP_PTL` exchanges (default 0.1 PTL). Two series were run: `full`, with `--STOP_PTL` equal to `PTL` (all exchanges), and `trigger`, the early stop of the sources.

## Commands

```bash
bash hardware_experiments/pt_reference/build_pt.sh                                    # about 2 min
python hardware_experiments/pt_reference/run_pt.py --problem rcpms --smoke --limit 1     # one short run into results/smoke/pt_rcpms/
python hardware_experiments/pt_reference/validate_pt_log.py results/smoke/pt_rcpms/makespan/PT_*_r1.txt
python hardware_experiments/pt_reference/run_pt.py --problem rcpms --dry-run            # plan
python hardware_experiments/pt_reference/run_pt.py --problem rcpms                      # mini-PC
python hardware_experiments/pt_reference/run_pt.py --problem ipmtc                      # Xeon
python hardware_experiments/pt_reference/parse_pt_logs.py
```

Options of `run_pt.py`: `--sample {evaluation,calibration}`, `--runs`, `--machine`, `--stop {full,trigger}`, `--dry-run`, `--smoke`, `--limit`. Each run executes in its own temporary folder; the log is kept as `PT_<instance>_r<run>.txt` under `results/<problem>/pt/evaluation_instances_<machine>[_trigger]/makespan/`.
