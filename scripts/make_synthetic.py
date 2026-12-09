"""Generate a small GA4-shaped synthetic sessions table for testing the pipeline only.

Its numbers mean nothing. Outputs built from it are labelled SYNTHETIC.
    python scripts/make_synthetic.py  -> data/synthetic_sessions.parquet
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC_MED = [("google", "organic"), ("(direct)", "(none)"), ("google", "cpc"),
           ("shop.googlemerchandisestore.com", "referral"), ("<Other>", "<Other>"), ("(data deleted)", "(data deleted)")]
P_CH = [0.35, 0.25, 0.10, 0.12, 0.13, 0.05]


def main(n_users=20000, seed=7):
    rng = np.random.default_rng(seed)
    start = pd.Timestamp("2020-11-01", tz="UTC")
    rows = []
    for u in range(n_users):
        first = start + pd.Timedelta(minutes=int(rng.integers(0, 92 * 24 * 60)))
        n_sess = 1 + rng.geometric(0.6) - 1
        first_ch = rng.choice(len(SRC_MED), p=P_CH)
        dev = rng.choice(["desktop", "mobile", "tablet"], p=[0.57, 0.40, 0.03])
        t = first
        for k in range(n_sess):
            if t > pd.Timestamp("2021-01-31 23:59", tz="UTC"):
                break
            ch = first_ch if k == 0 else rng.choice(len(SRC_MED), p=P_CH)
            boost = 1.0 + 0.4 * k + (0.3 if SRC_MED[ch][1] == "cpc" else 0)
            v = rng.random() < 0.45
            a = v and rng.random() < 0.18 * boost
            c = a and rng.random() < (0.45 if dev == "desktop" else 0.30)
            p = c and rng.random() < 0.40
            stray = (not c) and a and rng.random() < 0.01  # purchase without checkout event
            purchase = p or stray
            rows.append({
                "user_pseudo_id": f"u{u}", "session_id": int(t.timestamp()),
                "session_start_ts": t, "device_category": dev, "country": "India",
                "session_source": SRC_MED[ch][0], "session_medium": SRC_MED[ch][1], "session_campaign": None,
                "user_first_source": SRC_MED[first_ch][0], "user_first_medium": SRC_MED[first_ch][1],
                "did_view_item": int(v), "did_add_to_cart": int(a), "did_begin_checkout": int(c),
                "did_purchase": int(purchase), "transactions": int(purchase),
                "revenue_usd": float(np.round(rng.lognormal(4, 0.7), 2)) if purchase else 0.0,
            })
            t = t + pd.Timedelta(hours=float(rng.exponential(24 * 6)))
    df = pd.DataFrame(rows)
    (ROOT / "data").mkdir(exist_ok=True)
    df.to_parquet(ROOT / "data" / "synthetic_sessions.parquet", index=False)
    print(f"{len(df):,} sessions, {df.user_pseudo_id.nunique():,} users")


if __name__ == "__main__":
    main()
