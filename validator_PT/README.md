# Validator of the PT authors

C++ evaluation code released by the Parallel Tempering authors under the GNU GPL v2 or later (header of `mainIPMTC.cpp`; folder `validador/validador` of the working project; sources unchanged, the authors' pre-built binaries and IDE file were removed — everything is rebuilt with the commands below). `example/RCPMS.cpp`, `example/IPMTC.cpp` and `example/SSP.cpp` are the reference evaluators of the three problems (`RCPMS::evaluate`, `IPMTC::evaluate` with GPCA/KTNS, `SSP::evaluate`); `include/` holds the PT API headers they depend on; `instances/` holds small example instances; `start.sh` is the authors' example command line. `mainRCPMS.cpp` is the authors' reader of their own result-log format (`simulation_run ... makespan :`), `mainIPMTC.cpp` and `mainSSP.cpp` are the `main` programs that run the PT itself — none of the three validates a schedule written by us. The only checker for our result files is **`harness2.cpp`**, a wrapper we wrote around the same evaluators: it reads a three-line solution file and prints one line, `EVAL <value>`. The Python evaluators of this repository (`rcpms_core.evaluate`, `ipmtc_core.gpca_switches`) are literal ports of `example/RCPMS.cpp` and `example/IPMTC.cpp` and are checked against `harness2`.

## Build (any platform with g++, ~5 s)

```bash
cd validator_PT
g++ -O2 -o harness2 harness2.cpp example/RCPMS.cpp example/IPMTC.cpp example/SSP.cpp    # harness2.exe on Windows (MinGW/MSVC)
```

## Solution file format

Three lines of space-separated integers: the permutation of the jobs (0-based), the start position of each machine's segment, and the end position (exclusive) of each segment — the PT authors' encoding. Every RCPMS result JSON stores these three lists as `permutation`, `cut_start`, `cut_end`; IPMTC JSONs store `machine_schedules` (a list of dicts, `jobs` = the sequence of each machine), which `ipmtc_core.write_oracle_input` converts.

```bash
# RCPMS: from a run JSON to the three-line file
python3 -c "import json,sys; j=json.load(open(sys.argv[1])); open(sys.argv[2],'w').write('\n'.join(' '.join(map(str,j[k])) for k in ('permutation','cut_start','cut_end'))+'\n')" <run.json> sol.txt
./harness2 rcpms <instance file> sol.txt          # prints EVAL <makespan>; must equal "makespan" of the JSON
# IPMTC: run from opus5x_fable5x/ipmtc
python3 -c "import json,sys; from ipmtc_core import load_instance, write_oracle_input; j=json.load(open(sys.argv[1])); write_oracle_input(sys.argv[3], [m['jobs'] for m in j['machine_schedules']], load_instance(sys.argv[2]))" <run.json> <instance.PMTC> sol.txt
../../validator_PT/harness2 ipmtc <instance.PMTC> sol.txt     # prints EVAL <makespan>; must equal "makespan" of the JSON
./harness2 ssp <instance> sol.txt                  # single-machine SSP (one line, the job order): EVAL <switches>
```

Checked on this repository: `bseo_RCPMS_Instance_100_m=6_n=200_t=11_r1.json` → `EVAL 1117` = `makespan`; `instanceLarge100_m=3_n=50_l=40_c=30_s=0_r1.json` → `EVAL 1662` = `makespan`. `opus5x_fable5x/ipmtc/test_ipmtc_oracle.py` runs `harness2` (or `harness2.exe`) on 40 random schedules and compares with the Python port. The SSP-NPM (non-identical machines) instances are not covered by this validator; their schedules are re-evaluated by the independent Python evaluator `fable_eval.py` and compared with Calmels' MILP values.
