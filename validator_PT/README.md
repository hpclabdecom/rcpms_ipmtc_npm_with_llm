# Evaluators of the PT authors

C++ evaluation code released by the parallel-tempering authors (GNU GPL v2 or later, header of `mainIPMTC.cpp`): the problem classes in `example/` (`RCPMS.cpp`, `IPMTC.cpp`, `SSP.cpp`), the PT framework headers in `include/`, and the authors' drivers `main*.cpp`. `harness2.cpp` is our wrapper: it reads one instance and one solution file and prints the value computed by the authors' `evaluate` function.

## Build

```bash
cd validator_PT
g++ -O2 -o harness2 harness2.cpp example/RCPMS.cpp example/IPMTC.cpp example/SSP.cpp
```

## Solution file

Three lines of space-separated integers, the PT encoding: the permutation of the jobs (0-based), the start position of each machine segment, and its end position (exclusive).

```bash
./harness2 rcpms <instance> sol.txt     # prints EVAL <makespan>
./harness2 ipmtc <instance> sol.txt     # prints EVAL <makespan>
./harness2 ssp <instance> sol.txt       # single-machine SSP, one line with the job order: EVAL <switches>
```

The RCPMS records store `permutation`, `cut_start` and `cut_end`; for IPMTC records, `opus5x_fable5x/ipmtc/ipmtc_core.write_oracle_input` writes the file. `opus5x_fable5x/ipmtc/test_ipmtc_oracle.py` and `hardware_experiments/pt_reference/validate_pt_log.py` call `harness2`.
