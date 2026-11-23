# PT of the authors on our machines

Runs the Parallel Tempering of `calmels_pt_git/PT-FMS` (sources not modified; `calmels_pt_git/README.md` says how the folder is obtained) on a 10 % sample (the evaluation samples of `evaluation_instances/` by default, or the calibration samples) with the configuration of the published runs, and compares objective and elapsed time with the published logs of the same instances. Context and costs: `../README.md`.

## Build

From the repository root, about 1.5 minutes, on Windows, Linux or macOS:

```bash
python hardware_experiments/pt_reference/build_pt.py          # g++ / clang++ if present, else the zig toolchain (pip install ziglang)
python hardware_experiments/pt_reference/build_pt.py --zig    # force the zig toolchain (the one used on our Windows machines)
bash hardware_experiments/pt_reference/build_pt.sh            # the same compile line as a bash script (g++ on Linux/MSYS2)
```

It uses the authors' compile line (`<CXX> main*.cpp ./src/*.cpp -std=c++20 -Wshadow -Wall -O3 -Wno-unused-result -lpthread`; falls back to `-std=c++17` if the compiler rejects C++20) and writes to `bin/` (git-ignored; compiler messages in `bin/*.log`). The sources use `std::function` without including `<functional>`; with a standard library that does not pull that header in indirectly (libstdc++ 13 and later) `build_pt.py` repeats the compile line with `-include functional` and says so. The sources themselves are never changed.

| binary | source | used for |
|---|---|---|
| `mainRCPMS` | `PT-FMS/RCPMS/source` | RCPMS |
| `mainIPMTC` | `PT-FMS/IPMTC/source` | IPMTC |
| `harness2` | `validator_PT` | `validate_pt_log.py` |

The binaries get `.exe` on Windows, which `run_pt.py` uses when `os.name == "nt"`; the instance copies, manifests and solution files are written with `\n` line ends on every platform. `pt_run_manifest.json` records the platform, the CPU and the SHA-256 of the binary of every series.

**Pre-flight, mandatory on each machine before any campaign** (a few seconds after the build; `../smoke_pt_campaign.py` runs all of it and ends with GO or NO-GO):

```bash
python hardware_experiments/pt_reference/run_pt.py --problem <p> --smoke --limit 1     # one short PT run -> results/smoke/pt_<p>/
python hardware_experiments/pt_reference/validate_pt_log.py results/smoke/pt_<p>/makespan/PT_*_r1.txt   # must print OK
python hardware_experiments/pt_reference/run_pt.py --problem <p> --dry-run            # plan on this machine
```

## Configurations

The PT logs record the temperatures, the number of replicas (`Temp div`), `MCL` and `PTL`, but not the other flags; those come from the start scripts and from the PT study (Almeida, Lima and Carvalho, 2025), as listed. All published logs of each folder carry the same recorded values (checked on every file used).

| problem / `--objective` | flags | published logs | evidence |
|---|---|---|---|
| RCPMS / `makespan` | `--TEMP_INIT 0.1 --TEMP_FIM 0.5 --N_REPLICAS 20 --MCL 500 --PTL 400 --TEMP_DIST 3 --MOV_TYPE 1 --MOV_FORCE 1 --TYPE_UPDATE 1 --TEMP_UPDATE 50` | `RCPMS/result/exec_1..10` | `RCPMS/start.sh`; the 2698 logs record 0.1 / 0.5 / 20 / 500 / 400; Almeida, Lima and Carvalho (2025), section 8.1 and Table B.14 (configuration 27) |
| IPMTC / `makespan` | `--TEMP_INIT 0.1 --TEMP_FIM 0.5 --N_REPLICAS 16 --MCL 400 --PTL 75000 --TEMP_DIST 1 --MOV_TYPE 1 --MOV_FORCE 1 --TYPE_UPDATE 2 --TEMP_UPDATE 20000` | `IPMTC/result/exec_1_N..exec_10_N` (the `instanceLarge*` files; `exec_k` and `exec_k_N2` hold IPMTC-I) | `IPMTC/start.sh` reads the flags from its instance list, which is not in the repository; the 14 387 `instanceLarge` logs record 0.1 / 0.5 / 16 / 400 / 75000; distribution, move, update type and rate from Almeida, Lima and Carvalho (2025), section 7.1 and Table B.12 (configuration 28: linear = 1, 2-opt = 1, match acceptance rates = 2, every 20 000 exchanges); `MOV_FORCE 1` is the default of `mainIPMTC.cpp` and the value in the authors' README example |

The published logs use Portuguese labels (`Min temperature`, `Melhor Solução`, `Maquina`) and the sources in `PT-FMS` print English labels (`Min temp`, `Best sol`, `Machine`): the published runs were made with an earlier build whose code is not in the authors' repository. The parser reads both formats.

Stopping rule: the sources end a run after `PTL` exchanges or earlier, when the best has not improved for `--STOP_PTL` exchanges (default `0.1·PTL`; IPMTC with a 1.5× extension and a 3590 s ceiling). The reference series of the experiment passes `--STOP_PTL` equal to `--PTL` (`run_pt.py --stop full`, the default), so that every run performs the `PTL` exchanges; `--stop trigger` keeps the default of the sources for the comparison series (`../README.md` discusses which of the two the published runs of each problem correspond to). The logs record the best value and the elapsed time.

Threads and replicas: every PT program starts a pool of `std::thread::hardware_concurrency()` threads (overridable with `--THREAD_USED`, which we do not pass) and schedules the replicas (20 for RCPMS, 16 for IPMTC) and their exchange and evaluation tasks on it. On the mini-PC the pool has 16 threads for 20 replicas, on the Xeon 44 threads for 16 replicas. This is how the authors' code behaves on any machine; nothing is changed.

## Run

```bash
python hardware_experiments/pt_reference/run_pt.py --problem rcpms                     # mini-PC
python hardware_experiments/pt_reference/run_pt.py --problem ipmtc                     # Xeon
```

| option | effect |
|---|---|
| `--problem {rcpms,ipmtc}` | which problem (18, 144 instances) |
| `--sample {evaluation,calibration}` | which manifest: `evaluation_instances/<problem>` (default) or `calibration_instances/<problem>` |
| `--stop {full,trigger}` | `full` (default): `--STOP_PTL` equal to `--PTL`; `trigger`: the early stop of the sources, folder suffix `_trigger` |
| `--runs N` | runs per instance (10) |
| `--machine LABEL` | folder label, default `minipc` for RCPMS and `xeon` for IPMTC; without `--machine`, the run is **refused** (exit 1) when this computer's thread count differs from the default machine's (16 / 44); with an explicit `--machine` it only warns and writes to `<sample>_instances_<LABEL>` |
| `--dry-run` | prints the plan, the first command lines and the published PT hours of the pending runs; runs nothing |
| `--smoke` | `MCL`/`PTL` reduced (RCPMS 50/20, IPMTC 50/200), output in `results/smoke/pt_<problem>/<objective>/` |
| `--limit N` | only the first N pending runs |

Each run executes in its own temporary folder (the PT writes `PT_<instance>.txt` in its working directory). The log is moved to `results/<problem>/pt/<sample>_instances_<machine>[_trigger]/<objective>/PT_<instance>_r<k>.txt`, a line is appended to `runs.csv` there (value, elapsed ms, wall seconds measured by Python), and the first run writes `pt_run_manifest.json` (flags, binary SHA-256, machine label, thread count, CPU model, platform). Order is run-major (run 1 of every instance, then run 2, ...). Re-running the same command skips the logs already present; a different configuration or machine label in an existing folder is refused.

## Parse and validate

```bash
python hardware_experiments/pt_reference/parse_pt_logs.py                   # all problems, ours + published -> results/pt_runs.csv, results/pt_summary.csv
python hardware_experiments/pt_reference/parse_pt_logs.py --files <log> ...  # just these logs (ours or published); output in results/smoke/pt_parse/ unless --out-dir is given
python hardware_experiments/pt_reference/validate_pt_log.py <log> ...        # re-evaluate the logged schedule with harness2
```

`pt_runs.csv`: one row per log (`problem, objective, instance, run, source, value, elapsed_ms, replicas, mcl, ptl, erro_sol, violations, valid, log`); `source` is `published` or the folder of the series (`evaluation_instances_minipc`, `evaluation_instances_minipc_trigger`, `evaluation_instances_xeon`, `smoke`). `pt_summary.csv`: per problem, objective, instance and source, runs / best / mean / mean elapsed seconds, the same for the published runs, and `time_ratio` = mean elapsed / published mean elapsed. `validate_pt_log.py` rebuilds the permutation and machine cuts from the `Machine`/`Maquina` lines, checks that they cover every job once, runs `harness2 rcpms|ipmtc` and compares its `EVAL` with the logged value (works on published logs too).
