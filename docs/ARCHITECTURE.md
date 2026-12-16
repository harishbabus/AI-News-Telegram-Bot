# Application Architecture

## Verified current architecture

AI News is a one-shot Python application. The composition root is `app/main.py` and its command is `python -m app.main`. With email enabled it produces a broader SMTP briefing from the same fetch and curation pass that supplies the AI-only Telegram digest. The [AI News module guide](modules/AI_NEWS.md) documents runtime details and [project status](PROJECT_STATUS.md) tracks the validation baseline.

| Path | Responsibility and dependencies |
| --- | --- |
| `app/` | `app/main.py` is the AI News entry point; its settings validate AI News configuration at import. `app/personal_finance_main.py` is an independent, explicitly initialized Finance composition root. `app.config` remains an AI News compatibility layer. |
| `common/` | Shared article dataclass, title deduplication, constants, and standard logging. |
| `news/` | RSS registries, feedparser collection, Telegram HTML formatting and splitting. |
| `services/` | Editorial scoring, publisher verification via HTTP, summarization, and deterministic fallback rendering. |
| `prompts/` | Article-based prompt construction for Telegram and the broader briefing. |
| `providers/` | AIProvider contract, factory, and Gemini and OpenAI SDK adapters. |
| `personal_finance/commodities/` | Commodity models, provider contract, Gold API adapter, ratio retrieval service, freshness policy, typed feature coordinator, and plain-text section formatter. The package imports independently of AI News and application settings. |
| `personal_finance/report.py` | Generic immutable report sections and a pure composer for an explicit reporting date. Has no commodity dependencies. |
| `personal_finance/settings.py` | Explicit loader for immutable finance settings from a supplied mapping or the process environment. Builds a freshness policy only when the feature is enabled. |
| `personal_finance/delivery.py` | Finance report adapter that binds an injected shared transport to an explicit destination and sends validated plain text. |
| `personal_finance/application.py` | Orchestrates one Finance run using the injected feature and delivery adapter. Reports data availability and delivery outcomes separately. |
| `telegram/`, `mailer/` | Configuration-independent Telegram HTTP transport, an AI News compatibility wrapper, and email SMTP delivery. The mailer also renders the briefing HTML. |
| `tests/` | Pytest tests and shared article, feed, and provider fixtures. Mocks replace external dependencies in unit tests. |
| `scripts/`, `.github/workflows/` | Independent VM application runners, cron definition, conventional deployment tooling, and automated quality checks. |
| `docs/` | Engineering context, operational guides, and module documentation. |
| Root dependency files and `pyproject.toml` | Pinned runtime and dev dependencies, Ruff and strict mypy configuration. Black uses its defaults. |

### Components

```mermaid
flowchart LR
    Job[VM cron] --> Main[app.main]
    Main --> RSS[RSS fetch and deduplication]
    Main --> Curate[Editorial scoring and verification]
    Main --> Factory[ProviderFactory]
    Factory --> Provider[Gemini or OpenAI adapter]
    Main --> Services[Summary and briefing services]
    Services --> Provider
    Services --> Prompts[Prompt builders and fallbacks]
    Main --> TG[Telegram formatter and AI News sender]
    Main --> Mail[Optional HTML formatter and SMTP sender]
    Main --> Settings[Environment settings]
    TG --> Settings
    TG --> Transport[Shared Telegram transport]
    Provider --> Settings
```

### Execution sequence

```mermaid
sequenceDiagram
    participant Job as Scheduler
    participant App as app.main
    participant Factory as ProviderFactory
    participant News as RSS and curation
    participant LLM as Summary services and selected provider
    participant TG as Telegram
    participant Mail as SMTP
    Job->>App: Start Python process and validate settings during import
    App->>Factory: Resolve configured AIProvider
    Factory-->>App: Provider instance
    alt Email enabled
        App->>News: Fetch broad feeds and deduplicate
    else Telegram only
        App->>News: Fetch AI feeds and deduplicate
    end
    News->>News: Preselect, verify publisher pages, and rank
    News-->>App: Curated candidates
    opt AI candidates available
        App->>LLM: Generate editorial digest with injected provider
        LLM-->>App: AI text or article-based fallback
        App->>TG: Format, split, and deliver digest
    end
    opt Email enabled and broad candidates available
        App->>LLM: Generate briefing with same provider
        LLM-->>App: Briefing text or article-based fallback
        App->>Mail: Send plain text and HTML
    end
```

### Configuration, injection, and operations

- `app.settings` calls its loader when imported. The app requires Telegram credentials and the selected provider key. Email is opt-in and requires sender, recipient, and password when enabled. SMTP port conversion always happens. `app.config` exports compatibility constants used by Telegram and provider adapters.
- `ProviderFactory.get_provider()` resolves the adapter from the configured provider name. The entry point passes the same typed provider instance to `summarize_news` and `generate_daily_briefing`. The services can accept mock providers. Adapter construction still reads global credential configuration.
- The AI News wrapper `send_message(message: str) -> bool` passes the configured bot token and chat ID to shared Telegram transport with HTML mode and the existing 30-second timeout. The standard INFO logger timestamps progress and failures. `scripts/run.sh` preserves `logs/cron.log`; `scripts/run_personal_finance.sh` appends to a separate Finance log. Both record sanitized runner events separately and use the same stable advisory lock.
- The local virtual environment uses Python 3.14. The quality workflow tests Python 3.12 and 3.14, and runs Ruff, Black, and strict MyPy once on Python 3.14. The former scheduled Actions digest file was removed from the validation branch; VM cron is the intended production scheduler. Ruff targets Python 3.12 and mypy targets 3.14.
- The consolidated [quality and deployment workflow](../.github/workflows/quality.yml) runs the production job only on pushes to `main` after static quality and both Linux regression jobs pass. Validation-branch pushes run quality checks. `scripts/deploy.sh` accepts an explicit full commit, uses the shared runner lock, and refuses dependency manifest changes. Dependency installation is outside that script. The VM cron template runs the AI News runner explicitly through Bash. See the [MVP deployment runbook](deployment/PERSONAL_FINANCE_MVP_DEPLOYMENT_RUNBOOK.md) and the historical [deployment and scheduler audit](deployment/DEPLOYMENT_AND_SCHEDULER_AUDIT.md).

### Telegram transport

Before Phase 1.11, `telegram.bot.send_message(message)` imported AI News credentials and directly posted form data with a 30-second timeout, HTML mode, and disabled previews. `app.main` called it for each already-formatted digest or fallback chunk, in order. The sender returned a Boolean for ordinary API or request failure, checked a truthy `ok`, and could log request exceptions, chat IDs, and raw Telegram error details.

`TelegramTransport(bot_token, timeout=10.0).send_message(chat_id, message, parse_mode=None)` receives the token at construction and an explicit destination per request. The shared transport uses one HTTPS form POST with normal TLS verification, no redirect following or retries, and Requests environment configuration disabled. The timeout applies separately to connection and reads. Plain text omits the parse-mode field. Existing HTML passes through verbatim. The transport returns `True` only for a 2xx response with a JSON object and Boolean `ok: true`. Expected failures return `False`. Routine logs use sanitized categories and HTTP status. A scoped connection-pool filter drops token-bearing send paths from urllib3 debug output.

`PersonalFinanceTelegramDelivery(transport, chat_id=...)` binds a trimmed nonblank destination. Its `send_report(report)` accepts no route override and sends one unchanged plain-text report. The adapter validates report type, nonblank content, Unicode validity, and a local limit of 4,000 UTF-16 code units before delegating. It propagates the transport Boolean and has no settings, report composition, or calculation dependencies. The Finance entry point constructs this adapter using validated Finance settings and injects it into the application service.

### Known limitations

- The AI News compatibility wrapper still selects its configured destination. Finance callers can bind an explicit destination through the adapter. Production wiring, bot permissions, and verification of destination identity remain integration tasks.
- Failed Telegram sends are logged but their return values are ignored by the orchestration loop. The outer exception handler logs unexpected failures without explicitly returning a failing exit status.
- Best-effort publisher verification, in-memory deduplication, sequential RSS fetches, and hard splitting of long HTML paragraphs remain limitations.
- VM cron is the production scheduler for both applications. The historical Actions digest and legacy deployment workflows were removed from the active production path during the MVP rollout.

### Personal Finance domain

The Finance settings module performs no import-time loading or validation. A caller explicitly loads Finance credentials, a dedicated chat, and feature settings. Loading neither initializes dotenv nor imports AI News settings or Telegram. The independent Finance entry point owns dotenv initialization. Optional comparison with the AI News destination detects equivalent identifiers locally, and actual destination verification remains an integration responsibility.

The Personal Finance models validate quotes and calculate ratios in-process. `GoldApiProvider` satisfies the synchronous `CommodityMarketDataProvider` protocol using Requests. It turns an XAU or XAG USD spot response into a validated domain quote or raises `CommodityMarketDataError`. The adapter imports independently of application settings. See the [finance module guide](modules/PERSONAL_FINANCE.md).

`GoldSilverRatioService` depends on the provider protocol and an injected clock that defaults to UTC. It retrieves gold and then silver, reads the clock after both retrievals succeed, and constructs the domain object. Provider errors propagate unchanged. The domain model validates symbols, currency and unit compatibility, and an aware calculation timestamp.

`QuoteFreshnessPolicy` independently assesses a ratio at its calculation timestamp. It normalizes all instants to UTC, preserves signed quote ages and absolute skew, and returns all applicable issues in stable order. All three limits are supplied explicitly. The retrieval service and Gold API adapter do not apply the policy.

`GoldSilverRatioFeature` receives the retrieval service and freshness policy. It calls each once and returns an immutable accepted or rejected result containing the original ratio and assessment. Retrieval and domain-validation errors propagate before assessment. Acceptance is evaluated at calculation time and does not establish the accuracy or market timeliness of the underlying quotes.

`format_gold_silver_ratio_result` branches on the typed outcome. It delegates accepted results to the existing commodity formatter, and renders rejected results as unavailable with all reasons in issue order. Both paths share source attribution and provider-update timestamps in Asia/Kolkata. The commodity presentation module creates generic `FinanceReportSection` values. The composer takes those prepared sections, in caller order, and an explicit date. Retrieval failures happen before there is a feature result and remain an application-service responsibility. If delivery uses the current HTML parse mode, the transport boundary must escape the plain text.

`PersonalFinanceApplicationService` receives an optional feature and an explicit delivery adapter. With a feature present, it evaluates once, prepares one section, composes for the supplied date, and attempts delivery once. It catches only `CommodityMarketDataError` from feature evaluation and substitutes a fixed unavailable section containing no provider details. Formatting, composition, delivery, and domain validation exceptions otherwise propagate. An absent feature skips the entire run. The immutable result separates run status from quote availability. The independent Finance entry point loads settings and assembles dependencies.

### Independent Personal Finance entry point

`app.personal_finance_main` is the Finance composition root and runs with `python -m app.personal_finance_main`. Importing it does not load dotenv, validate configuration, create logging handlers, construct runtime dependencies, or access the network. During `main()`, it loads only `<repository-root>/.env` with `override=False`; process environment values take precedence, and a missing file is harmless. It then validates `PersonalFinanceSettings` before creating any network-capable dependency. It does not import `app.settings`, `app.config`, `app.main`, AI providers, AI News services, or the configured `telegram.bot` wrapper.

When the ratio feature is enabled, the entry point passes the configured Gold API timeout to `GoldApiProvider`, reuses the policy already stored in settings, and constructs the existing ratio service and feature. When disabled, it constructs none of those commodity dependencies and the application service returns SKIPPED. It builds `TelegramTransport` with the explicit shared token and its own timeout default, binds the configured Finance destination through `PersonalFinanceTelegramDelivery`, and injects both dependencies into `PersonalFinanceApplicationService`.

The reporting date is derived from an aware UTC instant converted to fixed UTC+05:30 (IST), independent of the host timezone and IANA timezone database availability. Logging is initialized during explicit execution only. Configuration errors return 2. SUCCESS and SKIPPED return 0, FAILED returns 1, DEGRADED returns 3, and unexpected ordinary exceptions return 4. The unexpected-error boundary logs only the stage and exception type. No process-level handler catches `KeyboardInterrupt` or `SystemExit`.

## Proposed target architecture

Evolve this repository into a modular monolith for personal intelligence. AI News and Personal Finance have independent commands, orchestration, and configuration. They share infrastructure such as Telegram transport and logging where practical. Each domain owns its models and can be tested without external calls. Keep shared infrastructure independent of either domain's startup validation. See the [decision register](DECISIONS.md) and [finance design](modules/PERSONAL_FINANCE.md).

Technology News, Learning Assistant, Personal Alerts, Investment Tracking, and other personal intelligence services are conceptual extensions awaiting approval.

## Earlier architecture reference

The original architecture notes below retain the project history, deployment rationale, and earlier examples. Use the verified architecture above and the AI News module guide for the current delivery flow and scheduling definitions.

This document describes the architecture of the AI News Telegram Bot, the responsibilities of each module, and the design decisions behind the implementation.

---

# Table of Contents

- Architecture Overview
- Design Principles
- High-Level Workflow
- Project Structure
- Module Responsibilities
- Execution Flow
- Provider Architecture
- Data Flow
- Deployment Architecture
- Configuration Management
- Logging
- Future Enhancements

---

# Architecture Overview

The AI News Telegram Bot is a modular Python application that automates the collection, summarization, and delivery of Artificial Intelligence news.

The application follows a layered architecture where each module has a single responsibility.

```mermaid
graph TD

classDiagram

class BaseProvider {
    +summarize()
}

class GeminiProvider
class OpenAIProvider

BaseProvider <|-- GeminiProvider
BaseProvider <|-- OpenAIProvider

class ProviderFactory {
    +get_provider()
}

ProviderFactory --> BaseProvider


A[RSS News Sources]
--> B[News Fetcher]

B --> C[Remove Duplicates]

C --> D[News Formatter]

D --> E[Summarizer Service]

E --> F[Provider Factory]

F --> G[Gemini Provider]

F --> H[OpenAI Provider]

G --> I[Telegram Bot]

H --> I

I --> J[Telegram Chat]
```

---

# Design Principles

The application is designed around the following software engineering principles.

## Separation of Concerns

Each package performs a single responsibility.

Examples:

- Fetching news
- Formatting content
- AI summarization
- Telegram communication

Each responsibility is isolated from the others.

---

## Modular Design

Features are organized into packages.

Benefits:

- Easier maintenance
- Better readability
- Easier testing
- Easier extension

---

## Provider Pattern

Different AI providers implement a common interface.

Current providers:

- Gemini
- OpenAI

Adding another provider should not require changes to the application flow.

---

## Configuration Driven

Sensitive values are stored in environment variables instead of source code.

Examples:

- API Keys
- Telegram Bot Token
- Chat ID

---

# High-Level Workflow

The complete execution flow is shown below.

```mermaid
sequenceDiagram

participant Scheduler

participant Main

participant Fetcher

participant Formatter

participant Summarizer

participant Provider

participant Telegram

Scheduler->>Main: Execute application

Main->>Fetcher: Fetch RSS feeds

Fetcher-->>Main: News Articles

Main->>Formatter: Format News

Formatter-->>Main: Formatted Content

Main->>Summarizer: Generate Summary

Summarizer->>Provider: Request Summary

Provider-->>Summarizer: AI Summary

Summarizer-->>Main: Summary

Main->>Telegram: Send Message

Telegram-->>Main: Success
```

---

# Project Structure

```
AI-News-Telegram-Bot
│
├── app/
├── common/
├── news/
├── providers/
├── prompts/
├── services/
├── telegram/
├── scripts/
├── docs/
├── tests/
└── logs/
```

---

# Module Responsibilities

## app

Contains the application entry point.

Responsibilities:

- Start application
- Coordinate workflow
- Load configuration

Files:

```
main.py
config.py
```

---

## common

Contains reusable components shared across the application.

Responsibilities:

- Logging
- Utility functions

Files:

```
logger.py
utils.py
```

---

## news

Responsible for collecting and preparing news.

Responsibilities:

- RSS feed retrieval
- Duplicate removal
- Message formatting

Files:

```
fetcher.py

formatter.py

sources.py
```

---

## providers

Contains implementations of AI providers.

Current providers:

- Gemini
- OpenAI

Responsibilities:

- Connect to AI API
- Generate summaries
- Return standardized responses

---

## prompts

Contains reusable prompt templates.

Separating prompts from provider logic makes prompts:

- easier to maintain
- reusable
- version controlled

---

## services

Contains business logic.

Current service:

```
summarizer.py
```

Responsibilities:

- Build prompts
- Call provider factory
- Return summaries

---

## telegram

Responsible for communication with Telegram.

Responsibilities:

- Split long messages
- Send messages
- Handle Telegram API

---

## scripts

Contains automation scripts.

Examples:

```
run.sh

deploy.sh
```

---

## docs

Contains project documentation.

---

## tests

Contains unit tests.

---

# Execution Flow

The following diagram shows the internal execution.

```mermaid
flowchart LR

A[main.py]

--> B[get_latest_news]

--> C[remove_duplicates]

--> D[create_digest]

--> E[summarize_news]

--> F[split_message]

--> G[send_message]
```

---

# Provider Architecture

The project uses the Provider Pattern.

```mermaid
graph TD

A[Summarizer Service]

--> B[Provider Factory]

B --> C[Gemini Provider]

B --> D[OpenAI Provider]
```

Advantages:

- Loose coupling
- Easy extensibility
- Cleaner code
- Easier testing

Future providers may include:

- Claude
- Azure OpenAI
- Ollama
- HuggingFace
- Groq

---

# Data Flow

The application processes data in the following order.

```text
RSS Feed

↓

News Articles

↓

Remove Duplicates

↓

Formatted News

↓

Prompt Creation

↓

AI Summary

↓

Telegram Message

↓

Telegram Chat
```

---

# Deployment Architecture

Production deployment uses Oracle Cloud.

```mermaid
graph TD

A[Developer]

--> B[GitHub Repository]

B --> C[GitHub Actions]

C --> D[SSH]

D --> E[Oracle Cloud VM]

E --> F[deploy.sh]

F --> G[Git Pull]

G --> H[Cron Scheduler]

H --> I[python -m app.main]
```

Responsibilities:

GitHub Actions

- Deployment

Oracle VM

- Hosting

Cron

- Scheduling

Application

- Business Logic

---

# Configuration Management

Application configuration is centralized.

Configuration source:

```
.env
```

Examples:

- BOT_TOKEN
- CHAT_ID
- AI_PROVIDER
- GEMINI_API_KEY
- OPENAI_API_KEY

The application reads these values during startup.

---

# Logging

Logging is centralized.

Current logger:

```
common/logger.py
```

Logging should be used instead of print statements.

Benefits:

- Easier debugging
- Production monitoring
- Persistent logs

---

# Design Decisions

## Why use Packages?

Packages group related functionality together, improving maintainability and scalability.

---

## Why use the Provider Pattern?

To allow multiple AI providers without changing the application workflow.

---

## Why separate prompts?

Prompt engineering evolves independently of provider implementations. Keeping prompts separate makes them reusable and easier to update.

---

## Why use Cron instead of GitHub Scheduled Workflows?

The application is deployed on an Oracle Cloud VM, which runs continuously. Cron provides:

- Better reliability
- Simpler scheduling
- Full control over execution
- Independence from GitHub Actions

GitHub Actions is used exclusively for deployment.

---

## Why Oracle Cloud?

Oracle Cloud Always Free provides:

- Persistent virtual machine
- SSH access
- Cron scheduling
- No recurring hosting cost for eligible resources

---

# Future Architecture

Planned enhancements include:

```text
                +------------------+
                |  RSS Sources     |
                +--------+---------+
                         |
                         v
                 News Processing
                         |
          +--------------+-------------+
          |                            |
          v                            v
   AI Summarization           Duplicate Detection
          |                            |
          +--------------+-------------+
                         |
                  Category Classification
                         |
                         v
                  Storage Database
                         |
          +--------------+-------------+
          |                            |
          v                            v
      Telegram                    Email Digest
          |
          v
      Slack / Discord
```

---

# Summary

The AI News Telegram Bot is designed as a modular, extensible, and maintainable application.

The architecture emphasizes:

- Separation of Concerns
- Provider Pattern
- Modular Packages
- Configuration Management
- Automated Deployment
- Production Scheduling
- Extensibility

This design allows new AI providers, news sources, messaging platforms, and deployment targets to be added with minimal impact on the existing codebase.

## Related Documentation

- README.md — Project overview and quick start
- ARCHITECTURE.md — System design and module interactions
- DEVELOPMENT.md — Local development and contribution guide
- DEPLOYMENT.md — Oracle Cloud deployment instructions
- CI_CD.md — Deployment automation pipeline
## v6 news-quality curation

The delivery format introduced in v5 is intentionally unchanged. v6 tightens the
candidate set before either LLM prompt is generated:

- category-specific freshness windows reject stale dated stories;
- implausibly future-dated entries are rejected;
- primary sources are explicitly tagged and preferred;
- Google News is used as discovery transport for selected categories, while known
  publishers such as Reuters, TechCrunch, TM Forum and Light Reading are upgraded
  to `established` evidence;
- discovery-only extraordinary claims are excluded by prompt policy unless the
  supplied candidate set also contains primary or established support;
- obvious syndicated-title duplicates are removed before summarisation;
- the Python Insider feed uses its current official `/rss.xml` endpoint;
- parser content-type warnings no longer discard a feed when usable entries were
  successfully parsed.

## Phase 1.15 integration review

The independent Finance composition path was exercised from settings loading through mocked commodity and Telegram HTTP. Acceptance, stale/skew/future quotes, retrieval failures, invalid quote payloads, Telegram rejection and timeout, disabled mode, configuration failures, degraded execution, and unexpected failures are covered. No additional runtime abstraction or behavior change was required.

The shared Telegram transport intentionally requires Telegram's JSON `ok: true` in addition to HTTP success, disables redirects and Requests environment overrides, and sanitizes failure logging. These are not strict behavioral equivalences with the older wrapper. Deployments that depend on environment-configured HTTP proxies need direct-egress verification before activation. AI News formatting, chunking, destination, preview suppression, timeout, and call ordering remain covered by the original regression cases.

See [Personal Finance release readiness](modules/PERSONAL_FINANCE_RELEASE_READINESS.md) for requirements traceability, offline safeguards, compatibility evidence, platform limits, and production activation blockers. Local integration evidence does not verify live provider quality, Telegram group identity, bot permissions, Oracle VM compatibility, or scheduler operation.


## Quality CI and deployment boundary

The local quality workflow validates the repository on Python 3.12 and 3.14, while Ruff, Black, and strict MyPy run once on Python 3.14. Application tests use synthetic configuration and a Python-level DNS/socket guard; production secrets are not supplied to quality jobs. A deployment job is defined only as an explicitly inactive gate (`false` condition), depends on every required quality job, and carries the push event SHA as a future target contract. The separate push-triggered local deployment workflow has been removed. No production deployment occurred, and hosted GitHub workflow state is not changed until local changes are pushed.

The approved deployment target uses versioned releases, release-matched dependency environments, external shared configuration/log/lock state, one shared application/deployment lock, and exact commit validation. Application runners and their shared lock are now implemented locally; deployment lock integration, release switching, rollback, and scheduler migration remain deferred. VM cron is the target production scheduler; removal of the Actions AI News delivery path is a separately controlled migration. See [quality CI and deployment gating](deployment/QUALITY_CI_AND_DEPLOYMENT_GATING.md) and [deployment infrastructure design](deployment/DEPLOYMENT_INFRASTRUCTURE_DESIGN.md).

### Shared application runners

Phase 1.16.6C adds independent Bash runners for `app.main` and `app.personal_finance_main` that share `scripts/runner_common.sh`. Linux `flock` serializes both under one stable state path; the runner preserves the Python exit status and appends each application's output to its own log. New operational paths use restrictive `umask 077`, while existing modes are checked and never changed automatically. Linux locking behavior remains pending Ubuntu CI execution because local WSL/Bash is unavailable. See [Application Runners and Operational Locking](deployment/APPLICATION_RUNNERS_AND_OPERATIONAL_LOCKING.md).

### Proposed release deployment layout

The approved high-level deployment target uses versioned releases, per-release dependency environments, external shared configuration/log/state, and a stable lock. D.1's release layout/lifecycle design is accepted as the basis for local implementation. D.2 adds a local Linux-only exact-SHA source preparation component that publishes a `source_prepared` release without activating it. Linux runtime verification for that component, dependency setup, activation, deployment, rollback, and Oracle VM behavior remain pending. See [Release Layout and Lifecycle Contracts](deployment/RELEASE_LAYOUT_AND_LIFECYCLE.md) and [Exact-SHA Candidate Preparation](deployment/EXACT_SHA_CANDIDATE_PREPARATION.md).


## D.2-V.1A

D.2-V.1A validates each candidate parent and the exact source-prepared metadata schema on reuse. Linux verification of the publication and filesystem changes remains pending.


## Proposed D.3.1 dependency preparation

The [dependency environment contract](deployment/DEPENDENCY_ENVIRONMENT_DESIGN_AND_CONTRACT.md) proposes one final-path Python environment per eligible exact-SHA release, with release-bound evidence and separate application validation.


## D.3.2-V.1A writer supervision

Scoped dependency bootstrap uses a private live supervisor and the existing shared lock. A pre-armed persistent writer guard protects ordinary operations if the bootstrap cannot prove termination.

## Personal Finance historical market architecture (V1.2)

Checkpoint 1 adds `personal_finance.history` as a persistence boundary behind `MarketObservationRepository`; the current implementation is `SQLiteMarketObservationRepository` using stdlib `sqlite3`. The application maps validated provider results into immutable observation records and persists them before Telegram delivery. Storage errors are isolated: current report delivery can continue with explicit historical-data unavailability. SQLite is external operational state, selected by absolute `FINANCE_MARKET_HISTORY_PATH`, and must remain outside the Git checkout and deployment artifacts. POSIX storage uses private directory/file modes 0700/0600. Schema v1 separates observations from source-observation associations so derived INR prices and ratios remain reproducible from their compatible inputs.

Scheduled spot snapshots use an IST report date and first-valid-row idempotency. Currency reference observations retain the provider effective date and are keyed by pair/date/value so reusing a rate is not represented as a new publication. Observation types keep scheduled spot snapshots distinct from historical closes and published currency reference rates. No historical backfill, analytics, chart renderer, media delivery, or schema migration is implemented by Checkpoint 1.

Checkpoint 2 loads compatible observations after persistence and calculates point-in-time Decimal analytics. The current text report adds dated comparisons of stored observations, with independent history failure handling. Checkpoint 3 renders one Agg dashboard at a time from that structured history. Finance sends text first and uses the shared Telegram transport for photo or album upload. Rendering and media delivery have separate status fields and yield degraded execution on failure after accepted text. Backfill remains a separate operation. Historical source data must not be fabricated or silently mixed across observation types, and historical INR valuations require contemporaneous compatible FX inputs. Gold API and Frankfurter storage/redistribution rights remain unresolved; checkpoint analytics/backfill and graphical distribution must honor those gates. Matplotlib 3.11.2 uses binary wheels for the hosted Python versions. Oracle VM resource validation and the controlled conventional dependency transition remain release gates. The deferred custom release installer stays inactive. See [V1.2 requirements](REQUIREMENTS.md#v12--historical-public-market-monitoring), the [Personal Finance module guide](modules/PERSONAL_FINANCE.md), and [ADR-037](DECISIONS.md#adr-037-personal-finance-daily-market-history).
