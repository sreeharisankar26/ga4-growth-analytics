-- Session-level extract: one row per (user_pseudo_id, ga_session_id).
-- All downstream analysis (funnel, cohorts, attribution, experiment sizing) runs on this table.
-- Expected size: a few hundred thousand rows; scans well under the BigQuery sandbox free tier.

WITH events AS (
  SELECT
    user_pseudo_id,
    (SELECT value.int_value FROM UNNEST(event_params) WHERE key = 'ga_session_id') AS session_id,
    event_name,
    event_timestamp,
    (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'source')   AS ev_source,
    (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'medium')   AS ev_medium,
    (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'campaign') AS ev_campaign,
    device.category AS device_category,
    geo.country AS country,
    traffic_source.source AS user_first_source,
    traffic_source.medium AS user_first_medium,
    ecommerce.transaction_id AS transaction_id,
    ecommerce.purchase_revenue_in_usd AS purchase_revenue_usd
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
),
sessions AS (
  SELECT
  user_pseudo_id,
  session_id,
  TIMESTAMP_MICROS(MIN(event_timestamp)) AS session_start_ts,
  ANY_VALUE(device_category) AS device_category,
  ANY_VALUE(country) AS country,
  -- first non-null source/medium/campaign seen in the session = session traffic source
  ARRAY_AGG(ev_source   IGNORE NULLS ORDER BY event_timestamp LIMIT 1)[SAFE_OFFSET(0)] AS session_source,
  ARRAY_AGG(ev_medium   IGNORE NULLS ORDER BY event_timestamp LIMIT 1)[SAFE_OFFSET(0)] AS session_medium,
  ARRAY_AGG(ev_campaign IGNORE NULLS ORDER BY event_timestamp LIMIT 1)[SAFE_OFFSET(0)] AS session_campaign,
  ANY_VALUE(user_first_source) AS user_first_source,
  ANY_VALUE(user_first_medium) AS user_first_medium,
  -- funnel flags (reached-at-least-once within the session)
  MAX(IF(event_name = 'view_item', 1, 0))      AS did_view_item,
  MAX(IF(event_name = 'add_to_cart', 1, 0))    AS did_add_to_cart,
  MAX(IF(event_name = 'begin_checkout', 1, 0)) AS did_begin_checkout,
  MAX(IF(event_name = 'purchase', 1, 0))       AS did_purchase,
  COUNT(DISTINCT IF(event_name = 'purchase', transaction_id, NULL)) AS transactions
FROM events
WHERE session_id IS NOT NULL
GROUP BY user_pseudo_id, session_id
),
tx AS (
  -- revenue once per transaction: duplicated purchase events would otherwise double count
  SELECT user_pseudo_id, session_id, transaction_id, MAX(purchase_revenue_usd) AS tx_revenue
  FROM events
  WHERE event_name = 'purchase' AND transaction_id IS NOT NULL AND transaction_id != '(not set)'
  GROUP BY 1, 2, 3
),
tx_sess AS (
  SELECT user_pseudo_id, session_id, SUM(tx_revenue) AS revenue_usd
  FROM tx GROUP BY 1, 2
)
SELECT s.*, COALESCE(t.revenue_usd, 0) AS revenue_usd
FROM sessions s
LEFT JOIN tx_sess t USING (user_pseudo_id, session_id);
