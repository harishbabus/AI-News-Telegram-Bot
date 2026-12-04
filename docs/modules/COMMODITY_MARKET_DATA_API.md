# Gold API contract verification

Verified on 2026-12-04 UTC. The Phase 1.3 recommendation was **Suitable with documented limitations** for an initial read-only adapter. Phase 1.4 approved Gold API and the USD-per-troy-ounce basis. Operational freshness and closure policies require separate evidence before scheduled reporting. See [ADR-013, ADR-014, and ADR-023](../DECISIONS.md).

## Officially documented behavior

| Topic | Finding |
| --- | --- |
| Base and endpoints | `https://api.gold-api.com`, with `GET /price/XAU` for gold and `GET /price/XAG` for silver. The general endpoint also accepts an optional currency path segment. `GET /symbols` lists assets. |
| Listed assets | XAU (gold), XAG (silver), XPT (platinum), XPD (palladium), HG (copper), BTC (Bitcoin), and ETH (Ethereum). The finance domain currently supports XAU and XAG. |
| Authentication | Live prices and symbols are public without an account, API key, or subscription. Historical and OHLC requests require an account and an `x-api-key` header. |
| Cost and limits | Live prices cost $0 and have no published numeric request cap. Free historical and OHLC endpoints share 10 requests per hour. Premium is listed at $10/month and includes unlimited historical and OHLC access, finer historical groupings, and email support. |
| Fair use | Gold API discourages multiple requests per second and can ban abusive traffic. The provider advises allowing 30 seconds between refreshes of the same price. It documents `Cache-Control` as indicating seconds to the next update. |
| Quote basis | Gold API describes both as spot prices per **troy ounce** with **USD** as the default currency. This basis comes from provider documentation and the currency is also returned in the payload. |
| Source | Gold API says it uses multiple upstream data providers and falls back between them. The reviewed material does not identify the upstream source for a given quote, benchmark methodology, or an underlying venue or geographic market. |
| Cadence and latency | The provider advertises live prices refreshed every 30 seconds. The documented cadence does not establish a bound on upstream market-to-provider delay, and the published terms disclaim timeliness and accuracy guarantees. |
| Timestamp | `updatedAt` is the UTC ISO 8601 time Gold API last fetched the price from its source. It represents provider retrieval rather than a guaranteed market observation time or the HTTP response time. |
| Closures | Public API access is advertised as available around the clock. Weekend and holiday quote retention, refresh policy during a closure, and an explicit closure indicator were not established in the reviewed sources. |

Official references [API documentation](https://gold-api.com/docs), [integration reference linked by the docs](https://gold-api.com/llms.txt), [asset directory](https://gold-api.com/assets/), [gold asset](https://gold-api.com/assets/gold?range=all), [silver asset](https://gold-api.com/assets/silver), [FAQ](https://gold-api.com/faqs), [pricing](https://gold-api.com/pricing), and [Terms of Service](https://gold-api.com/terms).

### Use in private automated reports

The terms permit commercial API use, require lawful and non-abusive use, and disclaim accuracy, reliability, and timeliness. The FAQ says provider attribution is optional. A low-volume private Telegram report appears compatible with this general policy. Telegram or onward redistribution rights are not expressly addressed in the reviewed terms. Keep provider attribution in the report as a provenance label and confirm rights separately before expanding to public or broader redistribution. [Terms of Service](https://gold-api.com/terms), [FAQ](https://gold-api.com/faqs)

## Direct HTTPS observations

One credential-free GET per supported endpoint, spaced sequentially using Requests 2.34.2. No authentication headers, credentials, or redirects were used. Times are UTC and durations are client elapsed times, including network overhead. The prices below are **point-in-time samples**, not current or guaranteed market prices.

| Request | Started / received (UTC) | Status and Content-Type | Response time | Selected headers |
| --- | --- | --- | ---: | --- |
| `GET /price/XAU` | 09:41:55.598235 / 09:41:56.947729 | 200, `application/json` | 1,349.5 ms | `Date: Fri, 04 Dec 2026 09:41:56 GMT`, `Cache-Control: public, max-age=19` |
| `GET /price/XAG` | 09:41:58.050720 / 09:41:58.217529 | 200, `application/json` | 166.8 ms | `Date: Fri, 04 Dec 2026 09:41:58 GMT`, `Cache-Control: public, max-age=17` |

Neither response had a `Retry-After`, rate-limit header, `Age`, `ETag`, `Expires`, or `Last-Modified` in the captured header set. Absence in these two responses is not a general guarantee.

### Gold response

```json
{
  "currency": "USD",
  "currencySymbol": "$",
  "exchangeRate": 1.0,
  "name": "Gold",
  "price": 3639.01001,
  "symbol": "XAU",
  "updatedAt": "2026-12-04T09:41:44Z",
  "updatedAtReadable": "a few seconds ago"
}
```

### Silver response

```json
{
  "currency": "USD",
  "currencySymbol": "$",
  "exchangeRate": 1.0,
  "name": "Silver",
  "price": 43.349998,
  "symbol": "XAG",
  "updatedAt": "2026-12-04T09:41:44Z",
  "updatedAtReadable": "a few seconds ago"
}
```

### Observed schema and quote pairing

Both payloads were top-level objects with eight fields. `currency`, `currencySymbol`, `name`, `symbol`, `updatedAt`, and `updatedAtReadable` were strings. `exchangeRate` and `price` were unquoted JSON numbers. `updatedAt` ended in `Z` and had whole-second precision. Neither payload included a unit, upstream source identifier, market timestamp, or market-open state. The display fields and exchange rate are unnecessary for the proposed USD adapter.

The timestamps matched to the second, a **0-second provider-update skew**. The gold and silver provider updates were about 12.95 and 14.22 seconds old at receipt, respectively. This pair has a consistent documented price basis and supports an illustrative ratio of about 83.945. One pair does not establish typical skew, cross-asset synchronization, underlying market observation times, upstream latency, or closure behavior.

## Domain mapping

| Domain field | API response field | Transformation | Validation | Limitation |
| --- | --- | --- | --- | --- |
| `symbol` | `symbol` | Convert the string to `CommoditySymbol`. | Require the returned symbol to equal the requested XAU or XAG. | Other provider symbols are outside this adapter scope. |
| `price` | `price` | Decode the JSON number directly to `Decimal` or convert an exact integer token to `Decimal`. | Require a numeric token, exclude booleans, and enforce finiteness and strict positivity. | Decimal preserves the supplied number, not additional market precision. |
| `currency` | `currency` | Use the ISO currency code. | Require explicit `USD` for the proposed default endpoints. Fail on missing or unexpected code. | USD is the documented default, though the API supports other currencies. |
| `unit` | No field | Set a consistent `troy ounce` label for these two documented instruments. | Apply this constant only to supported XAU/XAG quotes. | Unit drift cannot be detected from the payload alone. |
| `timestamp` | `updatedAt` | Parse the UTC ISO 8601 string to an aware datetime. | Reject missing, malformed, or naive values. | Records provider retrieval time. HTTP or local request time cannot replace it. |
| `source` | No field | Set `Gold API` as the originating API label. | Use a nonblank, stable provider label. | Per-quote upstream source is unavailable. |

For numeric parsing, prefer `response.json(parse_float=Decimal)` or `json.loads(response.content, parse_float=Decimal)`. Normalize exact integer price tokens separately if needed, and reject nonstandard non-finite constants or values. Avoid parsing first to float. Retain the model's existing Decimal calculation behavior and leave display rounding to the formatter.

## Error contract and adapter recommendations

No error probes were run. The public reference describes valid symbols and access policies but does not establish an error schema for the live endpoint. The optional unsupported-symbol request was omitted because the reviewed material did not explicitly cover that probe. No 401/403, 429, server error, empty payload, or malformed payload was observed.

| Condition | Evidence and proposed handling |
| --- | --- |
| Unsupported symbol | Validate supported symbols locally. Actual error status and body remain unknown. Fail immediately with `CommodityMarketDataError`. |
| HTTP 401/403 | Public live access is documented. Unexpected access denial should fail immediately and be investigated. |
| HTTP 429 | No live endpoint numeric limit is published. If encountered, handle it as throttling and honor `Retry-After` if valid and within the job's time budget. Exact provider behavior is unverified. |
| Timeouts, temporary connection failures, selected 5xx | Potential candidates for bounded retries on read-only GET, after a retry policy is approved. Avoid retrying permanent TLS or configuration failures. |
| Unexpected status, malformed JSON, missing fields, wrong symbol or currency, invalid quote | Fail the current attempt with `CommodityMarketDataError`, preserving the underlying exception as a cause when applicable. Do not fabricate values or assume error bodies are JSON. |

Phase 1.4 implemented the synchronous [Gold API adapter](../../personal_finance/commodities/gold_api_provider.py) with one unauthenticated GET per call, normal TLS checks, redirects disabled, and a default of 10 seconds each for connection and reads. The timeout is configurable at construction and does not set a total wall-clock deadline. Requests environment handling is disabled for this session to avoid implicit credentials. The adapter checks status before decoding with `parse_float=Decimal`, validates required fields, normalizes the timestamp to UTC, and chains expected transport, HTTP, JSON, timestamp, and domain failures where applicable. Tests use mocked HTTP and real offline response objects based on the samples. No new live probes were executed in Phase 1.4.

### Existing dependency suitability

`requests==2.34.2` is already pinned and used for publisher verification and Telegram delivery. It supports connect/read timeout tuples, response status checks and `raise_for_status()`, JSON decoder keyword arguments, and typed transport and HTTP exceptions. An offline response probe under Python 3.14 confirmed Decimal decoding. Existing tests show that Requests calls can be mocked with `unittest.mock`. The release declares Python >=3.10 and lists 3.12 and 3.14. Python 3.12 compatibility is supported by package metadata and was not exercised locally in this phase. The Oracle VM interpreter version remains unverified. [Requests 2.34.2 metadata](https://github.com/psf/requests/blob/v2.34.2/pyproject.toml), [Requests quickstart](https://requests.readthedocs.io/en/latest/user/quickstart/), [Requests timeout details](https://requests.readthedocs.io/en/latest/user/advanced/#timeouts)

## Freshness and closure recommendations

- Fetch XAU and XAG close together within provider fair-use guidance. Compare each `updatedAt` with an aware UTC clock and compare the absolute difference between them. Treat clearly future timestamps as suspect and define clock tolerance separately.
- Observe representative pairs around the intended run time, normal trading, weekends, and holidays. Derive maximum age and maximum timestamp skew from those observations and agree them with the owner. The documented 30-second cadence and the single zero-skew sample are insufficient to choose either threshold.
- If either quote is unavailable, stale, or incompatible, omit the current ratio and record the reason. Weekend and holiday reports should state that a fresh pair is unavailable when appropriate. Showing a last-known ratio as historical would require an approved policy and explicit labeling.
- In a future report, show each provider update timestamp and the source, clarify that the timestamps represent provider updates, and display freshness or closure status only when established.

## Suitability assessment

| Criterion | Rating | Basis |
| --- | --- | --- |
| Gold availability | Verified and suitable | Documented and observed with HTTP 200. |
| Silver availability | Verified and suitable | Documented and observed with HTTP 200. |
| Quote compatibility | Verified and suitable | Common documented USD/ounce basis and one matched update pair. |
| Currency and measurement clarity | Verified and suitable | USD in both responses. Troy ounce is documented for both assets. |
| Timestamp quality | Verified but limited | Aware UTC retrieval timestamp. Actual market observation time is absent. |
| Data freshness | Verified but limited | Advertised cadence and a recent pair were observed. Upstream delay, typical skew, and weekend or holiday behavior remain unverified. |
| Authentication requirements | Verified and suitable | Public live endpoints responded without credentials. |
| Cost | Verified and suitable | Live access is listed at $0. |
| Rate limits | Verified but limited | No published live numeric cap. Fair-use enforcement still applies. |
| Personal automated reporting suitability | Verified but limited | General terms appear compatible with a private low-volume report. Telegram-specific redistribution is unaddressed. |
| Error handling | Unverified | Failure response schemas and headers were not exercised. |
| Implementation complexity | Verified and suitable | Small synchronous contract with explicit mapping and validation. |
| Dependency compatibility | Verified and suitable | Existing Requests pin supports the target Python versions by metadata. |
| Provider limitations | Verified but limited | The provider disclaims timeliness and accuracy. Upstream provenance and closure semantics are incomplete. |

## Open questions and next phase

Establish typical upstream latency and quote timestamp skew, maximum acceptable quote age and skew, weekend and holiday behavior, the production interpreter version, and scheduler settings before production rollout. Retry policy and explicit onward redistribution terms remain open. Treat provider error body formats as unspecified and verify further only if a real integration need warrants it.

The next proposed implementation is a formatter for an already validated `GoldSilverRatio`. Scheduling, freshness policy, orchestration, Telegram delivery, caching, and retries require their own approved scope.


## Phase 1.16.3 initial production assessment

Current official provider documentation reviewed on 2026-12-04 continues to describe the live `/price/{symbol}` endpoint, USD default, XAU/XAG support, spot price per troy ounce, UTC `updatedAt` as the time the provider last fetched a price from its data source, and a 30-second update/cache cadence. The current terms say commercial use is permitted but do not expressly settle onward redistribution to a private Telegram group; clarification remains required. Terms disclaim accuracy and uninterrupted/timely availability.

Three limited paired observations (two local, one from the existing VM venv) returned valid gold and silver responses. All observed pairs had one second of timestamp skew, with common-reference ages from about 14.3 to 31.0 seconds. The sample is weekday-only and too small to set production freshness limits. The VM pair verified point-in-time direct HTTPS/TLS with Requests environment overrides disabled. Weekend/holiday, closing, reopening, longer-run delay, and schema stability remain unverified. See the [Gold API production assessment](../deployment/GOLD_API_PRODUCTION_ASSESSMENT.md).

No adapter or threshold configuration changed. All three production threshold variables remain pending evidence and project-owner approval.
