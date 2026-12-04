# Personal Finance

## Purpose and initial scope

Personal Finance will deliver automated market information, indicators, analytics, and alerts through Telegram. Its first feature is a daily Gold–Silver Ratio report. The commodity models, provider protocol, single-quote Gold API adapter, and commodities section formatter are implemented. Full report composition, delivery, and scheduling are future work.

## Implemented package and proposed extensions

Phases 1.1 through 1.5 implemented these files.

```text
personal_finance/
    __init__.py
    commodities/
        __init__.py
        models.py
        exceptions.py
        provider.py
        gold_api_provider.py
        formatter.py
tests/
    personal_finance/
        __init__.py
        test_commodities_models.py
        test_commodity_provider.py
        test_commodity_formatter.py
        test_gold_api_provider.py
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

## Configuration and Telegram

The proposal reuses `BOT_TOKEN` and introduces `PERSONAL_FINANCE_CHAT_ID`. Preserve `CHAT_ID` for AI News. Today Telegram imports `app.config`, which triggers `app.settings` validation for Telegram and AI provider credentials, along with SMTP port parsing. Finance needs an independently validated configuration and a Telegram transport path that can be imported and used without importing AI News settings or requiring Gemini/OpenAI credentials.

The current `send_message(message: str) -> bool` uses one global chat ID. A possible compatible interface is `send_message(message: str, chat_id: str | None = None) -> bool`. Validate the finance destination before dispatch and always pass it explicitly. An absent destination must fail finance configuration before any delivery. Preserve existing AI News call behavior.

## Commodities section

`format_gold_silver_ratio(ratio: GoldSilverRatio) -> str` is a pure function. It consumes an existing ratio and returns plain text. The heading and date of a complete Personal Finance report belong to the future composer.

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

## Scheduling and storage

Preserve the AI News command `python -m app.main` and its existing schedule. The proposed finance command is `python -m app.personal_finance_main`. Run the jobs independently. The proposed 07:05 IST finance schedule requires approval and verification of the production timezone before setting cron. SQLite is a future historical storage proposal. Phase 1 excludes a database unless separately approved.

## Testing

Phase 1.1 tests cover the domain models. Phase 1.2 tests use an in-memory provider to verify the protocol. Phase 1.4 tests exercise the Requests adapter with offline response objects. Phase 1.5 tests cover complete section output, rounding and precision, date rollover, same and distinct sources, and alternate currencies and units. Separate credential-free processes verified adapter construction and formatter execution with outbound connections blocked. See [project status](../PROJECT_STATUS.md) for measured results. Future tests will cover routing, orchestration, configuration, and independent execution.
