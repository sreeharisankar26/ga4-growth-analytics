"""One-command pipeline: data/sessions.parquet -> outputs/.

    python -m src.pipeline                       # real data
    python -m src.pipeline --input data/synthetic_sessions.parquet --out outputs_synthetic
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src import attribution, cohorts, experiment, funnel
from src.channels import add_channels

ROOT = Path(__file__).resolve().parents[1]


def load(path: Path) -> pd.DataFrame:
    if path.suffix == ".csv":  # BigQuery console export
        df = pd.read_csv(path, dtype={"user_pseudo_id": str, "session_id": "Int64", "session_source": str, "session_medium": str, "session_campaign": str, "user_first_source": str, "user_first_medium": str})
        df["session_start_ts"] = df["session_start_ts"].str.replace(" UTC", "", regex=False)
    else:
        df = pd.read_parquet(path)
    df["session_start_ts"] = pd.to_datetime(df["session_start_ts"], utc=True, format="ISO8601")
    df["revenue_usd"] = df["revenue_usd"].fillna(0.0)
    for c in ["did_view_item", "did_add_to_cart", "did_begin_checkout", "did_purchase"]:
        df[c] = df[c].fillna(0).astype(int)
    return add_channels(df)


def run(inp: Path, out: Path, n_boot: int = 200) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    df = load(inp)
    synthetic = "synthetic" in inp.name

    dq = funnel.data_quality(df)
    weeks_in_window = (df["session_start_ts"].max() - df["session_start_ts"].min()).days / 7

    # funnel
    f_all = funnel.funnel_table(df)
    f_ch = funnel.funnel_table(df, by="channel")
    f_dev = funnel.funnel_table(df, by="device_category")
    tests = pd.concat([funnel.segment_tests(df, "device_category"), funnel.segment_tests(df, "channel")])
    weak = funnel.weakest_step(f_all)
    f_all.to_csv(out / "funnel_overall.csv", index=False)
    f_ch.to_csv(out / "funnel_by_channel.csv", index=False)
    f_dev.to_csv(out / "funnel_by_device.csv", index=False)
    tests.to_csv(out / "funnel_segment_tests.csv", index=False)

    # cohorts
    ret = cohorts.retention_matrix(df)
    ch_coh = cohorts.channel_cohort_summary(df)
    ret.to_csv(out / "cohort_retention.csv", index=False)
    ch_coh.to_csv(out / "cohort_by_channel.csv", index=False)

    # attribution
    paths = attribution.build_paths(df)
    comp, mk = attribution.compare(paths, n_boot=n_boot)
    pstats = attribution.path_stats(paths)
    comp.to_csv(out / "attribution_comparison.csv", index=False)
    mk.to_csv(out / "attribution_markov.csv", index=False)
    paths.assign(path=paths["path"].map(" > ".join)).groupby(["path", "converted"]).size() \
        .reset_index(name="users").sort_values("users", ascending=False).head(200) \
        .to_csv(out / "top_paths.csv", index=False)

    # experiment sizing on weakest step
    label_to_flag = {v: k for k, v in funnel.LABELS.items()}
    entering = int(funnel.strict_flags(df)[label_to_flag[weak["from_step"]]].sum())
    per_week = entering / weeks_in_window
    mde = experiment.mde_by_weeks(weak["conversion"], per_week)
    need = experiment.weeks_for_lift(weak["conversion"], per_week)
    mde.to_csv(out / "experiment_mde.csv", index=False)
    need.to_csv(out / "experiment_weeks_needed.csv", index=False)

    summary = {
        "synthetic": synthetic,
        "input": inp.name,
        "window": [str(df["session_start_ts"].min().date()), str(df["session_start_ts"].max().date())],
        "weeks_in_window": round(weeks_in_window, 1),
        "data_quality": dq,
        "overall_session_conversion": float(df["did_purchase"].mean()),
        "revenue_total_usd": float(df["revenue_usd"].sum()),
        "weakest_step": weak,
        "weakest_step_sessions_per_week": per_week,
        "paths": pstats,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, default=float))
    write_memo(out, summary, f_all, f_dev, comp, mk, ch_coh, mde, need)
    return summary


def _pct(x, d=1):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{100 * x:.{d}f}%"


def write_memo(out, s, f_all, f_dev, comp, mk, ch_coh, mde, need):
    w = s["weakest_step"]
    dq = s["data_quality"]
    top_gain = comp.sort_values("markov_vs_last_pp", ascending=False).iloc[0]
    top_loss = comp.sort_values("markov_vs_last_pp").iloc[0]
    dev = f_dev[f_dev["step"] == w["to_step"]][["segment", "step_conv", "ci_low", "ci_high"]]
    dev_lines = "\n".join(
        f"| {r.segment} | {_pct(r.step_conv)} | {_pct(r.ci_low)} to {_pct(r.ci_high)} |" for r in dev.itertuples())
    funnel_lines = "\n".join(
        f"| {r.step} | {r.sessions:,} | {_pct(r.step_conv)} | {_pct(r.overall_conv, 2)} |" for r in f_all.itertuples())
    attr_lines = "\n".join(
        f"| {r.channel} | {_pct(r.first_touch_share)} | {_pct(r.last_touch_share)} | {_pct(r.linear_share)} | "
        f"{_pct(r.markov_share)} | {r.markov_vs_last_pp:+.1f} |" for r in comp.itertuples())
    coh_lines = "\n".join(
        f"| {r.first_channel} | {r.users:,} | {_pct(r.return_rate)} | {_pct(r.buyer_rate, 2)} | ${r.revenue_per_user:.2f} |"
        for r in ch_coh[ch_coh["users"] >= 500].itertuples())
    four = mde[mde["weeks"] == 4].iloc[0]
    banner = "> **SYNTHETIC DATA — pipeline test output only. Do not quote these numbers.**\n\n" if s["synthetic"] else ""

    memo = f"""{banner}# Google Merchandise Store: funnel, retention and channel credit
Data: GA4 obfuscated sample, {s['window'][0]} to {s['window'][1]} ({s['weeks_in_window']} weeks), {dq['sessions']:,} sessions, {dq['users']:,} users.

## Findings

**1. The largest funnel loss is {w['from_step']} to {w['to_step']}.** {_pct(w['conversion'])} of sessions make that step (95% CI {_pct(w['ci'][0])} to {_pct(w['ci'][1])}). Overall session conversion is {_pct(s['overall_session_conversion'], 2)}.

| Step | Sessions | Step conversion | Of all sessions |
|---|---|---|---|
{funnel_lines}

By device, at the {w['to_step']} step:

| Device | Step conversion | 95% CI |
|---|---|---|
{dev_lines}

**2. Channel credit depends on the model.** Moving from last-touch to Markov, {top_gain.channel} gains {top_gain.markov_vs_last_pp:+.1f} pp of conversion credit and {top_loss.channel} changes by {top_loss.markov_vs_last_pp:+.1f} pp. {_pct(s['paths']['converter_share_multi_session'])} of buyers had more than one session before buying and {_pct(s['paths']['converter_share_multi_channel'])} touched more than one channel, which bounds how far the models can disagree.

| Channel | First-touch | Last-touch | Linear | Markov | Markov − last (pp) |
|---|---|---|---|---|---|
{attr_lines}

**3. Retention and value by acquisition channel** (cohorts with 4 full weeks observed; first 4 weeks; channels with at least 500 users):

| First channel | Users | Returned in wk 1–3 | Bought | Revenue/user |
|---|---|---|---|---|
{coh_lines}

**4. Testing the weak step.** About {s['weakest_step_sessions_per_week']:,.0f} sessions a week reach {w['from_step']}. A 4-week 50/50 test can detect a relative lift of {_pct(four.mde_relative)} ({four.mde_abs_pp:+.2f} pp) at 80% power, alpha 0.05. Detecting a 10% relative lift needs {need.loc[need.relative_lift == 0.10, 'weeks_needed'].iloc[0]:.1f} weeks.

## Recommendations
<!-- Write these yourself after reading the real numbers. One action, the evidence, and how to measure it. -->
1. TODO
2. TODO
3. TODO

## Data caveats
- {_pct(dq['unknown_channel_session_share'])} of sessions have an obfuscated or missing medium and are grouped as Unknown.
- {dq['purchase_sessions_outside_strict_funnel']:,} of {dq['purchase_sessions']:,} purchase sessions ({_pct(dq['purchase_sessions_outside_strict_funnel'] / dq['purchase_sessions'])}) skip an earlier funnel step in-session; {dq['purchase_sessions_without_add_to_cart']:,} have no add_to_cart in that session, most likely because the cart was filled in an earlier visit. The strict session funnel excludes them, so in-session add-to-cart understates how carts lead to purchases.
- Sessions referred by the store's own domains are grouped as Self-referral; for attribution they inherit the user's previous channel (Direct if first).
- {dq['purchase_sessions_with_zero_revenue']:,} purchase sessions carry zero or missing revenue.
- The window is 3 months over the holiday season; users first seen in November may be returning visitors from before the window.
"""
    (out / "memo_draft.md").write_text(memo)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    _default = ROOT / "data" / ("sessions.parquet" if (ROOT / "data" / "sessions.parquet").exists() else "sessions.csv")
    ap.add_argument("--input", default=str(_default))
    ap.add_argument("--out", default=str(ROOT / "outputs"))
    ap.add_argument("--n-boot", type=int, default=200)
    a = ap.parse_args()
    s = run(Path(a.input), Path(a.out), a.n_boot)
    print(json.dumps(s, indent=2, default=float))
