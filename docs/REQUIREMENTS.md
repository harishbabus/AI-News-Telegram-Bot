# Project requirements

## Verified AI News functionality

- Fetch articles from configured RSS sources, normalize entries, and filter dated articles by category freshness.
- Deduplicate candidates by normalized and near-matching titles, then select, verify, and rank articles for editorial relevance and publisher diversity.
- Generate an editorial digest through configurable Gemini or OpenAI providers and use article-based fallback content when generation fails or is empty.
- Format the AI-only digest for Telegram HTML, split long messages, and deliver to the configured chat.
- Optionally generate a broader four-section briefing and send plain text and HTML by SMTP.
- Support scheduled execution and log application progress and errors. The repository defines VM cron and GitHub Actions schedules. Live scheduler status requires operational confirmation.

## Approved Personal Finance requirements

- Introduce an independently executable Personal Finance module. Its first capability collects commodity market information and calculates the daily Gold–Silver Ratio.
- Deliver reports to a separate Telegram group and reuse shared Telegram infrastructure where practical.
- Preserve AI News behavior and scheduling. Finance configuration and failures must be isolated from AI News, including execution without AI provider credentials.
- Design the finance domain to accommodate further financial features without major architectural changes.

## Non-functional requirements

| Area | Requirement |
| --- | --- |
| Maintainability and extensibility | Keep application boundaries clear and domain logic separate from external services. Use small, typed changes and reuse infrastructure where practical. |
| Testability and automated validation | Exercise domain behavior and entry-point wiring with deterministic tests and mocked external APIs. Use Ruff, Black, strict mypy, pytest, and coverage. |
| Reliability and fault isolation | Validate required inputs, handle dependency failures explicitly, and isolate independently scheduled jobs. |
| Configuration security | Keep credentials in the runtime environment or local ignored configuration. Avoid hardcoded secrets and sensitive logging. |
| Financial accuracy | Use Decimal, validate compatible quote currencies and units, and round only for presentation. |
| Timezone correctness | Use timezone-aware timestamps and confirm the scheduler timezone before translating local schedules. |
| Infrastructure cost | Prefer the existing repository, VM, and scheduling infrastructure where practical. |
| Backward compatibility | Preserve AI News configuration and delivery unless a change is explicitly approved. |

## Proposed future functionality

Historical commodity analytics, broader market indicators, investment tracking, financial intelligence, and additional independent information services are planning items. See the [roadmap](ROADMAP.md) and [decision register](DECISIONS.md) for approval boundaries.

## V1.2 — historical public-market monitoring

The approved V1.2 scope is limited to public market data. Zerodha, Kite, SBI PPF, personal portfolios, paid APIs, and trading remain deferred. Preserve AI News behavior and both production schedules.

### Historical observations and analytics

- Record daily gold USD/troy-ounce and silver USD/troy-ounce scheduled snapshots; derived gold INR/10 g, silver INR/kg, and Gold–Silver Ratio; and published USD/INR and EUR/INR reference rates.
- Use SQLite from the Python standard library, outside the Git checkout, with secure file permissions, exact Decimal values, IST scheduled dates, provider/effective and collection timestamps, source/type/quality metadata, and traceable links from derived values to their original inputs. Persistence must be idempotent and must not replace valid observations with stale or invalid data.
- Historical backfill is separate, resumable, rate-limit-aware, and permitted only after provider access and applicable storage, derived-data, and redistribution rights are established. Never fabricate observations. Do not mix historical closes and scheduled spot snapshots for comparable returns. Historical INR values require compatible historical FX observations available no later than the commodity observation; never apply today's FX rate to historical prices.
- Calculate previous-day values and changes; 1D, 7D, 30D, and 90D returns; observed period highs/lows; 7-day and 30-day moving averages; gold-versus-silver relative performance; historical ratio; USD and INR commodity performance; and the difference between USD and INR returns. Use documented calendar-date comparison targets and bounded fallback rules, report actual comparison dates and coverage, and mark insufficient or unavailable values explicitly. Partial moving averages must be labeled. Observed daily values are not intraday highs/lows.

### Graphical and Telegram reporting

- Produce up to three dark-theme, mobile-readable PNG dashboards using headless Matplotlib rendering: (1) separate gold and silver price views plus grouped USD and INR period-return comparisons for 1D/7D/30D/90D; (2) historical Gold–Silver Ratio, eligible moving averages, 30-day observed range, and 1D/7D/30D/90D percentage-change bars; (3) USD/INR and EUR/INR history, reference dates and sources, 30-day observed ranges, and grouped 1D/7D/30D/90D currency movements.
- Charts use stored compatible observations only, show actual coverage dates and units, display up to 90 days where available, do not interpolate missing prices, and represent unavailable returns as unavailable. Use labels/patterns as well as color for return direction. Factual performance descriptions are allowed; investment recommendations are not.
- Send one compact text summary followed by available dashboards as one Telegram media group (or a single photo when only one is available). If no chart has sufficient data, send the text summary and state that history is accumulating. Text delivery, rendering, and image delivery failures are tracked independently; chart failure must not block valid text, and partial media failure must not be reported as full success. Do not add retries that may duplicate a report.
- Daily execution collects and validates current observations, persists them, calculates analytics, composes text and charts, delivers text then media, and records execution and delivery outcomes. Daily execution never performs historical backfill. Historical persistence failure should preserve current reporting where possible and explicitly indicate history unavailability. Render dashboards sequentially where practical, close Matplotlib figures, and use memory or securely managed temporary files that are removed after use.

### Constraints and approval gates

- Gold API historical storage/derivation/redistribution terms and Frankfurter contributor-data terms remain unresolved. Backfill and ongoing redistribution must respect applicable terms; free live access alone does not establish historical rights.
- Matplotlib is approved for the graphical-reporting dependency after Python 3.12/3.14 and Linux wheel validation. Oracle VM resource/rendering checks and a controlled dependency transition are required before deployment. The deferred custom release installer remains inactive.
- Use synthetic offline fixtures, mock external services, validate persistent-data integrity/backup behavior, test independent provider and delivery failures, and preserve Telegram transport and AI News regression behavior. No database server, ORM, external chart service, portfolio integration, or unnecessary infrastructure is in scope.
