"""Streamlit dashboard over pipeline outputs.

    streamlit run app/dashboard.py                      # outputs/
    streamlit run app/dashboard.py -- --out outputs_synthetic
"""
import argparse
import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--out", default="outputs")
OUT = ROOT / ap.parse_args().out

st.set_page_config(page_title="GMS funnel, retention, attribution", layout="wide")
if not (OUT / "summary.json").exists():
    st.error(f"No pipeline outputs in {OUT}. Run `python -m src.pipeline` first.")
    st.stop()

S = json.loads((OUT / "summary.json").read_text())
read = lambda f: pd.read_csv(OUT / f)  # noqa: E731
GREY, ACCENT = "#9aa0a6", "#1a73e8"

if S["synthetic"]:
    st.warning("Synthetic data. These numbers test the pipeline and mean nothing.")

dq = S["data_quality"]
w = S["weakest_step"]
st.title("Google Merchandise Store: funnel, retention and channel credit")
st.caption(f"GA4 obfuscated sample, {S['window'][0]} to {S['window'][1]} · {dq['sessions']:,} sessions · "
           f"{dq['users']:,} users · session conversion {100*S['overall_session_conversion']:.2f}% · "
           f"revenue ${S['revenue_total_usd']:,.0f}")

tab_f, tab_a, tab_c, tab_e, tab_q = st.tabs(["Funnel", "Attribution", "Cohorts", "Test sizing", "Data quality"])

with tab_f:
    seg = st.radio("Split by", ["All", "Device", "Channel"], horizontal=True)
    f = {"All": read("funnel_overall.csv"), "Device": read("funnel_by_device.csv"),
         "Channel": read("funnel_by_channel.csv")}[seg]
    steps = read("funnel_overall.csv")["step"].tolist()
    f["step"] = pd.Categorical(f["step"], steps, ordered=True)
    fig = px.bar(f.sort_values("step"), x="step", y="overall_conv", color="segment", barmode="group",
                 text_auto=".1%", labels={"overall_conv": "Share of sessions reaching step", "step": ""},
                 color_discrete_sequence=[ACCENT] if seg == "All" else px.colors.qualitative.Safe)
    fig.update_layout(height=380, margin=dict(t=10, b=10), legend_title_text="", yaxis_tickformat=".0%",
                      showlegend=seg != "All")
    st.plotly_chart(fig, width="stretch")
    st.write(f"Largest loss: **{w['from_step']} → {w['to_step']}**, {100*w['conversion']:.1f}% "
             f"(95% CI {100*w['ci'][0]:.1f}–{100*w['ci'][1]:.1f}%).")
    show = f.dropna(subset=["step_conv"]).copy()
    show["step conversion"] = (100 * show["step_conv"]).round(1).astype(str) + "% (" + \
        (100 * show["ci_low"]).round(1).astype(str) + "–" + (100 * show["ci_high"]).round(1).astype(str) + ")"
    st.dataframe(show.pivot(index="segment", columns="step", values="step conversion"), width="stretch")
    st.caption("Strict funnel: a session counts at a step only if it reached every earlier step. Wilson 95% CIs.")
    t = read("funnel_segment_tests.csv")
    if len(t):
        st.dataframe(t.round({"chi2": 1, "p_value": 4, "cramers_v": 3}), width="stretch", hide_index=True)
        st.caption("Chi-square test of step conversion across segments (segments with ≥200 sessions). "
                   "Cramér's V is the effect size; with this many sessions, small p-values alone mean little.")

with tab_a:
    c = read("attribution_comparison.csv")
    long = c.melt(id_vars="channel", value_vars=["first_touch_share", "last_touch_share", "linear_share", "markov_share"],
                  var_name="model", value_name="share")
    long["model"] = long["model"].str.replace("_share", "").str.replace("_", " ")
    fig = px.bar(long, x="channel", y="share", color="model", barmode="group",
                 labels={"share": "Share of conversions", "channel": ""},
                 color_discrete_sequence=["#dadce0", "#9aa0a6", "#5f6368", ACCENT])
    fig.update_layout(height=380, margin=dict(t=10, b=10), yaxis_tickformat=".0%", legend_title_text="")
    st.plotly_chart(fig, width="stretch")
    m = read("attribution_markov.csv")
    fig = go.Figure(go.Scatter(
        x=m["share"], y=m["channel"], mode="markers", marker=dict(color=ACCENT, size=9),
        error_x=dict(type="data", symmetric=False, array=m["share_ci_high"] - m["share"],
                     arrayminus=m["share"] - m["share_ci_low"], color=GREY)))
    fig.update_layout(height=60 + 40 * len(m), margin=dict(t=10, b=10), xaxis_tickformat=".0%",
                      xaxis_title="Markov share of conversions (95% bootstrap CI)")
    st.plotly_chart(fig, width="stretch")
    p = S["paths"]
    st.write(f"{p['converters']:,} buyers. {100*p['converter_share_multi_session']:.1f}% had more than one session "
             f"before buying; {100*p['converter_share_multi_channel']:.1f}% touched more than one channel. "
             "Models can only disagree on multi-channel paths, so this share caps how different they get.")
    st.dataframe(read("top_paths.csv").head(25), width="stretch", hide_index=True)

with tab_c:
    r = read("cohort_retention.csv")
    r["cohort_week"] = pd.to_datetime(r["cohort_week"]).dt.strftime("%d %b")
    wk = [col for col in r.columns if col.startswith("w") and col != "w0"]
    fig = px.imshow(r.set_index("cohort_week")[wk], text_auto=".1%", aspect="auto", color_continuous_scale="Blues",
                    labels=dict(x="Weeks since first visit", y="Cohort week", color="Active"))
    fig.update_layout(height=520, margin=dict(t=10, b=10), coloraxis_showscale=False)
    st.plotly_chart(fig, width="stretch")
    st.caption("Share of each cohort with a session in week k. Blank cells are not yet observable, not churn.")
    ch = read("cohort_by_channel.csv")
    st.dataframe(ch.style.format({"return_rate": "{:.1%}", "buyer_rate": "{:.2%}",
                                  "revenue_per_user": "${:.2f}", "sessions_per_user": "{:.2f}"}),
                 width="stretch", hide_index=True)
    st.caption("First 4 weeks per user, cohorts with 4 full weeks observed.")

with tab_e:
    mde = read("experiment_mde.csv")
    need = read("experiment_weeks_needed.csv")
    st.write(f"Test target: **{w['from_step']} → {w['to_step']}**, baseline {100*w['conversion']:.1f}%, "
             f"about {S['weakest_step_sessions_per_week']:,.0f} eligible sessions a week, 50/50 split, "
             "alpha 0.05, power 0.80.")
    fig = px.line(mde, x="weeks", y="mde_relative", markers=True,
                  labels={"weeks": "Test duration (weeks)", "mde_relative": "Minimum detectable relative lift"})
    fig.update_layout(height=320, margin=dict(t=10, b=10), yaxis_tickformat=".0%")
    st.plotly_chart(fig, width="stretch")
    st.dataframe(need.style.format({"relative_lift": "{:.0%}", "target_rate": "{:.2%}", "weeks_needed": "{:.1f}"}),
                 width="stretch", hide_index=True)

with tab_q:
    st.dataframe(pd.DataFrame(dq.items(), columns=["check", "value"]), width="stretch", hide_index=True)
    st.markdown((OUT / "memo_draft.md").read_text())
