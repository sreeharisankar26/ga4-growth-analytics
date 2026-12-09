"""Experiment sizing for a test on the weakest funnel step.

Two-sided two-proportion z-test, 50/50 split, alpha=0.05, power=0.80 by default.
Uses Cohen's h with statsmodels' NormalIndPower.
"""
import numpy as np
import pandas as pd
from statsmodels.stats.power import NormalIndPower

POWER = NormalIndPower()


def _h(p1, p2):
    return 2 * np.arcsin(np.sqrt(p2)) - 2 * np.arcsin(np.sqrt(p1))


def _p_from_h(p1, h):
    return np.sin(np.arcsin(np.sqrt(p1)) + h / 2) ** 2


def mde_by_weeks(baseline: float, eligible_per_week: float, weeks=range(1, 9),
                 alpha=0.05, power=0.8) -> pd.DataFrame:
    rows = []
    for w in weeks:
        n_arm = eligible_per_week * w / 2
        h = POWER.solve_power(effect_size=None, nobs1=n_arm, alpha=alpha, power=power, ratio=1.0)
        p2 = _p_from_h(baseline, h)
        rows.append({"weeks": w, "n_per_arm": int(n_arm), "mde_abs_pp": 100 * (p2 - baseline),
                     "mde_relative": (p2 - baseline) / baseline})
    return pd.DataFrame(rows)


def weeks_for_lift(baseline: float, eligible_per_week: float, lifts=(0.05, 0.10, 0.15, 0.20),
                   alpha=0.05, power=0.8) -> pd.DataFrame:
    rows = []
    for L in lifts:
        p2 = min(baseline * (1 + L), 0.999)
        n_arm = POWER.solve_power(effect_size=_h(baseline, p2), nobs1=None, alpha=alpha, power=power, ratio=1.0)
        rows.append({"relative_lift": L, "target_rate": p2, "n_per_arm": int(np.ceil(n_arm)),
                     "weeks_needed": float(2 * n_arm / eligible_per_week)})
    return pd.DataFrame(rows)
