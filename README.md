# GA4 e-commerce funnel, cohort and attribution analysis

Funnel, retention and channel-attribution analysis of the Google Merchandise Store GA4 sample
(`bigquery-public-data.ga4_obfuscated_sample_ecommerce`, Nov 2020 to Jan 2021), with a test-sizing
plan for the weakest funnel step, a Streamlit dashboard and a one-page memo draft.

## What it answers
1. **Funnel**: where sessions drop between view item, add to cart, begin checkout and purchase, overall and by device and channel (Wilson CIs, chi-square with Cramér's V).
2. **Cohorts**: weekly acquisition cohorts; return rate, buyer rate and revenue per user by first channel, with unobservable cells left blank.
3. **Attribution**: first-touch, last-touch, linear and first-order Markov (removal effect, bootstrap CIs) conversion credit by channel.
4. **Test sizing**: minimum detectable lift by test length, and weeks needed for 5–20% lifts, on the weakest step.

## Results (Nov 2020 – Jan 2021, 360,129 sessions, 270,154 users)
- **Funnel:** view item → add to cart is the weakest step at 19.7% (95% CI 19.4–20.0%); 1.35% of sessions purchase. Step conversion does not differ by device (chi-square p > 0.1 at every step) but does by channel.
- **Carried-over carts:** 41% of purchase sessions have no add-to-cart in that session, so a session-level funnel understates the cart-to-purchase path.
- **Attribution:** first-touch, last-touch, linear and Markov credit agree within ~2 pp per channel (Organic Search ~41–43%, Referral ~24%, Direct ~19%). Only 28% of buyers touched more than one channel, and 35% of sessions have no usable channel, which limits what multi-touch attribution can say on this data.
- **Cohorts:** external-referral users convert at 5.7% in their first 4 weeks vs 2.3% for Organic Search ($4.71 vs $1.91 revenue per user).
- **Test sizing:** at ~5,900 eligible sessions a week, a 4-week 50/50 test on add-to-cart detects a 7.4% relative lift (80% power, alpha 0.05).

Full write-up: [`outputs/memo_draft.md`](outputs/memo_draft.md).

## Run
```bash
pip install -r requirements.txt

# 1. BigQuery sandbox (free, no billing): create a project at console.cloud.google.com, then
gcloud auth application-default login
python scripts/fetch_bq.py --project YOUR_PROJECT_ID check      # is session-level channel data usable?
python scripts/fetch_bq.py --project YOUR_PROJECT_ID sessions   # -> data/sessions.parquet

# 2. analysis -> outputs/
python -m src.pipeline

# 3. dashboard
streamlit run app/dashboard.py
```
Without GCP access: open `sql/01_sessions.sql` in the BigQuery console, run it, use *Save results → Google Drive (CSV)*,
save it as `data/sessions.csv`; the pipeline reads it directly.

Pipeline test on synthetic data (numbers are meaningless, outputs are labelled):
```bash
python scripts/make_synthetic.py
python -m src.pipeline --input data/synthetic_sessions.parquet --out outputs_synthetic
pytest -q
```

## Method notes
- One row per session (`user_pseudo_id`, `ga_session_id`). Session channel = first non-null `source`/`medium` event param in the session.
- Obfuscated values (`<Other>`, `(data deleted)`) map to **Unknown** and stay in every table.
- Referrals from the store's own domains are **Self-referral**; in attribution they inherit the user's previous channel (Direct if first).
- Strict funnel: a session counts at a step only if it reached all earlier steps. Purchases with no in-session `begin_checkout` are counted and reported.
- Revenue is taken once per `transaction_id`.
- Attribution paths run up to and including each user's first purchase session. Markov credit equals last-touch when every path has one session (tested), so the multi-channel share of buyers is reported alongside.
- Cohort week k = days 7k to 7k+6 after the user's own first session. "First session" means first seen in the window.

## Layout
```
sql/        00_channel_check.sql, 01_sessions.sql
scripts/    fetch_bq.py, make_synthetic.py
src/        channels, funnel, cohorts, attribution, experiment, pipeline
app/        dashboard.py
tests/      test_pipeline.py
outputs/    CSVs, summary.json, memo_draft.md
```
