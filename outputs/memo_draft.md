# Google Merchandise Store: funnel, retention and channel credit
Data: GA4 obfuscated sample, 2020-11-01 to 2021-01-31 (13.0 weeks), 360,129 sessions, 270,154 users.

## Findings

**1. The largest funnel loss is View item to Add to cart.** 19.7% of sessions make that step (95% CI 19.4% to 20.0%). Overall session conversion is 1.35%.

| Step | Sessions | Step conversion | Of all sessions |
|---|---|---|---|
| Session | 360,129 | n/a | 100.00% |
| View item | 77,020 | 21.4% | 21.39% |
| Add to cart | 15,173 | 19.7% | 4.21% |
| Begin checkout | 5,959 | 39.3% | 1.65% |
| Purchase | 2,848 | 47.8% | 0.79% |

By device, at the Add to cart step:

| Device | Step conversion | 95% CI |
|---|---|---|
| desktop | 19.6% | 19.2% to 20.0% |
| mobile | 19.9% | 19.5% to 20.4% |
| tablet | 18.9% | 17.1% to 20.8% |

**2. Channel credit depends on the model.** Moving from last-touch to Markov, Unknown gains +2.1 pp of conversion credit and Referral changes by -2.0 pp. 52.7% of buyers had more than one session before buying and 27.8% touched more than one channel, which bounds how far the models can disagree.

| Channel | First-touch | Last-touch | Linear | Markov | Markov − last (pp) |
|---|---|---|---|---|---|
| Organic Search | 43.0% | 42.2% | 42.3% | 40.8% | -1.4 |
| Referral | 23.8% | 26.1% | 24.6% | 24.2% | -2.0 |
| Direct | 22.3% | 18.0% | 19.9% | 19.0% | +1.0 |
| Unknown | 8.7% | 11.6% | 11.3% | 13.7% | +2.1 |
| Paid Search | 1.8% | 1.4% | 1.6% | 1.7% | +0.3 |
| Email | 0.2% | 0.6% | 0.4% | 0.5% | -0.1 |
| Affiliate | 0.0% | 0.0% | 0.0% | 0.2% | +0.1 |

**3. Retention and value by acquisition channel** (cohorts with 4 full weeks observed; first 4 weeks; channels with at least 500 users):

| First channel | Users | Returned in wk 1–3 | Bought | Revenue/user |
|---|---|---|---|---|
| Unknown | 66,652 | 2.7% | 0.36% | $0.30 |
| Organic Search | 55,182 | 5.1% | 2.30% | $1.91 |
| Direct | 25,091 | 4.2% | 0.94% | $0.74 |
| Self-referral | 20,076 | 6.6% | 1.79% | $1.66 |
| Referral | 12,618 | 8.1% | 5.67% | $4.71 |
| Paid Search | 5,754 | 4.4% | 0.94% | $0.81 |

**4. Testing the weak step.** About 5,925 sessions a week reach View item. A 4-week 50/50 test can detect a relative lift of 7.4% (+1.47 pp) at 80% power, alpha 0.05. Detecting a 10% relative lift needs 2.2 weeks.

## Recommendations
<!-- Write these yourself after reading the real numbers. One action, the evidence, and how to measure it. -->
1. TODO
2. TODO
3. TODO

## Data caveats
- 35.1% of sessions have an obfuscated or missing medium and are grouped as Unknown.
- 2,000 of 4,848 purchase sessions (41.3%) skip an earlier funnel step in-session; 2,000 have no add_to_cart in that session, most likely because the cart was filled in an earlier visit. The strict session funnel excludes them, so in-session add-to-cart understates how carts lead to purchases.
- Sessions referred by the store's own domains are grouped as Self-referral; for attribution they inherit the user's previous channel (Direct if first).
- 804 purchase sessions carry zero or missing revenue.
- The window is 3 months over the holiday season; users first seen in November may be returning visitors from before the window.
