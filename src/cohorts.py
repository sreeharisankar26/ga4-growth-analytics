"""Weekly acquisition cohorts.

Cohort = week (Monday start) of a user's first session in the data window;
week k = days 7k..7k+6 after that user's own first session.
Cells a cohort cannot have reached yet (data ends) are left empty, not counted as churn.
Caveat: users first seen in November may have visited before the window starts,
so 'acquisition' here means first visit observed in the window.
"""
import numpy as np
import pandas as pd


def _prep(df: pd.DataFrame) -> pd.DataFrame:
    d = df[["user_pseudo_id", "session_start_ts", "channel", "revenue_usd"]].copy()
    d["ts"] = pd.to_datetime(d["session_start_ts"], utc=True).dt.tz_localize(None)
    first = d.sort_values("ts").groupby("user_pseudo_id").agg(
        first_ts=("ts", "first"), first_channel=("channel", "first"))
    first["cohort_week"] = first["first_ts"].dt.to_period("W-SUN").dt.start_time
    # the window opens on a Sunday (1 Nov 2020): label that one-day stub by its real start date
    first["cohort_week"] = first["cohort_week"].clip(lower=d["ts"].min().normalize())
    d = d.join(first, on="user_pseudo_id")
    # weeks since the user's own first session, so week 0 is a full 7 days for everyone
    d["week_idx"] = ((d["ts"] - d["first_ts"]).dt.days // 7).astype(int)
    return d


def retention_matrix(df: pd.DataFrame, max_weeks: int = 8) -> pd.DataFrame:
    d = _prep(df)
    end = d["ts"].max()
    sizes = d.groupby("cohort_week")["user_pseudo_id"].nunique()
    active = d.groupby(["cohort_week", "week_idx"])["user_pseudo_id"].nunique().unstack(fill_value=0)
    out = pd.DataFrame(index=sizes.index)
    out["cohort_users"] = sizes
    for k in range(0, max_weeks + 1):
        col = active[k] if k in active.columns else 0
        vals = col / sizes
        # week k is fully observed for every member only if the cohort's last joiner
        # (cohort_week + 7 days) has k+1 full weeks before the data ends
        observed = (sizes.index + pd.Timedelta(days=7 * (k + 2))) <= end
        out[f"w{k}"] = np.where(observed, vals, np.nan)
    return out.reset_index()


def channel_cohort_summary(df: pd.DataFrame, weeks: int = 4) -> pd.DataFrame:
    """Per first-touch channel: users, share returning in weeks 1..weeks, revenue/user in first `weeks` weeks.
    Only cohorts with `weeks` full weeks observed are included."""
    d = _prep(df)
    end = d["ts"].max()
    eligible = d["first_ts"] + pd.Timedelta(days=7 * weeks) <= end
    d = d[eligible]
    win = d[d["week_idx"] < weeks]
    per_user = win.groupby(["user_pseudo_id", "first_channel"]).agg(
        returned=("week_idx", lambda w: int((w >= 1).any())),
        revenue=("revenue_usd", "sum"),
        sessions=("week_idx", "size"),
    ).reset_index()
    per_user["buyer"] = (per_user["revenue"] > 0).astype(int)
    g = per_user.groupby("first_channel").agg(
        users=("user_pseudo_id", "size"),
        return_rate=("returned", "mean"),
        buyer_rate=("buyer", "mean"),
        revenue_per_user=("revenue", "mean"),
        sessions_per_user=("sessions", "mean"),
    )
    return g.sort_values("users", ascending=False).reset_index()
