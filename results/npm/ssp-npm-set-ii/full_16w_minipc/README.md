# SSP-NPM-II — PX-EO (`pxeo6`), the full campaign on the mini-PC

| folder / file | content |
|---|---|
| `makespan/` | 480 instances × 10 runs under makespan: 4800 `px-eo6_<instance>_r<u>.json` + `protocol_px-eo6.json` (hash `7ead15c99c33a203`) |
| `tft/` | the same under total flow time: 4800 JSONs + `protocol_px-eo6.json` (hash `4314ef9a9bbffc84`) |

Protocol: 16 walkers, fixed wall-clock allowance per class (`campanha_setII.py`: the class mean running times of an unpublished method of our group for the same problem, fixed before the campaign), master seed 20260910 (run `u` seeds `20260910 % 100000 + u`, walker `w` of run `r` seeds `10^4·r + w`), no startup discount; makespan closed 30 Sep 2026, TFT 13 Oct 2026 (Python 3.14.5, Windows AMD64). Aggregates: `python gera_tabela_setII.py --obj fmax` (`opus5x_fable5x/npm/heuristic solver`; idem `tft`) re-evaluates every run (4800 of 4800) and prints the comparison by class with the BRKGA+VND values, the comparison by instance with the published BRKGA+VND runs (`opus5x_fable5x/npm/reference/brkga_por_instancia.csv`), the ratio of the BRKGA+VND time to the allowance and the union-tight regime of the recorded solutions. Headline figures against BRKGA+VND: makespan −1.83 % in S* and −2.21 % in μ by class, −2.97 % by instance on best values (263 better / 216 equal / 1 worse of 480), with the BRKGA+VND time 9.8 times the allowance in total; TFT −4.79 % / −6.22 % by class, −3.80 % by instance (467 / 13 / 0), 6.0 times.
