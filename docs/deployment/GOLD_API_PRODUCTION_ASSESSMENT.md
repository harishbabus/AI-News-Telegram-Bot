# Gold API production suitability and freshness assessment

Assessment date: 2026-12-04. This is an initial, limited assessment. Production thresholds and activation are not approved.

## Scope and method

Reviewed the current official API documentation, FAQs, pricing and terms, plus the provider's `llms.txt`. Per the authorized limit, performed three paired unauthenticated HTTPS GET observations: two from the local development host and one from the existing VM virtual environment. Each pair used one `/price/XAU` request and one `/price/XAG` request. The VM pair used Python 3.12.3 and Requests from the existing venv, `python -B`, `Session.trust_env = False`, `allow_redirects=False`, normal certificate verification, and explicit `(5, 10)` connect/read timeouts. No application modules or dotenv values were loaded. No retries or other API endpoints were used. A local quoting error in an initial VM command stopped before any requests; the corrected ephemeral command completed one pair. Total live quote calls: six.

Observations are samples from Friday 2026-12-04 only. They do not establish a distribution, guarantee provider behavior, or verify weekend/holiday conditions.

## Official documentation reviewed

- [API documentation](https://gold-api.com/docs) identifies `https://api.gold-api.com` as base URL and marks live price access free.
- [Provider integration instructions](https://gold-api.com/llms.txt) documents `GET /price/{symbol}` and `GET /price/{symbol}/{currency}`, default USD, response fields, cache guidance, UTC timestamp representation, symbols, and update cadence.
- [FAQs](https://gold-api.com/faqs) state the live price service is free, XAU/XAG are supported, gold and silver are spot prices per troy ounce, real-time prices require no API key, live prices update every 30 seconds, and `updatedAt` is when the provider last fetched the price from its data source. It says cache-control communicates seconds until next update. It describes no formal live-price rate limit but warns that repeated requests per second to the same endpoint may be treated as spam and lead to an IP ban. Historical and OHLC endpoints have a shared free limit of 10 requests/hour.
- [Pricing](https://gold-api.com/pricing) lists the live price API at $0 with unlimited requests; historical/OHLC free use is 10 requests/hour shared. Premium is advertised at $10/month for expanded history/OHLC access and support.
- [Terms of Service](https://gold-api.com/terms), effective 2026-09-10, describe service as free data provided as-is/as-available, prohibit spam/abuse, disclaim accuracy/completeness/reliability and uninterrupted/timely service guarantees, and state commercial use is permitted.

The FAQ says attribution is not required but appreciated. The published terms do not specifically address redistribution of quotes or derived ratios into a private Telegram group, and the pages do not make the rights for this exact use explicit. A low-volume personal group may be noncommercial in ordinary description, but that is not a legal conclusion or an explicit provider grant. **Obtain provider clarification on onward redistribution before production activation.** Attribution is retained in the report as a prudent engineering choice, not a documented obligation.

The documentation says live quotes update every 30 seconds and requests should be cached for 30 seconds; it does not publish an API availability SLA or a schema-version/deprecation policy. The terms expressly disclaim uptime and timeliness warranties.

## API contract compatibility

Existing endpoints remain consistent with the adapter's documented mapping:

| Adapter input/output | Current provider contract | Initial observations |
| --- | --- | --- |
| Endpoint | `GET https://api.gold-api.com/price/XAU` and `/price/XAG` | Both returned HTTP 200. |
| Authentication | No key for live `/price` | No credentials sent. |
| `symbol` | String symbol such as XAU/XAG | Exact requested symbol in all responses. |
| `price` | JSON number | Fractional JSON numbers; decoded with `parse_float=Decimal` in probes. |
| `currency` | USD by default | USD in all responses. |
| `updatedAt` | ISO 8601 UTC string ending in `Z` | Present, timezone-aware, second precision. |
| `updatedAtReadable` | Human-readable informational field | Present as a string; not used for calculations. |
| Unit/type | FAQ says spot per troy ounce | Adapter's USD/troy-ounce mapping remains consistent. |
| Other fields | May include `currencySymbol`, `exchangeRate`, `name` | Unused; not required by the adapter. |

No confirmed contract incompatibility was found. Documentation does not specify a stable error-body schema for invalid symbols, throttling, or upstream failures; the adapter correctly treats error bodies as provider-independent failures rather than relying on their format. No unsupported-symbol request was made.

## Observation procedure and results

For each observation, the calculation reference was taken immediately after both sequential responses. Quote age is reference time minus `updatedAt`; skew is the absolute difference between the two `updatedAt` values. Prices below are point-in-time samples, not current/guaranteed prices. Ratios are unrounded Decimal calculations from those sampled original numeric values.

| Pair / location | UTC request starts XAU / XAG | UTC receipts XAU / XAG | Common calculation time UTC | HTTP / duration XAU / XAG | Sample values (Decimal, USD/troy oz; XAU / XAG) | `updatedAt` XAU / XAG | Age at calculation XAU / XAG | Skew | Ratio |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 / local | 17:28:26.385930 / 17:28:27.780523 | 17:28:27.777270 / 17:28:29.295445 | 17:28:29.295445 | 200 / 1.391 s; 200 / 1.515 s | 3770.370117 / 46.307999 | 17:28:15 / 17:28:14 | 14.295 s / 15.295 s | 1 s | 81.4194134581... |
| 2 / local | 17:29:43.164399 / 17:29:44.079722 | 17:29:44.079449 / 17:29:45.005946 | 17:29:45.006248 | 200 / 0.915 s; 200 / 0.926 s | 3768.27002 / 46.324501 | 17:29:15 / 17:29:14 | 30.006 s / 31.006 s | 1 s | 81.3450752551... |
| 3 / VM | 17:31:37.356913 / 17:31:37.976072 | 17:31:37.975928 / 17:31:38.610789 | 17:31:38.611134 | 200 / 0.619 s; 200 / 0.635 s | 3769.23999 / 46.3255 | 17:31:15 / 17:31:14 | 23.611 s / 24.611 s | 1 s | 81.3642592093... |

All six responses had HTTP 200, `Content-Type: application/json`, the expected symbol/currency/fields, and valid timestamps; all six validation outcomes were PASS. No future timestamp was observed. Across the six request receipts, individual quote ages ranged from 12.777 s to 31.006 s; at the common pair calculation references the range was 14.295 s to 31.006 s. Observed skew was 1 second in all three pairs. `updatedAtReadable` was present as a string; the later two pairs returned the text `a few seconds ago`. The sample ratio range is incidental and is not an investment signal.

The provider timestamps progressed from 17:28:14/15 to 17:29:14/15 to 17:31:14/15, and prices changed. This is consistent with the stated update interval, but is only three paired observations.

Returned cache headers were `Cache-Control: public, max-age=19/16`, `2/1`, and `8/7` seconds for the two symbols in pairs 1, 2, and 3 respectively. `Date` was also present. `Age`, `Expires`, `ETag`, and `Last-Modified` were absent in these responses. Absence is not proof of no upstream or intermediary caching. The countdown values align with the provider-described time until next update.

## Timestamp semantics and freshness limits

Officially, `updatedAt` is UTC time when Gold API last fetched that price from its data source. It is not documented as an exchange trade time or guaranteed market observation time. It may represent upstream retrieval/publication freshness, but the exact upstream source timestamp semantics are not stated. The FAQ says data comes from multiple providers and may fall back to another source. Therefore an acceptable `updatedAt` age cannot guarantee the underlying market data is current or accurate.

The provider says updates happen every 30 seconds. The local sample showed ages above 30 seconds due to response timing/sequential retrieval in one pair; three pairs are insufficient to set a safe operational age limit. In particular, a 30-second maximum could reject ordinary responses around an update boundary. A higher value might admit delayed upstream data. No production `MAX_QUOTE_AGE_SECONDS` is recommended yet.

The three one-second skews are encouraging but not representative. Gold and silver calls are sequential and can straddle a 30-second refresh boundary, so a substantially larger skew is possible. No production `MAX_TIMESTAMP_SKEW_SECONDS` is recommended yet.

No future timestamps occurred. The server clock was previously observed synchronized by NTP; provider-clock offset is not characterized. Zero future tolerance may reject benign clock differences, while a large tolerance can hide future/incorrect timestamps. No production `MAX_FUTURE_TOLERANCE_SECONDS` is recommended yet.

### Threshold decision table

| Setting | Purpose and observed evidence | Too low / too high risk | Recommendation |
| --- | --- | --- | --- |
| `FINANCE_GOLD_SILVER_MAX_QUOTE_AGE_SECONDS` | Reject quotes whose provider timestamp age exceeds a chosen limit. Advertised refresh is 30 s; sample common-reference ages reached 31.006 s. | Low: false unavailable reports around refresh/latency. High: admits materially delayed source data. | **Pending.** Gather weekday, closing, weekend, and reopening observations plus normal request latency and representative upstream delay evidence. Do not configure a production value yet. |
| `FINANCE_GOLD_SILVER_MAX_TIMESTAMP_SKEW_SECONDS` | Require gold/silver `updatedAt` instants to be sufficiently close. Sample skew was 1 s in 3 pairs. | Low: rejects normal sequential requests that straddle a refresh. High: ratio combines materially different market snapshots. | **Pending.** Observe paired requests around refresh boundaries and across normal sessions. Three samples do not bound skew. |
| `FINANCE_GOLD_SILVER_MAX_FUTURE_TOLERANCE_SECONDS` | Allow limited provider timestamp lead versus calculation time. No future timestamps in sample; VM NTP previously synchronized. | Low: rejects harmless clock offsets. High: permits future or bad source timestamps. | **Pending.** Compare source times across several windows with synchronized client clocks; do not assume the three no-future samples establish a bound. |

The settings loader requires explicit integer seconds when the feature is enabled, while the policy accepts microsecond-resolution `timedelta`s from Python callers. No source or dotenv default was added.

## VM connectivity

The single VM pair succeeded using the existing Python 3.12.3 venv and Requests without importing application code. Both names resolved sufficiently for HTTPS, TLS certificate validation succeeded, and both endpoints returned HTTP 200. Environment proxy overrides were disabled as required by the adapter; approximate request durations were 0.619 s and 0.635 s. This establishes connectivity for these two requests from that VM at that time only. It does not establish uninterrupted egress, future provider availability, or Telegram connectivity. No proxy setting was changed.

## Market closure and observation plan

The reviewed provider pages state the service is available 24/7 and prices refresh every 30 seconds, but do not document an exchange/commodity market calendar, weekend/holiday quote policy, or whether an unchanged quote is a prior close. API availability 24/7 does not establish new market observations 24/7. Weekend, market-holiday, and Monday reopening behavior remain **NOT VERIFIED**.

Policy options:

1. **Keep current unavailable-report behavior:** safest against presenting aged data as live; may produce unavailable reports during closures. Uses the existing policy only; threshold evidence is still needed.
2. **Skip reports during known closures:** avoids repeated unavailable messages but requires an authoritative calendar/session schedule and could suppress a report on an unexpected trading day.
3. **Label last available closing prices:** potentially useful, but the API does not document that a stale quote is the official close or provide a market-session label; presenting it as a close could mislead.
4. **Market-session-aware freshness:** could distinguish open and closed sessions, but requires calendar, time-zone/session rules, holiday sources, and evidence for provider behavior. More complex and not supported by current data.

No policy is selected. Retain the existing unavailable behavior until evidence and owner approval support a change.

Manual follow-up windows (one paired observation per window, no more frequent polling than provider guidance):

- Weekday session observation: 2026-12-07, choose and record an agreed UTC window.
- Market-closing period: date/time **pending** definition of the market/session whose close matters.
- Proposed daily report time: 2026-12-05 01:35 UTC / 07:05 IST (Saturday); repeat at that time on 2026-12-06 (Sunday) and 2026-12-07 (Monday) for weekend/reopening comparison.
- Monday reopening: 2026-12-07, UTC window **pending** an agreed session definition.

These are future manual observation proposals, not scheduled tasks. Avoid waiting on a long-running Codex session or creating automation. Record one pair per window and spacing; if the three-pair budget is insufficient for a later session, obtain approval before expanding it.

## Retry policy assessment

Current no-retry behavior remains appropriate until there is operational evidence and an idempotency/delivery policy. A single retry might be considered later for connection/read timeout or selected HTTP 5xx/429 responses, but respect `Retry-After`, cache/update timing, and provider anti-abuse guidance. Do not retry malformed or incompatible successful responses, symbol/currency mismatches, or stale/skew violations without a distinct policy. No retries were performed here.

Market-data retry and Telegram delivery retry are separate decisions. A completed application execution can already deliver a degraded unavailable-data report (exit code 3); rerunning it may send a duplicate report. Do not blindly retry exit code 3, and do not introduce Telegram retry behavior without duplicate-delivery handling.

## Provider suitability matrix

| Criterion | Status | Evidence / remaining work |
| --- | --- | --- |
| API contract | PASS with limitations | Current docs and 3 observed pairs match required fields; no schema version/deprecation guarantee. |
| Authentication | PASS | Live `/price` documented and observed unauthenticated. |
| Gold and silver availability | PASS | XAU and XAG documented and returned valid responses. |
| Currency and unit | PASS | USD default and troy-ounce spot basis documented and observed USD. |
| Decimal parsing | PASS | JSON numeric values decoded directly as Decimal in observation; existing adapter does the same. |
| Timestamp syntax/timezone | PASS | UTC `updatedAt` string with `Z` observed; official meaning is source-fetch time. |
| Timestamp semantic quality | ACTION REQUIRED | Not a guaranteed trade timestamp; exact upstream observation semantics unknown. |
| Advertised update cadence | PASS with limitations | Provider states 30 seconds; this sample was consistent but too small to characterize delays. |
| Quote freshness threshold | ACTION REQUIRED | Small weekday-only sample; all production age limits pending. |
| Gold/silver skew | ACTION REQUIRED | 1 second in three pairs; update-boundary behavior unknown. |
| Future timestamps | ACTION REQUIRED | None in sample; provider/client clock offset not characterized. |
| Cache behavior | PASS with limitations | Returned countdown `Cache-Control` aligns with docs; intermediaries and absent `Age` behavior not established. |
| Weekday behavior | PASS (sample only) | Three Friday samples returned valid changing quotes; not a reliability guarantee. |
| Weekend/holiday behavior | NOT VERIFIED | No observations and no market calendar/closure contract found. |
| Free price usage | PASS with limitations | Docs advertise unlimited live requests; anti-spam warning still applies. Price history/OHLC have a shared 10/hour free limit but are outside scope. |
| Redistribution terms | ACTION REQUIRED | Commercial use is permitted and attribution optional per FAQ, but private Telegram onward redistribution is not expressly addressed in terms. Ask provider for clarification. |
| Attribution | PASS | Not required per FAQ but appreciated; current source label is appropriate. |
| VM direct connectivity | PASS (point-in-time) | One pair succeeded with TLS and `trust_env=False`; ongoing egress/proxy behavior NOT VERIFIED. |
| Availability/reliability | ACTION REQUIRED | No SLA; terms disclaim uninterrupted/timely service. Fallback source claim is not an availability guarantee. |
| Production threshold readiness | ACTION REQUIRED | No threshold values justified or approved. |

## Production blockers and next actions

- Keep production activation blocked pending owner-approved thresholds informed by representative weekday, close, weekend, and reopening observations.
- Obtain provider clarification on onward redistribution of prices/ratio to the intended private Telegram destination.
- Confirm actual destination identity and bot permissions separately; not tested here.
- Resolve the previously audited dotenv `0664` permissions and deployment/scheduler controls through separately approved work.
- Validate the application in an approved deployment preparation after checkpoint deployment; this phase did not run the Finance application.
- Decide whether the reporting requirement calls for closure-aware presentation. Do not infer market closure from timestamp age alone.
- Retain no automatic retries; evaluate retry and duplicate-delivery policy separately.

**Phase 1.16.3 status: PARTIALLY COMPLETE.** Current official documentation, three limited observation pairs, and one VM pair establish initial contract compatibility and point-in-time connectivity. Representative observations for market closing, Saturday, Sunday, Monday reopening, and the proposed 07:05 IST execution remain pending. Production thresholds are not approved, and production activation is not approved.
