"""Walker entry points of the PR-EO v2 ablation (ablation_preo.py).

Each function wraps the campaign walker (ipmtc_pool._walker) and, inside the walker process, switches one mechanism
of ipmtc_preo2 off before the search starts. The campaign sources are not modified: the change lives in the process
that runs the arm and nowhere else.
"""
from __future__ import annotations

import ipmtc_pool
import ipmtc_preo2

CAMPAIGN_WALKER = ipmtc_pool._walker


def _no_resplit(solution, stats, max_segment=None, force=False) -> bool:
    """Replacement of ipmtc_preo2.exact_resplit that never repartitions."""
    return False


def walker_noresplit(*args, **kwargs) -> None:
    """Campaign walker with the periodic exact repartitioning switched off."""
    ipmtc_preo2.exact_resplit = _no_resplit
    return CAMPAIGN_WALKER(*args, **kwargs)
