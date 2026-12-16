# Personal Finance

## Purpose and initial scope

Personal Finance delivers a daily public-market report through Telegram. The production module retrieves gold and silver USD spot quotes, calculates the Gold–Silver Ratio, converts commodity prices using USD/INR, and reports USD/INR and EUR/INR reference rates. It has an independent entry point, configuration, runner, Telegram destination, and VM cron schedule. V1.2 adds externalized daily SQLite history and point-in-time analytics. Provider-specific backfill is deferred pending permissions. Checkpoint 3 adds three headless PNG dashboards and Telegram media delivery.

## Implemented package and proposed extensions

The current implementation includes the commodity, currency, and history packages below.

```text
personal_finance/
    __init__.py
    report.py
    settings.py
    delivery.py
    application.py
    currency/
        models.py
        provider.py
        conversion.py
        formatter.py
    commodities/
        __init__.py
        models.py
        exceptions.py
        provider.py
        gold_api_provider.py
        formatter.py
        service.py
        freshness.py
        feature.py
        result_formatter.py
    history/
        models.py
        observation_factory.py
        repository.py
app/
    personal_finance_main.py
tests/
    personal_finance/
        __init__.py
        test_commodities_models.py
        test_commodity_provider.py
        test_commodity_formatter.py
        test_gold_api_provider.py
        test_gold_silver_ratio_service.py
        test_quote_freshness.py
        test_gold_silver_ratio_feature.py
        test_finance_report.py
        test_commodity_result_formatter.py
        test_finance_settings.py
        test_finance_delivery.py
        test_finance_application.py
```

Historical analytics and dashboard trends use SQLite observations. Zerodha, Kite, SBI PPF, personal portfolio data, paid market APIs, and trading remain deferred.

## Domain design

| Model | Fields |
| --- | --- |
| CommoditySymbol | `StrEnum` with GOLD = XAU and SILVER = XAG |
| CommodityPrice | Symbol, Decimal price, currency, unit, timezone-aware timestamp, source |
| GoldSilverRatio | Gold quote, silver quote, timezone-aware calculation timestamp, and a computed Decimal `ratio` property |

`CommodityPrice` and `GoldSilverRatio` are frozen, slotted dataclasses. Quotes require finite, positive Decimal prices, nonblank currency, unit, and source, and an aware timestamp. Ratios require gold and silver symbols in their respective fields, identical currency and unit strings, and an aware calculation timestamp. The read-only `ratio` property divides gold price by silver price using the active Decimal context. Display rounding belongs in the future formatter. Freshness, timestamp skew, and market closures belong in later application layers.

The domain uses only the Python standard library. A fresh-process check imported the models and calculated a ratio with dotenv disabled and all five Telegram and AI configuration variables removed.

## Provider and reliability

`CommodityMarketDataProvider` is a synchronous, structurally typed protocol. Its `get_price(symbol: CommoditySymbol) -> CommodityPrice` operation returns a validated domain quote whose symbol matches the request. If a valid quote is unavailable, the adapter raises `CommodityMarketDataError`. Adapters enforce this contract and must keep missing values, fabricated prices, and provider-specific response objects out of successful results.

Gold API is the approved initial provider. `GoldApiProvider` performs one synchronous HTTPS GET for XAU or XAG with normal TLS verification. The default Requests timeout is 10 seconds each for connect and read, with a positive finite constructor override. The adapter decodes prices directly into Decimal, validates the response, and maps `updatedAt` to an aware UTC provider-retrieval timestamp. It surfaces expected failures as `CommodityMarketDataError`. Typical upstream latency, skew, and market closure behavior remain open. See the [API contract verification](COMMODITY_MARKET_DATA_API.md).

Handle timeouts, transient failures, malformed or missing data, non-positive or non-finite prices, mismatched currencies or units, stale quotes, weekends and market closures, quote timestamp differences, and Telegram failures. Agree on quote-age and timestamp-skew rules before coding them. Report valid data only and identify the source and quote timestamps where appropriate. Keep invented or invalid prices out of delivery.

## Ratio feature service

`GoldSilverRatioService(provider, *, clock=...)` accepts any `CommodityMarketDataProvider`. The default clock returns the current aware UTC datetime. `calculate()` requests one gold quote and then one silver quote, reads the clock after both requests succeed, and constructs a `GoldSilverRatio` with the original quotes.

Retrieval failures propagate as `CommodityMarketDataError`, with no silver request after gold fails and no clock call or partial result after either failure. Incompatible symbols, currencies or units and a naive calculation timestamp raise `ValueError` from the domain model. The model owns the Decimal division and the formatter owns display rounding. The service preserves both timestamps and sources. Successful construction establishes domain compatibility while freshness remains unevaluated until a caller invokes the policy.

## Quote freshness policy

`QuoteFreshnessPolicy(max_quote_age, max_timestamp_skew, max_future_tolerance).assess(ratio)` is deterministic and uses the ratio's calculation time as its reference. The age limit must be a positive `timedelta`. Skew and future tolerance must be nonnegative `timedelta` values. Equality is accepted for all three limits. No production limits have been approved.

The immutable `QuoteFreshnessAssessment` contains signed gold and silver ages, absolute timestamp skew, and an issue tuple. UTC normalization ensures calculations use elapsed time even when quotes cross timezones or daylight-saving transitions. A tolerated future timestamp keeps its negative age. `is_acceptable` is true when there are no issues. Invalid policy settings raise `TypeError` or `ValueError`, while valid assessments report every applicable issue in this order.

1. `GOLD_QUOTE_STALE`
2. `SILVER_QUOTE_STALE`
3. `TIMESTAMP_SKEW_EXCEEDED`
4. `GOLD_TIMESTAMP_IN_FUTURE`
5. `SILVER_TIMESTAMP_IN_FUTURE`

The policy uses provider timestamps, which may differ from market observation times. Passing an assessment establishes compatibility with the supplied limits at calculation time. It does not guarantee accurate or real-time prices. Delayed reporting may need a separate delivery-time check. Upstream delays, weekend and holiday quote behavior, production thresholds, retry policy, and scheduling remain open.

## Ratio feature evaluation

`GoldSilverRatioFeature(service, freshness_policy).evaluate()` calls the injected service once and then assesses the resulting ratio once with the injected policy. The frozen, slotted `AcceptedGoldSilverRatio` and `RejectedGoldSilverRatio` retain the original ratio and assessment, including signed ages, absolute skew, and all issues. Their constructors raise `ValueError` if the assessment does not match the result type.

`CommodityMarketDataError` or a domain validation `ValueError` from retrieval propagates unchanged before the policy runs. The coordinator returns a typed result and has no formatter dependency. The result formatter checks the outcome before delegating to the price formatter. Acceptance describes provider timestamp checks at calculation time and does not guarantee quote accuracy or suitability for investment decisions.

## Configuration and Telegram

`load_personal_finance_settings(environ=None)` reads the process environment. With a supplied mapping, including an empty one, it reads that mapping exclusively. Both settings models are frozen and slotted. The module imports without loading or validating environment values, and the loader does not read files, modify the supplied mapping or environment, or initialize dotenv. The independent entry point initializes dotenv explicitly before calling the loader.

| Variable | Required | Default | Accepted value |
| --- | --- | --- | --- |
| `BOT_TOKEN` | Always | None | Nonblank string. Trimmed and omitted from settings representations. |
| `PERSONAL_FINANCE_CHAT_ID` | Always | None | Nonblank string, including negative numeric identifiers. Trimmed and omitted from settings representations. |
| `FINANCE_GOLD_SILVER_RATIO_ENABLED` | No | `true` | Case-insensitive `true` or `false`, with surrounding whitespace allowed. |
| `FINANCE_GOLD_API_TIMEOUT_SECONDS` | No | `10` | Finite, positive number of seconds. Applies separately to connect and read, with no total deadline. |
| `FINANCE_GOLD_SILVER_MAX_QUOTE_AGE_SECONDS` | When enabled | None | Positive whole seconds within the supported duration range. |
| `FINANCE_GOLD_SILVER_MAX_TIMESTAMP_SKEW_SECONDS` | When enabled | None | Nonnegative whole seconds within the supported duration range. |
| `FINANCE_GOLD_SILVER_MAX_FUTURE_TOLERANCE_SECONDS` | When enabled | None | Nonnegative whole seconds within the supported duration range. |

Durations accept ASCII decimal integer strings with an optional sign. Fractional, exponent, blank, and out-of-range duration values are rejected. Integer seconds are the environment interface only. The underlying policy still accepts microsecond-resolution durations. No production freshness limits are set.

When disabled, the loader ignores freshness variables and omits the policy. It still validates both Telegram settings and the timeout. Configuration errors name the relevant variable and constraint without displaying raw values.

`CHAT_ID` is optional and used solely to reject local destination collisions. Numeric comparison normalizes sign and zero padding. Textual comparison ignores case and one optional leading `@`. The loader retains the trimmed Finance identifier as a string and never uses the AI News destination as a fallback. Configuration-only comparison cannot determine whether different identifiers refer to the same Telegram chat. Actual verification remains an integration task. AI provider credentials and AI News email settings are unnecessary for Finance.

For preparation, use the [sanitized Finance configuration overlay](../deployment/PERSONAL_FINANCE_PREPARATION.env.example). It explicitly sets the feature to `false`, omits thresholds, and contains placeholders only. Merge reviewed Finance keys into the existing root `.env` only after separate approval; do not replace the existing AI News configuration with the template. The Finance destination remains required even while the feature is disabled.

```text
PERSONAL_FINANCE_CHAT_ID=<verified-finance-destination>
FINANCE_GOLD_SILVER_RATIO_ENABLED=false
FINANCE_GOLD_API_TIMEOUT_SECONDS=10
```

Configuration progresses through three explicitly reviewed states: existing AI News production with Finance absent; Finance preparation with the feature disabled and no thresholds; and Finance activation only after the destination, all three owner-approved thresholds, controlled execution, and scheduler have separate approval. No state transition was made to production during Phase 1.16.5.

Phase 1.11 added [shared Telegram transport](../../telegram/transport.py). It accepts a token at construction and a destination on each send. The default 10-second timeout applies separately to connection and reads. The AI News compatibility wrapper continues to import its existing settings.

Phase 1.12 added `PersonalFinanceTelegramDelivery(transport, chat_id=...)`. It binds one explicit, trimmed destination and exposes `send_report(report: str) -> bool` with no destination override. The adapter trusts the supplied destination. Existing settings own local collision detection, and application composition must supply the validated Finance destination. Real bot permissions and chat identity remain deployment checks.

The adapter rejects non-string, blank, invalid Unicode, and oversized reports before sending. The local cap is 4,000 UTF-16 code units, including whitespace, and supplementary characters count as two units. This is a conservative single-message policy, not a claim about Telegram's exact counting. Telegram documents up to 4,096 characters after entity parsing. Finance section-aware splitting is deferred until multiple financial features justify it. The separate AI News chunker still uses Python string length and can split inside HTML or grapheme clusters. [Telegram sendMessage documentation](https://core.telegram.org/bots/api#sendmessage)

Valid reports pass unchanged through a single plain-text send, preserving less-than signs, ampersands, Unicode, and internal formatting. The result is the transport Boolean. A successful result means API acceptance. There is no retry or fallback route, and failure logs remain sanitized by shared transport. Mocked tests delivered accepted and unavailable reports, verified both routes using the same synthetic token, and preserved the AI News wrapper's HTML, timeout, and chunk order.

## Commodities section

`format_gold_silver_ratio(ratio: GoldSilverRatio) -> str` is a pure function. It consumes an existing ratio and returns a plain-text section. The report composer supplies the daily heading and date.

Prices and the ratio use grouping separators and two-decimal `ROUND_HALF_UP` display, with enough local Decimal precision to evaluate the model's ratio property from the unrounded prices. A positive amount that would display as zero is shown as `<0.01`, with any currency prefix placed after the less-than sign. USD uses `$` and other currencies display their identifiers. The formatter preserves the unit, abbreviates recognized troy-ounce labels to `troy oz`, and explains the ratio using the supplied unit. Shared sources appear once and different sources appear on separate gold and silver lines.

Each original quote timestamp is rendered separately in Asia/Kolkata using an ISO-style date and 24-hour time with a zone abbreviation. The existing `tzdata` dependency supports Windows when system zone data is unavailable. These labels refer to provider updates. They do not assert freshness. Shared Telegram transport can send the plain-text report directly. The AI News wrapper uses HTML mode, which would require escaping the Finance text before use.

Illustrative section using the dated sample quotes from the API investigation.

```text
COMMODITIES

Gold: $3,639.01 / troy oz
Silver: $43.35 / troy oz

Gold–Silver Ratio: 83.94

One troy ounce of gold is equivalent in value to 83.94 troy ounces of silver.

Source: Gold API

Gold updated: 2026-12-04 15:11:44 IST
Silver updated: 2026-12-04 15:11:44 IST
```

## Daily report composition

`FinanceReportSection(content)` is immutable, validates nonblank string content, and trims only outer whitespace. `compose_personal_finance_report(report_date, sections)` requires an explicit reporting date and at least one prepared section. It uses fixed English month names and joins sections in caller-supplied order with a divider. Additional financial topics can supply sections without changes to the generic composer.

`format_gold_silver_ratio_result(result)` keeps the accepted section's existing prices, rounding and timestamps. A rejected result displays `Gold–Silver Ratio: Unavailable`, the reasons in assessment order, both provider update times, and either a shared source or separate sources. It explicitly states that the current ratio was omitted and leaves rejected prices and values out of the report.

| Issue | Display description |
| --- | --- |
| `GOLD_QUOTE_STALE` | Gold quote exceeds the permitted age. |
| `SILVER_QUOTE_STALE` | Silver quote exceeds the permitted age. |
| `TIMESTAMP_SKEW_EXCEEDED` | Gold and silver timestamps differ beyond the permitted limit. |
| `GOLD_TIMESTAMP_IN_FUTURE` | Gold quote timestamp is ahead of the permitted time tolerance. |
| `SILVER_TIMESTAMP_IN_FUTURE` | Silver quote timestamp is ahead of the permitted time tolerance. |

Retrieval failures occur before the feature returns a result. The application service handles expected retrieval failures by supplying a fixed unavailable section. Both presentation functions emit literal plain text. HTML escaping remains a delivery concern for senders using HTML mode.

## Application service

`PersonalFinanceApplicationService(gold_silver_ratio_feature=..., delivery=...)` takes both dependencies as keyword arguments. An absent feature means disabled. `run(report_date)` uses the supplied date and returns a frozen `FinanceRunResult(status, gold_silver_ratio_status)` without including report text or credentials.

The service evaluates an enabled feature once. Accepted and rejected results go through the existing commodity result formatter. If feature evaluation raises `CommodityMarketDataError`, the service creates an unavailable section that says the quote could not be retrieved and the ratio was omitted. It includes no prices, provider timestamps, or exception details. The service composes and sends the text once and then sends any available dashboards. Domain validation, presentation, and unexpected text delivery errors propagate. Dashboard rendering and media upload failures have separate outcomes. The independent entry point owns dependency assembly and process-level error handling.

| Feature outcome | Delivery result | Run status | Gold–Silver Ratio status |
| --- | --- | --- | --- |
| Accepted | Accepted by Telegram | `SUCCESS` | `AVAILABLE` |
| Accepted | Failed | `FAILED` | `AVAILABLE` |
| Rejected | Accepted by Telegram | `DEGRADED` | `UNAVAILABLE` |
| Rejected | Failed | `FAILED` | `UNAVAILABLE` |
| Retrieval error | Accepted by Telegram | `DEGRADED` | `UNAVAILABLE` |
| Retrieval error | Failed | `FAILED` | `UNAVAILABLE` |
| Disabled | Skipped | `SKIPPED` | `DISABLED` |

Offline integration uses synthetic settings, an in-memory provider, real presentation and delivery components, and mocked HTTP. An accepted Telegram API response establishes delivery acceptance. Actual bot access, production thresholds, and scheduling remain unverified.

## Independent application entry point

Run the independent Finance application with `python -m app.personal_finance_main`. Import is inert. Explicit execution initializes logging, loads only the repository-root `.env` with `override=False`, validates Finance settings, assembles existing dependencies, resolves the report date in fixed IST (UTC+05:30), and invokes `PersonalFinanceApplicationService`. Process environment variables take precedence over dotenv values. A missing root dotenv file is not an error when process configuration is complete. Parent-directory dotenv discovery is deliberately avoided.

Configuration validation occurs before provider or transport construction. The entry point reuses the configured Gold API timeout and the already validated freshness policy. Disabled ratio settings create no commodity provider, service, or feature; the application returns SKIPPED without sending. Telegram uses the shared token, the transport's own timeout default, and the explicit `PERSONAL_FINANCE_CHAT_ID` through the destination-bound Finance delivery adapter. It never uses the AI News wrapper or falls back to `CHAT_ID`.

Exit codes are: SUCCESS 0, SKIPPED 0, FAILED 1, Personal Finance configuration failure 2, DEGRADED 3, and unexpected ordinary application failure 4. DEGRADED means Telegram accepted the text and the commodity result or expected graphical delivery was incomplete. Scheduler wrappers must distinguish this from complete success and should not blindly retry every nonzero code. Configuration messages follow the settings module's sanitized contract. Unexpected failures log only the execution stage and exception category. No failure notification or automatic retry is sent.

The fixed standard-library IST offset avoids dependence on Windows or Linux IANA timezone databases for this India-only date requirement. It does not change the host timezone. Actual production credentials, destination permissions, freshness thresholds, retry policy, VM Python version, and schedule remain to be verified. The command does not modify AI News startup behavior.

The actual entry-point dotenv initializer was exercised using an isolated synthetic project-root `.env`: file values loaded, existing process values took precedence, missing configuration failed safely, disabled mode loaded without thresholds, and enabled mode built the freshness policy from explicit synthetic thresholds. No production dotenv content was read.

## Scheduling and storage

Preserve the AI News command `python -m app.main` and its existing schedule. The Finance command is `python -m app.personal_finance_main`. Run the jobs independently. The production Finance schedule is 07:05 IST (01:35 UTC), with the AI News cron unchanged. The V1.2 Checkpoint 1 storage implementation is described below.

## Testing

Phase 1.1 tests cover the domain models. Phase 1.2 tests use an in-memory provider to verify the protocol. Phase 1.4 tests exercise the Requests adapter with offline response objects. Phase 1.5 tests cover complete section output, rounding and precision, date rollover, same and distinct sources, and alternate currencies and units. Phase 1.6 tests cover retrieval order, UTC and injected clocks, preserved quotes, retrieval failures, and domain validation. Separate credential-free processes verified adapter construction, formatter execution, and feature-service execution with outbound connections blocked. See [project status](../PROJECT_STATUS.md) for measured results.

## Integration and release readiness

Phase 1.15 exercised the actual entry-point composition with synthetic settings and mocked Gold API and Telegram HTTP. It covered accepted, stale, skewed and future quotes; gold and silver retrieval failures; invalid quote data; Telegram API rejection and timeout; disabled configuration; invalid settings; and process outcomes. Deterministic quote timestamps are used. The full suite retains all original AI News regressions.

The workflow is ready for deployment preparation, but not verified or approved for production activation. Production quote thresholds, upstream timing and market-closure behavior, delivery-time freshness, retries, redistribution terms, destination identity and bot access, production runtime, dotenv/deployment setup, scheduler ownership, overlap, exit-code handling, rollback, and first controlled execution remain unresolved. Read the [release readiness review](PERSONAL_FINANCE_RELEASE_READINESS.md) for the evidence matrix and item-by-item classifications.

## Independent application runner

`scripts/run_personal_finance.sh` invokes `app.personal_finance_main` with the selected virtual-environment interpreter and the caller-independent application root. It uses the same stable Linux `flock` as AI News, appends stdout/stderr to `logs/personal_finance.log`, and records sanitized runner lifecycle events separately. It never sources dotenv or configures Finance settings; the Python entry point remains responsible for configuration. Runner exit codes 75 and 78 represent lock contention and infrastructure preflight failure. Finance application codes 0 through 4 pass through unchanged, without automatic retries. Linux execution verification is pending the Ubuntu CI matrix; this is not production activation.

See [Application Runners and Operational Locking](../deployment/APPLICATION_RUNNERS_AND_OPERATIONAL_LOCKING.md) for the shared lock path, permissions, signal behavior, future release-layout contract, and remaining operational prerequisites.

Phase 1.16.5A secured the existing production root dotenv file to mode `0600` after explicit approval and owner/execution-user checks; its values were not read. Phase 1.16.5B prepared a disabled placeholder template and verified synthetic dotenv loading offline. Final production Finance configuration (Phase 1.16.5C), production thresholds, and activation remain pending. See the [configuration readiness assessment](../deployment/PERSONAL_FINANCE_CONFIGURATION_READINESS.md).


## Production Telegram channel verification

The intended production AI News and Finance destinations are Telegram channels. Read-only verification resolved the owner-supplied identifiers as distinct channels and confirmed the bot is an administrator with `can_post_messages=true` in each. The shared transport and Finance adapter accept explicit channel identifiers without code changes. Actual message delivery remains unverified because no send method was called. The Finance identifier has not been added to production configuration; see the [verification report](../deployment/TELEGRAM_DESTINATION_VERIFICATION.md). Generic architecture and transport interfaces continue to use destination terminology because they are not limited to channels.

## Compact report and currency conversion

The compact daily report can append a separate `CURRENCY` section. `FrankfurterCurrencyProvider` requests direct daily blended reference rates for USD/INR and EUR/INR using the existing `requests` dependency. Frankfurter's documented rates endpoint has one base currency with one or more quote currencies; because the report requires the direct USD/INR pair without deriving a cross rate, the application makes two independent direct-pair requests. Each response is validated independently for the requested pair, positive finite Decimal rate, ISO effective date, and age of at most four calendar days. This cadence-aware limit allows ordinary weekends and short holidays; it is not a real-time quote guarantee. A failed or invalid pair is shown as unavailable without discarding the other pair. No rate is cached, retried, or fabricated.

When both commodity quotes pass the existing freshness policy, the same USD/INR rate converts gold to INR per 10 g and silver to INR per kg using `31.1034768` grams per troy ounce. Calculations use Decimal without intermediate display rounding; only final INR display values are rounded to two decimals with Indian digit grouping. These figures are converted international spot prices, not domestic retail or exchange-traded prices. The compact report identifies the effective rate date and source and retains Frankfurter attribution. The provider's blended-rate methodology and contributor terms must be reviewed before assuming historical retention or onward redistribution rights.

USD/INR alone is used for gold and silver conversion. EUR/INR is displayed as a separate reference rate. Failures are pair-independent: if USD/INR is unavailable, commodity prices remain in USD and EUR/INR may still be displayed; if EUR/INR is unavailable, USD/INR and commodity conversions remain available. A valid commodity report is still delivered with its ratio. If delivery succeeds and the commodity feature is available, the run remains `SUCCESS` (exit 0); `currency_rate_status` and `eur_inr_rate_status` record each pair's result independently. The report uses a shared rate date when both observations share the same date and otherwise labels each pair's date. Frankfurter attribution is retained. Existing stale or unavailable commodity behavior remains unchanged and continues to determine `DEGRADED` or `FAILED` status. The compact format retains the generic section composer for later report sections.

The currency provider and report changes are locally implemented and tested only. No dependency manifest or installed package changed, and no production deployment or live message was performed for this enhancement. Frankfurter's daily reference rate is not a guaranteed real-time market rate; see the official [API documentation](https://frankfurter.dev/), [methodology](https://frankfurter.dev/methodology/), and [license](https://frankfurter.dev/license/).

## V1.2 Checkpoint 1 — daily market history

`SQLiteMarketObservationRepository` uses Python's standard-library `sqlite3`; no database server or ORM is introduced. `FINANCE_MARKET_HISTORY_PATH` selects an absolute database path outside the Git checkout. The default is the checkout's parent `.personal-finance-data/market_history.db`, matching `/home/ubuntu/projects/.personal-finance-data/market_history.db` for the production checkout. The repository creates private directories (mode `0700`) and database files (mode `0600`) on POSIX, rejects unsafe existing permissions and symlink database files, and checks the path is outside the repository. The file is never part of deployment artifacts; the conventional deploy script preserves external sibling data.

Schema version 1 has `market_observations` and `observation_sources`. Rows preserve instrument, effective/observation date, IST collection date, provider timestamp, UTC collection timestamp, exact Decimal text, currency, unit, source, observation type, and quality status. Observation types distinguish scheduled spot snapshots, historical closes, and published currency reference rates. Gold API's timestamp is preserved as its reported source-fetch time; it is not asserted to be an exchange trade timestamp. Derived INR commodity values link to the exact USD quote and USD/INR observation used; the Gold–Silver Ratio links to its gold and silver inputs. This retains a reproducible input chain even though analytics and backfill are not part of Checkpoint 1.

Scheduled observations use a unique `(instrument, IST report date, scheduled snapshot)` selection key. The first valid row written for that instrument and day is canonical; repeats are ignored. Invalid or stale observations are not persisted and cannot replace valid rows. Currency observations use the provider's effective date and exact normalized rate in their idempotency key, so reusing the same dated Frankfurter value on another report date does not create a new publication. A changed rate for the same effective date is kept as a distinct row with its collection timestamp. Writes and source links are transactional. Valid observations are persisted before Telegram delivery; a storage failure leaves the current report path intact, adds an explicit `HISTORICAL DATA — Unavailable` section, and returns `history_storage_status=UNAVAILABLE` without changing the existing commodity/delivery exit status.

The database is operational state and must be backed up outside Git. With the Finance runner stopped, use Python's SQLite backup API from the existing venv to copy the configured database to a protected backup path. Example with the default path:

```bash
umask 077
./.venv/bin/python - /home/ubuntu/projects/.personal-finance-data/market_history.db /secure/backup/market_history.db <<'PY'
import sqlite3, sys
source = sqlite3.connect(sys.argv[1])
target = sqlite3.connect(sys.argv[2])
try:
    source.backup(target)
finally:
    target.close()
    source.close()
PY
chmod 600 /secure/backup/market_history.db
```

For restore, stop the runner, reverse source and destination in the same `source.backup(target)` procedure, and verify mode `0600` and that the target remains outside the checkout before restarting. Substitute the configured database path if `FINANCE_MARKET_HISTORY_PATH` overrides the default. Never include the database, journal files, or backup in a commit or deployment artifact. Checkpoint 1 does not yet provide a CLI backup helper, analytics, historical backfill, retention, or schema migration beyond version checking.

### Checkpoint 2 historical analytics

The schema remains at version 1. The first accepted scheduled row per instrument and IST day stays canonical. If a later run first produces a derived row using a different quote, the same transaction stores the exact input under a content-derived `input:` key and links the derived row to it. Ordinary series reads omit these input-only rows. Earlier observations are preserved. Analytics exclude legacy derived rows whose stored inputs cannot reproduce the value. File symlinks are rejected before settings resolution and at repository use. Reads and writes enforce external path, object type, POSIX permissions and schema checks. Missing history reads return an empty result through a read-only connection when present. Incompatible or inaccessible stores report historical-data unavailability.

- `MarketHistory.analyze(Series, end_date=?, as_of=?)` accepts the same immutable observations from SQLite or synthetic fixtures. A series matches instrument, observation type, currency, unit and source exactly and includes only accepted observations. Scheduled spots, historical closes and FX references have distinct semantics.
- The latest eligible observation anchors returns and ranges. The previous comparison uses the most recent eligible earlier date and exposes whether it is the exact previous calendar day. The 7-, 30- and 90-day returns use calendar targets and fall back by up to three earlier days to cover a weekend plus one adjacent holiday. Both requested and actual dates are retained. Percentage returns use 50 significant Decimal digits; absolute differences retain the stored Decimal precision.
- Observed ranges use inclusive trailing calendar windows. Moving averages use equally weighted actual observations in inclusive 7- and 30-day windows, with at least 4 and 15 dates respectively. They expose coverage and identify partial windows. No values are interpolated. FX coverage counts effective dates and carries no failed-collection count for non-publication days.
- FX uses effective dates and the latest distinct stored revision known at each cutoff, ordered by first collection timestamp and then selection key. The as-of instant (or the end of the requested IST date if earlier) governs the latest observation. Comparison endpoints and moving-average points additionally cap knowledge at the end of their target IST day. Recollection of an identical rate for the same effective date preserves its first-seen timestamp. The provider's publication time is unavailable for undated revisions, so locally observed time bounds when an FX value can be used.
- `compare_returns` provides percentage-point differences only when both actual endpoint dates align. USD/INR commodity comparisons also require that each INR endpoint links to the exact USD observation used in the comparison. The original linked FX must have been known by the derived calculation and effective no later than the commodity observation date. The Telegram text shows only dated previous stored observations and their changes, or a brief availability message.

### Historical data feasibility

The target is up to 365 calendar days if suitable free access and rights are established. Gold API documents an API key and a shared free quota of 10 requests per hour for `/history` and `/ohlc`. The history endpoint aggregates maxima, minima or averages; actual daily closes would require confirming suitable OHLC granularity, coverage and close timing. The provider describes daily aggregation and free history access but the current terms do not expressly specify retained local history, derived analytics, or redistribution in graphical Telegram reports. Historical calls and storage/backfill remain blocked on clarifying these rights; the existing live redistribution question remains separate and open. The API advertises a 30-second live update cadence, but its `updatedAt` is provider retrieval time rather than a guaranteed underlying market timestamp. See the [Gold API documentation](https://gold-api.com/docs), [official integration reference](https://gold-api.com/llms.txt), [pricing](https://gold-api.com/pricing), and [terms](https://gold-api.com/terms).

Frankfurter publishes daily blended reference rates and daily history from 1948 without an API key. Its license page states that the software is MIT-licensed but underlying data terms are set by the contributing institutions; Frankfurter's blend is its own calculation and may be late, missing, or revised. Therefore the endpoint is technically suitable for a future historical query, but blanket storage or redistribution permission is not established for every contributor or derived chart. Identify contributors to both pairs and confirm their retention, derived-rate and Telegram redistribution terms, plus whether historical publication/revision timestamps can establish contemporaneous FX availability. Confirm Gold API local retention, derivative calculations and text/chart redistribution scopes separately for historical and live feed data. With these questions open, provider-specific backfill is deferred. No key was acquired and no historical data endpoint was called. See [API documentation](https://frankfurter.dev/), [methodology](https://frankfurter.dev/methodology/), and [data license/terms notice](https://frankfurter.dev/license/).

### Checkpoint 3 graphical reporting

`DashboardRenderer.render(kind, data)` reads typed `SeriesAnalytics` and aligned `RelativeChange` results. It uses Matplotlib 3.11.2 and the Agg canvas directly, with bundled DejaVu Sans (including the rupee glyph). The 1080 x 1440 PNGs cover commodity spot equivalents and USD and INR returns, ratio trends and eligible moving averages, and independent currency reference rates and returns. Up to 90 report calendar days are shown. FX lines connect consecutive published Friday and Monday observations, with gaps kept for other missing dates. Commodity and ratio plots leave all unobserved dates as gaps. Partial moving-average windows are labelled, and fallback comparisons show actual dates. Live quote cards identify the latest stored value and date when the values differ. Grouped returns use explicit series legends, and the ratio summary names the leader across aligned dates. An image requires at least two recent compatible points in a series or a dated return anchored within the display window. Missing history appears as a compact status instead of an empty plot, and unavailable returns are labelled N/A.

The application renders one figure at a time, closes its buffer and detaches its canvas, and holds only the resulting PNG bytes for delivery. Each PNG has a 2 MB upload budget. It sends one compact Finance text message first. `send_dashboards` uses `TelegramTransport.send_photo` for one image and `send_media_group` for two or three, in commodities, ratio, currency order. Albums use JSON `InputMediaPhoto` entries and matching `attach://` multipart keys. Acceptance requires one photo Message or the expected array of photo Messages. A failed text request suppresses media and follows the existing failed-run handling (exit 1 for Telegram rejection, exit 4 for an unexpected text exception). A render failure is isolated to that dashboard. A render or media failure after accepted text gives a degraded run (exit 3), with independent rendering and media statuses. Database or analytics failures preserve current text and show a history-unavailable indication. Insufficient compatible history uses the text-only path when no other charts are eligible. Transport calls keep TLS verification and disable redirects, inherited proxies, and automatic retry. See the [Telegram Bot API](https://core.telegram.org/bots/api#sendphoto) and [album contract](https://core.telegram.org/bots/api#sendmediagroup).

Binary-only Linux x86_64 downloads resolved the Matplotlib dependency family for CPython 3.12 and 3.14 with wheels compatible with glibc 2.28. Downloads added about 39.6 and 40.6 MiB respectively, excluding existing packaging and tzdata. The Windows Python 3.14.5 benchmark added about 123 MiB installed. Three representative synthetic renders took about 0.68 s total and produced 223,441, 151,129, and 136,938 byte images. Peak Windows working set during those three renders was about 123 MiB including the test harness, up from about 104 MiB before rendering. The additional partial-history sample was 94,787 bytes and brought the peak to about 130 MiB. See [Matplotlib 3.11.2 release files](https://pypi.org/project/matplotlib/3.11.2/#files) and [Agg documentation](https://matplotlib.org/stable/users/explain/figure/backends.html).

### Checkpoint 4 dependency transition

Preserve the exact-SHA deploy script's runtime-manifest guard. For a separately approved conventional transition, resolve and stage the exact target's new wheels in advance for the VM's Python and architecture, and check free disk, RAM and headless rendering using synthetic inputs. Record the old SHA and back up the existing environment to restore at its original path, plus external SQLite via its backup procedure. Under the shared operation lock, perform a reviewed one-time install of the verified new wheels into the conventional environment, run `pip check` and offline import/render checks, then activate only the quality-gated exact SHA. Keep the lock through verification or rollback of both code and environment. Subsequent ordinary deployments continue through the existing guard. Coordinate the one-time transition with the automatic main-branch deployment so the incompatible manifest cannot trigger an early rollout. The deferred custom installer remains inactive.

Production validation still includes Oracle VM resource use, controlled end-to-end delivery and rollback, operator acceptance of the sample dashboards, and provider permission for historical retention, derived analytics and redistribution. Historical backfill stays separate and deferred.

The [Checkpoint 4 runbook](../deployment/PERSONAL_FINANCE_MVP_DEPLOYMENT_RUNBOOK.md#v12-checkpoint-4-readiness) records the verified VM baseline, locked dependency transition, isolated smoke test, and the rights gate for enabling persistent collection and historical reporting.
