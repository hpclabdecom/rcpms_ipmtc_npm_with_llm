"""SSP-NPM-II group data and helpers shared by the campaign drivers.

GRUPO_FMAX / GRUPO_TFT, per (m, j, t) group of 80 instances: BRKGA+VND mean of the per-instance best values, mean of
all runs and mean seconds per run (Soares and Carvalho, 2024; results/npm/brkga_published_runs.csv), and the wall-clock
allowance of one PX-EO run, in seconds. The allowances were fixed before the campaign: they are the group mean running
times of an unpublished method of our group for the same problem, which served as the time reference during development.
"""
from __future__ import annotations

import re

GRUPO_FMAX = {(4, 40, 60): (303.59, 305.26, 727.62, 107.25),
              (4, 40, 120): (608.41, 609.86, 2158.34, 97.67),
              (4, 60, 60): (445.59, 448.24, 3397.35, 182.31),
              (4, 60, 120): (894.58, 898.17, 3607.23, 149.23),
              (6, 80, 120): (861.55, 866.41, 3611.23, 436.09),
              (6, 120, 120): (1320.16, 1330.26, 3661.32, 782.05)}
GRUPO_TFT = {(4, 40, 60): (4566.71, 4658.65, 187.69, 69.31),
             (4, 40, 120): (9220.81, 9332.09, 491.68, 72.03),
             (4, 60, 60): (10531.94, 10830.26, 493.28, 113.02),
             (4, 60, 120): (21189.85, 21517.01, 1278.12, 117.41),
             (6, 80, 120): (27656.43, 28487.65, 2330.22, 367.95),
             (6, 120, 120): (67517.21, 68554.15, 3568.08, 659.23)}
BRKGA_BEST, BRKGA_MEAN, BRKGA_SECONDS, ALLOWANCE = 0, 1, 2, 3


def classe(name):
    """Return the (m, j, t) group of an instance name."""
    m, j, t = map(int, re.search(r"m=(\d+)_j=(\d+)_t=(\d+)", name).groups()); return (m, j, t)


def semente_run(master, u):
    """Seed of run u derived from the master seed."""
    return (master % 100000) + u
