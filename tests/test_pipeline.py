import numpy as np
import pandas as pd
import pytest

from src import attribution, cohorts, experiment, funnel
from src.channels import channel


def _sessions(rows):
    cols = ["user_pseudo_id", "session_start_ts", "channel", "did_purchase", "revenue_usd"]
    df = pd.DataFrame(rows, columns=cols)
    df["session_start_ts"] = pd.to_datetime(df["session_start_ts"], utc=True)
    return df


def test_channel_mapping():
    assert channel("google", "organic") == "Organic Search"
    assert channel("(direct)", "(none)") == "Direct"
    assert channel("google", "cpc") == "Paid Search"
    assert channel("<Other>", "<Other>") == "Unknown"
    assert channel("x", "(data deleted)") == "Unknown"
    assert channel(None, None) == "Unknown"


def test_paths_stop_at_first_purchase():
    df = _sessions([
        ("a", "2020-11-01", "Organic Search", 0, 0),
        ("a", "2020-11-02", "Paid Search", 1, 50),
        ("a", "2020-11-03", "Direct", 1, 70),  # after first purchase: excluded
        ("b", "2020-11-01", "Direct", 0, 0),
    ])
    p = attribution.build_paths(df).set_index("user_pseudo_id")
    assert p.loc["a", "path"] == ("Organic Search", "Paid Search")
    assert p.loc["a", "value"] == 50
    assert p.loc["b", "converted"] == 0


def test_heuristic_credit_sums_to_conversions():
    df = _sessions([
        ("a", "2020-11-01", "Organic Search", 0, 0), ("a", "2020-11-02", "Paid Search", 1, 40),
        ("b", "2020-11-01", "Direct", 1, 10), ("c", "2020-11-01", "Referral", 0, 0),
    ])
    h = attribution.heuristic(attribution.build_paths(df))
    for m in ["first_touch", "last_touch", "linear"]:
        assert h[h.model == m]["conversions"].sum() == pytest.approx(2)
        assert h[h.model == m]["revenue"].sum() == pytest.approx(50)


def test_markov_equals_last_touch_for_single_session_paths():
    rng = np.random.default_rng(0)
    rows = []
    for i in range(3000):
        ch = rng.choice(["A", "B", "C"], p=[0.5, 0.3, 0.2])
        conv = int(rng.random() < {"A": 0.02, "B": 0.05, "C": 0.1}[ch])
        rows.append((f"u{i}", "2020-11-01", ch, conv, 10.0 * conv))
    paths = attribution.build_paths(_sessions(rows))
    m = attribution.markov(paths, n_boot=5).set_index("channel")["share"]
    last = attribution.heuristic(paths).query("model == 'last_touch'").set_index("channel")["conversions"]
    np.testing.assert_allclose(m.sort_index(), (last / last.sum()).sort_index(), atol=1e-9)


def test_strict_funnel_is_monotone():
    df = pd.DataFrame({
        "did_view_item": [1, 1, 0, 1], "did_add_to_cart": [1, 0, 1, 1],
        "did_begin_checkout": [1, 0, 1, 0], "did_purchase": [1, 0, 1, 1],
    })
    t = funnel.funnel_table(df)
    assert list(t["sessions"]) == [4, 3, 2, 1, 1]
    assert (np.diff(t["sessions"]) <= 0).all()


def test_retention_censors_unobserved_weeks():
    df = _sessions([
        ("a", "2021-01-25", "Direct", 0, 0),  # last cohort: later weeks not observable
        ("b", "2020-11-02", "Direct", 0, 0), ("b", "2020-11-10", "Direct", 0, 0),
        ("c", "2021-01-31", "Direct", 0, 0),
    ])
    r = cohorts.retention_matrix(df, max_weeks=3).set_index("cohort_week")
    assert np.isnan(r.loc[pd.Timestamp("2021-01-25"), "w1"])
    assert r.loc[pd.Timestamp("2020-11-02"), "w1"] == 1.0


def test_mde_shrinks_with_duration():
    m = experiment.mde_by_weeks(0.1, 5000)
    assert (np.diff(m["mde_relative"]) < 0).all()
    w = experiment.weeks_for_lift(0.1, 5000)
    assert (np.diff(w["weeks_needed"]) < 0).all()


def test_self_referral_inherits_previous_touch():
    df = _sessions([
        ("a", "2020-11-01", "Organic Search", 0, 0), ("a", "2020-11-02", "Self-referral", 1, 30),
        ("b", "2020-11-01", "Self-referral", 1, 20),
    ])
    p = attribution.build_paths(df).set_index("user_pseudo_id")
    assert p.loc["a", "path"] == ("Organic Search", "Organic Search")
    assert p.loc["b", "path"] == ("Direct",)
    assert channel("shop.googlemerchandisestore.com", "referral") == "Self-referral"
