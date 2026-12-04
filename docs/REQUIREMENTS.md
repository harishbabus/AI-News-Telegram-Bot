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