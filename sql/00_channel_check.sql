-- Day-one viability check.
-- Question: is session-level source/medium usable enough for multi-touch attribution?
-- Output: one row per session-level medium value, with session and user counts and share.
-- If '<Other>' + '(data deleted)' + NULL together exceed ~30% of sessions, Markov attribution
-- on this dataset is not defensible; fall back to first-touch-only channel analysis here.

WITH sm AS (
  SELECT
    user_pseudo_id,
    (SELECT value.int_value FROM UNNEST(event_params) WHERE key = 'ga_session_id') AS session_id,
    ARRAY_AGG(
      (SELECT value.string_value FROM UNNEST(event_params) WHERE key = 'medium')
      IGNORE NULLS ORDER BY event_timestamp LIMIT 1
    )[SAFE_OFFSET(0)] AS session_medium
  FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
  WHERE _TABLE_SUFFIX BETWEEN '20201101' AND '20210131'
  GROUP BY user_pseudo_id, session_id
)
SELECT
  COALESCE(session_medium, '(null)') AS session_medium,
  COUNT(*) AS sessions,
  COUNT(DISTINCT user_pseudo_id) AS users,
  ROUND(COUNT(*) / SUM(COUNT(*)) OVER (), 4) AS share_of_sessions
FROM sm
GROUP BY 1
ORDER BY sessions DESC;

-- Second check (run separately): how many users have more than one session?
-- Markov attribution only differs from last-touch when paths have length > 1.
-- SELECT sessions_per_user, COUNT(*) AS users
-- FROM (
--   SELECT user_pseudo_id,
--          COUNT(DISTINCT (SELECT value.int_value FROM UNNEST(event_params) WHERE key = 'ga_session_id')) AS sessions_per_user
--   FROM `bigquery-public-data.ga4_obfuscated_sample_ecommerce.events_*`
--   GROUP BY 1
-- )
-- GROUP BY 1 ORDER BY 1;
