"""Session funnel: session -> view_item -> add_to_cart -> begin_checkout -> purchase.

Strict funnel: a session counts at step k only if it also reached every earlier step.
GA4 events are not guaranteed to arrive in order, and some purchases have no
begin_checkout in the same session; that share is reported as a data-quality figure.
"""
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency
from statsmodels.stats.proportion import proportion_confint

STEPS = ["session", "did_view_item", "did_add_to_cart", "did_begin_checkout", "did_purchase"]
LABELS = {
    "session": "Session",
    "did_view_item": "View item",
    "did_add_to_cart": "Add to cart",
    "did_begin_checkout": "Begin checkout",
    "did_purchase": "Purchase",
}


def strict_flags(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    reached = pd.Series(True, index=df.index)
    for s in STEPS:
        if s != "session":
            reached = reached & (df[s] == 1)
        out[s] = reached
    return out


def funnel_table(df: pd.DataFrame, by: str | None = None) -> pd.DataFrame:
    flags = strict_flags(df)
    if by:
        flags[by] = df[by].values
        groups = flags.groupby(by)
    else:
        groups = [("All", flags)]
    rows = []
    for g, f in groups:
        prev = None
        for s in STEPS:
            n = int(f[s].sum())
            row = {"segment": g, "step": LABELS[s], "sessions": n}
            if prev is None:
                row.update(step_conv=np.nan, ci_low=np.nan, ci_high=np.nan)
            else:
                if prev > 0:
                    lo, hi = proportion_confint(n, prev, method="wilson")
                    row.update(step_conv=n / prev, ci_low=lo, ci_high=hi)
                else:
                    row.update(step_conv=np.nan, ci_low=np.nan, ci_high=np.nan)
            row["overall_conv"] = n / len(f) if len(f) else np.nan
            rows.append(row)
            prev = n
    return pd.DataFrame(rows)


def weakest_step(overall: pd.DataFrame) -> dict:
    t = overall.dropna(subset=["step_conv"]).reset_index(drop=True)
    i = int(t["step_conv"].idxmin())
    prev_step = overall["step"].tolist()[overall["step"].tolist().index(t.loc[i, "step"]) - 1]
    return {
        "from_step": prev_step,
        "to_step": t.loc[i, "step"],
        "conversion": float(t.loc[i, "step_conv"]),
        "ci": [float(t.loc[i, "ci_low"]), float(t.loc[i, "ci_high"])],
    }


def segment_tests(df: pd.DataFrame, by: str, min_sessions: int = 200) -> pd.DataFrame:
    """Chi-square test per funnel step: does step conversion differ across segments?"""
    flags = strict_flags(df)
    flags[by] = df[by].values
    rows = []
    for prev, cur in zip(STEPS[:-1], STEPS[1:]):
        sub = flags[flags[prev]]
        counts = sub.groupby(by)[cur].agg(["sum", "count"])
        counts = counts[counts["count"] >= min_sessions]
        if len(counts) < 2 or counts["sum"].sum() == 0:
            continue
        table = np.c_[counts["sum"], counts["count"] - counts["sum"]]
        chi2, p, dof, _ = chi2_contingency(table)
        n = table.sum()
        cramers_v = np.sqrt(chi2 / (n * (min(table.shape) - 1)))
        rows.append({
            "segment_by": by, "step": f"{LABELS[prev]} -> {LABELS[cur]}",
            "segments_tested": len(counts), "chi2": chi2, "p_value": p, "cramers_v": cramers_v,
        })
    return pd.DataFrame(rows)


def data_quality(df: pd.DataFrame) -> dict:
    purch = df["did_purchase"] == 1
    return {
        "sessions": int(len(df)),
        "users": int(df["user_pseudo_id"].nunique()),
        "purchase_sessions": int(purch.sum()),
        "purchase_sessions_without_begin_checkout": int((purch & (df["did_begin_checkout"] == 0)).sum()),
        "purchase_sessions_without_add_to_cart": int((purch & (df["did_add_to_cart"] == 0)).sum()),
        "purchase_sessions_outside_strict_funnel": int((purch & ~strict_flags(df)["did_purchase"]).sum()),
        "purchase_sessions_with_zero_revenue": int((purch & (df["revenue_usd"].fillna(0) <= 0)).sum()),
        "unknown_channel_session_share": float((df["channel"] == "Unknown").mean()),
    }
