# IPMTC-II, 200-job instances — complete

600 instances × 10 runs of PR-EO v2 (Opus 5), Xeon, 44 walkers, PT-matched budgets, protocol identical to `../ipmtc_10runs` (`protocol.json`, hash `b0ef594a21950e78`). Campaign finished on 22 Oct 2026: 6000 run JSONs, every schedule re-decoded by the literal port of the authors' decoder (0 mismatches), elapsed time +0.17 % of the nominal budget on average (max +0.40 %).

`instance_summary.csv` and `group_summary.csv` follow the layout of `../ipmtc_10runs` (same columns as `ipmtc_final_campaign.py --report`). Per-instance best of ten against the PT best of ten: 539 wins, 5 ties, 56 losses, mean gap −1.591 %. `../runs_index.csv` indexes all 14,400 runs of both folders.

```bash
cd opus5x_fable5x/ipmtc
python ipmtc_final_campaign.py --report --out ../../results/ipmtc/opus5/full_44w_xeon/ipmtc_10runs_200jobs   # regenerates the two CSVs
python ipmtc_table.py                                                                                      # S* and mu by benchmark group (24 groups)
```
