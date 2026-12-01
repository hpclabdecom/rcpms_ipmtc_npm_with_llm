# BRKGA+VND of the reference study on our machine

`run_brkga.py` builds and runs the BRKGA+VND of Soares and Carvalho (2024) from the authors' sources (`calmels_pt_brkga_git/ssp-npm`, unchanged) with their compile line (`g++ -O3 -fopenmp -march=native -std=c++11`), their parameters and their stopping rule (1000 generations, 20000 without improvement, or 3600 s). The makespan program (`delta/`) decodes with 4 threads, the TFT program (`TFT/`) with 1.

| | |
|---|---|
| instances | 48 SSP-NPM-II (two per cell, outside our development subset) and 16 SSP-NPM-I (two per group, outside the 16 of the adaptation check), `evaluation_instances/npm/` |
| input files | the authors' own instance files (`ssp-npm/instances.zip`), checked number by number against Calmels' files |
| runs | three per instance for makespan, ten for TFT |
| parallel runs | two makespan runs or eight TFT runs side by side, each pinned to its own block of logical processors |
| verification | the schedule printed by the program is re-evaluated with `fable_eval.py`; the recorded value is the re-evaluated one |
| output | `results/npm/brkga/evaluation_instances_minipc/`: one log per run and the protocol (compiler, flags, source and binary hashes) |

The campaign ran on the mini-PC under Linux (WSL2, g++ 15.2.0 as recorded in the campaign manifest), the system for which the authors wrote the programs; the TFT program built for Windows returned infeasible schedules on dense SSP-NPM-II instances. The script refuses to start on Windows.

```bash
python3 hardware_experiments/brkga_reference/run_brkga.py --plan
python3 hardware_experiments/brkga_reference/run_brkga.py --rehearsal --rebuild
python3 hardware_experiments/brkga_reference/run_brkga.py            # the campaign; resumes
python3 hardware_experiments/brkga_reference/report_brkga.py         # report_by_group.csv, report_per_instance.csv
```

PX-EO enters the comparison with the first three (makespan) or ten (TFT) runs of its campaign on the same machine (`results/npm/ssp-npm-set-ii/full_16w_minipc`); `hardware_experiments/hardware_control.py` computes the rows of the paper.
