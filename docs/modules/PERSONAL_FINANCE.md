# Personal Finance

## Purpose and initial scope

Personal Finance will deliver automated market information, indicators, analytics, and alerts through Telegram. Its first feature is a daily Gold–Silver Ratio report. The commodity domain, retrieval, freshness, typed feature outcomes, section formatting, and generic report composition are implemented. Application-level orchestration, delivery, and scheduling are future work.

## Implemented package and proposed extensions

Phases 1.1 through 1.9 implemented these files.

```text
personal_finance/
    __init__.py
    report.py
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
```

The proposed structure adds an entry point under `app/`, orchestration under `services/`, and a runner under `scripts/` when those steps are approved.

Market data, currencies, fixed income, portfolio, indicators, alerts, and analytics are conceptual future domain packages.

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

The proposal reuses `BOT_TOKEN` and introduces `PERSONAL_FINANCE_CHAT_ID`. Preserve `CHAT_ID` for AI News. Today Telegram imports `app.config`, which triggers `app.settings` validation for Telegram and AI provider credentials, along with SMTP port parsing. Finance needs an independently validated configuration and a Telegram transport path that can be imported and used without importing AI News settings or requiring Gemini/OpenAI credentials.

The current `send_message(message: str) -> bool` uses one global chat ID. A possible compatible interface is `send_message(message: str, chat_id: str | None = None) -> bool`. Validate the finance destination before dispatch and always pass it explicitly. An absent destination must fail finance configuration before any delivery. Preserve existing AI News call behavior.

## Commodities section

`format_gold_silver_ratio(ratio: GoldSilverRatio) -> str` is a pure function. It consumes an existing ratio and returns a plain-text section. The report composer supplies the daily heading and date.

Prices and the ratio use grouping separators and two-decimal `ROUND_HALF_UP` display, with enough local Decimal precision to evaluate the model's ratio property from the unrounded prices. A positive amount that would display as zero is shown as `<0.01`, with any currency prefix placed after the less-than sign. USD uses `$` and other currencies display their identifiers. The formatter preserves the unit, abbreviates recognized troy-ounce labels to `troy oz`, and explains the ratio using the supplied unit. Shared sources appear once and different sources appear on separate gold and silver lines.

Each original quote timestamp is rendered separately in Asia/Kolkata using an ISO-style date and 24-hour time with a zone abbreviation. The existing `tzdata` dependency supports Windows when system zone data is unavailable. These labels refer to provider updates. They do not assert freshness. The formatter uses no provider or application configuration. The current Telegram sender uses HTML parse mode, so future integration must escape plain text such as `<` and `&` at the transport boundary or use a plain-text send mode.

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

Retrieval failures occur before the feature returns a result. A future application service can handle those failures and supply its own unavailable section. Both presentation functions emit literal plain text. HTML escaping remains the delivery layer's responsibility.

## Scheduling and storage

Preserve the AI News command `python -m app.main` and its existing schedule. The proposed finance command is `python -m app.personal_finance_main`. Run the jobs independently. The proposed 07:05 IST finance schedule requires approval and verification of the production timezone before setting cron. SQLite is a future historical storage proposal. Phase 1 excludes a database unless separately approved.

## Testing

Phase 1.1 tests cover the domain models. Phase 1.2 tests use an in-memory provider to verify the protocol. Phase 1.4 tests exercise the Requests adapter with offline response objects. Phase 1.5 tests cover complete section output, rounding and precision, date rollover, same and distinct sources, and alternate currencies and units. Phase 1.6 tests cover retrieval order, UTC and injected clocks, preserved quotes, retrieval failures, and domain validation. Separate credential-free processes verified adapter construction, formatter execution, and feature-service execution with outbound connections blocked. See [project status](../PROJECT_STATUS.md) for measured results.
