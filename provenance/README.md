# Development records

Dated records of the development, kept as written. They support the dated example of Supplementary Section H.

| file | date | content |
|---|---|---|
| `REVISAO_TECNICA_SOURCE.md` | 6 August 2026 | technical review of the RCPMS and IPMTC sources by a Claude model in a session separate from the development sessions (in Portuguese) |
| `REVISAO_TECNICA_RESPOSTA.md` | 6 August 2026 | response to the review: each finding reproduced in the code, classified and acted on (in Portuguese) |

The two documents refer to the development layout: `source/rcpms` and `source/ipmtc` are `opus5x_fable5x/rcpms` and `opus5x_fable5x/ipmtc` in this repository.

## What the review checked and found

* It compared the RCPMS bound L_struct = min(C0, L1) with exhaustive enumeration on 24 small instances, where the bound never exceeded the global optimum, and C0 with exact enumeration of the unfragmented class, where the two coincided (Section 1 of the review).
* It found that the subset-sum routine `best_subset` treated job 0 as an end marker and could return a subset whose sum differed from the reported sum (finding P0.1).

The response reproduced the defect, showed that the objective values were unaffected (every candidate is decoded and evaluated in full; the 1,200 runs archived at that date were re-evaluated without divergence), corrected the routine, and set the archived runs aside as an earlier version.

## State of the findings in the released code

| finding | released code |
|---|---|
| P0.1, subset-sum reconstruction | `opus5x_fable5x/rcpms/solver_v2.py`, `best_subset`: reconstruction by parent pointers and a consistency check that raises an exception |
| P0.2, reduced or rescaled runs written into a campaign folder | `guard_output` in `rcpms_final_campaign.py` and `ipmtc_final_campaign.py` refuses them |
| P1.1, PT references with fewer than ten runs | two RCPMS-II and ten IPMTC-II instances; the comparison by instance uses the complete series and reports the effect of the others (`results/archived_by_instance`) |
| P1.2, wall-clock allowance exceeded | every run record stores `wall_seconds` and `overrun_pct` |
| P1.3, worker failures | `bseo_par.py` and `ipmtc_pool.py` check the exit code of every worker |
| P2.5, condition always true in the CEM sampler | removed from `bseo_cem.py` |

The reported RCPMS campaigns ran with the corrected routine: the protocol manifests `results/rcpms/fable5/full_16w_minipc/rcpms_10runs/protocol.json` and `rcpms_10runs_cem/protocol.json` record SHA-256 `5d77da5b7b4a02b0` for `solver_v2.py`, the hash of the corrected development file. `CODE_PROVENANCE.md` relates the hashes recorded in the manifests to the released files.
