# Project status

Last updated 2026-12-06.

## Phase and repository

Current project name is `AI-News-Telegram-Bot`.

GitHub repository [harishbabus/AI-News-Telegram-Bot](https://github.com/harishbabus/AI-News-Telegram-Bot).

Phases 1.1 through 1.5 landed in local checkpoint `e8a3c14` on `main`. Phases 1.6 through 1.9 landed in the second checkpoint `1ed5324`. Phases 1.10 through 1.12 landed in the third checkpoint `a7bcbd0`. Phases 1.13 through 1.15 completed the Personal Finance application service, independent entry point, and release verification; Git Checkpoint 4 packages those changes. Phase 1.16.1 completed a read-only Oracle VM environment/runtime audit. Phase 1.16.2 is next.

## Verified functionality and completed work

- AI News fetches configured feeds, normalizes and deduplicates articles, applies editorial selection and verification, and generates a digest through a configured Gemini or OpenAI adapter. It formats and splits the editorial result for one Telegram chat. Deterministic fallback text covers AI generation failure or empty output.
- Optional email generates and sends a four-section briefing via SMTP. The repository defines VM cron and GitHub Actions scheduling, with live activation unverified.
- Documented architecture, requirements, decisions, roadmap, engineering rules, and both modules. Installed the declared development dependencies and verified the local quality baseline in the repository virtual environment.
- Added `personal_finance/__init__.py`, `personal_finance/commodities/__init__.py`, `personal_finance/commodities/models.py`, `tests/personal_finance/__init__.py`, and `tests/personal_finance/test_commodities_models.py`. The implemented domain validates commodity quotes and derives the Gold–Silver Ratio from comparable prices. See the [Personal Finance module guide](modules/PERSONAL_FINANCE.md).

## Development environment

PowerShell had no active virtual environment. Bare `python` resolved through the WindowsApps alias to the global Python 3.14.5 interpreter at `%LOCALAPPDATA%\Python\pythoncore-3.14-64\python.exe`. Bare `pip` also targeted that global installation (pip 26.1.2). The baseline used the repository's `.venv\Scripts\python.exe` explicitly (Python 3.14.5, 64-bit, pip 26.1.1). Its prefix is the repository's `.venv` directory, with system site packages disabled.

The environment already had all six runtime pins: requests 2.34.2, feedparser 6.0.12, python-dotenv 1.2.2, OpenAI 2.44.0, google-genai 2.10.0, and tzdata 2026.3. The five development tools were absent from this isolated environment. Installed the exact pins and their resolved dependencies into `.venv`: Ruff 0.15.22, Black 26.5.1, mypy 2.3.0, pytest 9.1.1, and pytest-cov 7.1.0 (coverage 7.18.0). Initial package index access failed in the sandbox and the approved retry succeeded. Dependency declarations and existing runtime pins were preserved.

GitHub Actions uses Python 3.14 for quality CI and Python 3.12 for the scheduled digest. The local configuration uses Ruff's Python 3.12 target and 88-character line length, strict mypy with Python 3.14, and Black defaults.

## Phase 0.1 baseline validation

| Check | Result |
| --- | --- |
| Ruff | Passed. |
| Black | Passed. 52 files already formatted. |
| mypy | Passed. No issues in 52 source files. |
| pytest | 85 collected, 85 passed, 0 failed, 0 skipped. |
| pytest with coverage | 85 collected, 85 passed, 0 failed, 0 skipped. |
| pip check | Passed. No broken requirements. |
| git diff --check | Passed. |

Both pytest runs used synthetic settings with dotenv disabled and a process-level guard against network connections and DNS. The coverage data was written to a temporary file to preserve the tracked `.coverage` snapshot.

Each pytest run emitted one `DeprecationWarning` at `google/genai/types.py:42`. The installed Gemini SDK uses Python's private `_UnionGenericAlias`, slated for removal in Python 3.17. No local validation blocker remains.

Overall statement coverage was **93%** (1,586 of 1,702 statements). Application-source coverage was **89%** (913 of 1,028 statements, excluding tests).

| File with uncovered statements | Coverage |
| --- | ---: |
| `app/main.py` | 97% |
| `app/settings.py` | 81% |
| `common/utils.py` | 93% |
| `mailer/sender.py` | 19% |
| `news/fetcher.py` | 90% |
| `providers/base_provider.py` | 83% |
| `providers/gemini_provider.py` | 91% |
| `providers/openai_provider.py` | 48% |
| `services/article_verifier.py` | 88% |
| `services/briefing_service.py` | 86% |
| `services/editorial_scoring.py` | 81% |
| `services/fallback_renderer.py` | 94% |
| `services/summarizer.py` | 95% |
| `telegram/bot.py` | 90% |
| `tests/conftest.py` | 97% |

## Phase 1.1 validation

The project virtual environment ran all local checks on Python 3.14.5. Ruff, Black, strict mypy, `pip check`, and `git diff --check` passed. Black and mypy checked 57 files.

| Check | Result |
| --- | --- |
| Personal Finance tests | 28 passed, 0 failed, 0 skipped. No warnings. |
| Full suite, with and without coverage | Each run collected and passed 113 cases, including all 85 existing cases. 0 failed and 0 skipped. Both runs reported the existing Gemini SDK deprecation warning described above. |
| Overall coverage | 94% (1,703 of 1,821 statements). |
| Application-source coverage | 89% (949 of 1,064 statements, excluding tests). |
| Personal Finance coverage | 100% (36 of 36 statements). |
| Configuration isolation | A fresh Python process imported and used the models with dotenv disabled and `BOT_TOKEN`, `CHAT_ID`, `AI_PROVIDER`, `GEMINI_API_KEY`, and `OPENAI_API_KEY` removed. AI News settings, providers, and Telegram were absent from its loaded modules. |

Tests used synthetic settings and blocked outbound connections and DNS. Coverage used temporary files. No dependencies changed and no Phase 1.1 blockers remain.

## Phase 1.2 validation

Added `personal_finance/commodities/provider.py`, `personal_finance/commodities/exceptions.py`, and `tests/personal_finance/test_commodity_provider.py`. Ruff, Black, strict mypy, `pip check`, and `git diff --check` passed using the project environment where applicable.

The focused finance suite passed 31 tests. Both full-suite runs passed 116 tests with zero failures or skips and the existing Gemini SDK deprecation warning. Statement coverage was 94% overall, 89% for application source, and 98% for Personal Finance. The one uncovered finance statement is the protocol method's placeholder. A separate process imported the protocol and exception with dotenv disabled and Telegram and AI configuration variables removed.

## Phase 1.3 verification and validation

Two read-only requests to Gold API confirmed that its public XAU and XAG endpoints both returned USD price numbers and matching provider update timestamps. The provider documents spot prices per troy ounce. Gold API is suitable with documented limitations for an initial adapter and remains proposed pending owner approval. See the [API contract verification](modules/COMMODITY_MARKET_DATA_API.md) for evidence, mapping, and open questions.

Ruff, Black, strict mypy, `pip check`, and `git diff --check` passed. Pytest collected and passed all 116 tests, including 85 AI News tests and 31 finance tests, with zero failures or skips and the existing Gemini SDK deprecation warning. Tests used synthetic settings and blocked network access, separately from the live probes. Runtime code and dependencies were unchanged. Coverage was not rerun for this documentation-only phase.

## Phase 1.4 validation

Added `personal_finance/commodities/gold_api_provider.py` and `tests/personal_finance/test_gold_api_provider.py`. The adapter makes a single unauthenticated HTTPS request, validates XAU/XAG USD spot quotes per troy ounce, preserves Decimal precision, and translates expected failures to `CommodityMarketDataError`. No live API requests were made.

| Check | Result |
| --- | --- |
| Ruff, Black, strict mypy, `pip check`, `git diff --check` | Passed. Black and mypy checked 62 files. |
| Focused finance suite | 75 passed, including 44 new adapter cases. No warnings. |
| Full suite, with and without coverage | 160 passed, including all 116 earlier cases and all 85 AI News cases. Zero failures or skips. Both runs reported the existing Gemini SDK deprecation warning. |
| Statement coverage | 94% overall (1,909/2,027), 90% application source (1,018/1,133), and 100% Personal Finance (105/105). |
| Adapter coverage | 100% statements (64/64) and branches (18/18). No adapter lines uncovered. |

Python 3.14.5 ran the full validation. A fresh process imported and constructed the adapter with dotenv disabled, six application configuration variables removed, and outbound connections and DNS blocked. AI News settings, providers, and Telegram were absent from its imported modules. The two new files passed a Python 3.12 grammar check, and the adapter uses APIs available on 3.12. No local 3.12 interpreter was available for runtime verification. Provider selection and the quote basis are approved. No Phase 1.4 implementation blockers remain.

## Phase 1.5 validation

Added `personal_finance/commodities/formatter.py` and `tests/personal_finance/test_commodity_formatter.py`. The pure formatter produces a plain-text commodities section from an existing ratio. It presents the unrounded quotes and ratio with two-decimal display rounding, includes the quote sources and both provider timestamps, and uses the existing timezone data for Asia/Kolkata.

| Check | Result |
| --- | --- |
| Ruff, Black, strict mypy, `pip check`, `git diff --check` | Passed. Black and mypy checked 64 files. |
| Focused finance suite | 90 passed, including 15 new formatter cases. No warnings. |
| Full suite, with and without coverage | 175 passed in each run, including all 160 previous cases and all 85 AI News cases. Zero failures or skips. Each run reported the existing Gemini SDK deprecation warning. |
| Statement coverage | 94% overall (1,994/2,112), 90% application source (1,050/1,165), and 100% Personal Finance (137/137). |
| Formatter coverage | 100% statements (32/32) and branches (4/4). |

Validation ran in the project environment on Python 3.14.5. The new files passed a Python 3.12 grammar check. A local Python 3.12 runtime was unavailable. A fresh process rendered the section with all six configuration variables removed, dotenv disabled, and outbound connections and DNS blocked. AI News settings, AI providers, Telegram, and the Gold API adapter were absent from the process's imported modules. No dependencies changed. No Phase 1.5 implementation blockers remain.

## Phase 1.6 validation

Added `personal_finance/commodities/service.py` and `tests/personal_finance/test_gold_silver_ratio_service.py`. The service injects a synchronous provider and clock, reads gold then silver, and preserves both quotes in the domain result. Retrieval failures propagate unchanged and domain validation remains in `GoldSilverRatio`.

| Check | Result |
| --- | --- |
| Ruff, Black, strict mypy, `pip check`, `git diff --check` | Passed. Black and mypy checked 66 files. |
| Focused Finance suite | 99 passed, including 9 new service cases. No warnings. |
| Full suite, with and without coverage | 184 passed in each run, including all 175 previous cases and all 85 AI News cases. Zero failures or skips. Both runs reported the existing Gemini SDK deprecation warning. |
| Statement coverage | 95% overall (2,084/2,203), 90% application source (1,064/1,179), and 100% Personal Finance (151/151). |
| Service coverage | 100% statements (14/14). Branch analysis found zero branches in the service. |

Validation used Python 3.14.5. Both new files passed a Python 3.12 grammar check. A local Python 3.12 runtime was unavailable. A fresh process executed the service with a fake provider, six configuration variables removed, dotenv disabled, and outbound connections and DNS blocked. It loaded no AI News settings, Telegram infrastructure, concrete provider, formatter, or HTTP client. No dependencies changed. Quote freshness and timestamp skew remain unevaluated.

## Phase 1.7 validation

Added `personal_finance/commodities/freshness.py` and `tests/personal_finance/test_quote_freshness.py`. The immutable policy requires all three limits and returns an immutable assessment with signed ages, absolute skew, and all applicable machine-readable issues. It evaluates UTC-normalized timestamps at calculation time, with equality permitted. Provider retrieval and ratio construction remain independent of the policy.

| Check | Result |
| --- | --- |
| Ruff, Black, strict mypy, `pip check`, `git diff --check` | Passed. Black and mypy checked 68 files. |
| Focused Finance suite | 130 passed, including 31 new policy cases. No warnings. |
| Full suite, with and without coverage | 215 passed in each run, including all 184 previous cases and all 85 AI News cases. Zero failures or skips. Both runs reported the existing Gemini SDK deprecation warning. |
| Statement coverage | 95% overall (2,227/2,346), 91% application source (1,111/1,226), and 100% Personal Finance (198/198). |
| Freshness policy coverage | 100% statements (47/47) and branches (20/20). |

Validation used Python 3.14.5. Both new files passed the Python 3.12 grammar check. A local Python 3.12 runtime was unavailable. A fresh process assessed a ratio with all six configuration variables removed, dotenv disabled, and outbound connections and DNS blocked. It loaded neither application settings nor providers, the feature service, formatter, Requests, or Telegram.

## Phase 1.8 validation

Added `personal_finance/commodities/feature.py` and `tests/personal_finance/test_gold_silver_ratio_feature.py`. The coordinator calls the injected service and policy once each and preserves the ratio and assessment in a frozen result that validates its acceptance state. Service exceptions propagate before assessment. An offline consumer test using the real service, policy and formatter verified that rejected results do not reach the formatter when the consumer explicitly branches.

| Check | Result |
| --- | --- |
| Ruff, Black, strict mypy, `pip check`, `git diff --check` | Passed. Black and mypy checked 70 files. |
| Focused Finance suite | 149 passed, including 19 new feature cases. No warnings. |
| Full suite, with and without coverage | 234 passed in each run, including all 215 previous cases and all 85 AI News cases. Zero failures or skips. Both runs reported the existing Gemini SDK deprecation warning. |
| Statement coverage | 95% overall (2,375/2,494), 91% application source (1,136/1,251), and 100% Personal Finance (223/223). |
| Feature coverage | 100% statements (25/25) and branches (6/6). |

Validation used Python 3.14.5. Both new files passed the Python 3.12 grammar check. A local Python 3.12 runtime was unavailable. A fresh process evaluated the feature with an in-memory provider, all six configuration variables removed, dotenv disabled, and outbound connections and DNS blocked. It loaded neither AI News settings nor AI provider implementations, Requests, Telegram, the concrete Gold API adapter, or the formatter. No production thresholds, dependencies, or existing runtime components changed.

## Phase 1.9 validation

Added `personal_finance/report.py`, `personal_finance/commodities/result_formatter.py`, `tests/personal_finance/test_finance_report.py`, and `tests/personal_finance/test_commodity_result_formatter.py`. Extracted a shared provenance helper in the existing formatter while preserving its output and interface. The composer accepts an explicit date and ordered generic text sections. Offline integration covered complete accepted and rejected reports and an unavailable commodities section alongside a successful synthetic equities section.

| Check | Result |
| --- | --- |
| Ruff, Black, strict mypy, `pip check`, `git diff --check` | Passed. Black and mypy checked 74 files. |
| Focused Finance suite | 166 passed, including 17 new presentation cases. No warnings. |
| Full suite, with and without coverage | 251 passed in each run, including all 234 previous cases and all 85 AI News cases. Zero failures or skips. Both runs reported the existing Gemini SDK deprecation warning. |
| Statement coverage | 95% overall (2,522/2,641), 91% application source (1,171/1,286), and 100% Personal Finance (258/258). |
| Report composer module | 100% statements (22/22) and branches (6/6). |
| Commodity result formatter module | 100% statements (10/10) and branches (2/2). |

Runtime validation used Python 3.14.5. All four new Python files and the modified formatter passed the Python 3.12 grammar check. A local Python 3.12 runtime was unavailable. A fresh process composed generic and commodity reports with all six configuration variables removed, dotenv disabled, and outbound connections and DNS blocked. The generic composer loaded no commodity modules. Neither path loaded AI News settings, AI provider implementations, Requests, Telegram, or the concrete Gold API adapter.

## Phase 1.10 validation

Added `personal_finance/settings.py` and `tests/personal_finance/test_finance_settings.py`. The loader returns frozen settings, uses an explicit mapping when supplied, hides destination credentials from repr, checks for Finance destination collisions, and constructs a freshness policy only for an enabled feature. No configuration files, AI News settings, or Telegram transport changed. No safe example environment file was tracked, so the Finance guide contains a placeholder example.

| Check | Result |
| --- | --- |
| Ruff, Black, strict mypy, `pip check`, `git diff --check` | Passed. Black and mypy checked 76 files. |
| Focused Finance suite | 226 passed, including 60 new settings cases. No warnings. |
| Full suite, with and without coverage | 311 passed in each run, including all 251 previous cases and all 85 AI News cases. Zero failures or skips. Both runs reported the existing Gemini SDK deprecation warning. |
| Statement coverage | 96% overall (2,752/2,872), 92% application source (1,255/1,370), and 100% Personal Finance (342/342). |
| Settings module | 100% statements (84/84) and branches (18/18). |

The offline integration test loaded two explicit policy configurations and verified the corresponding accepted and rejected feature outcomes using an in-memory provider. A fresh process imported the settings module with Finance, Telegram, and AI variables removed, dotenv disabled, and outbound connections and DNS blocked. It loaded synthetic settings and safely rejected missing configuration without loading AI News, Telegram, Requests, the concrete provider, retrieval service, formatter, or report composer. Python 3.14.5 passed runtime validation. Both new files passed the Python 3.12 grammar check. A local 3.12 runtime was unavailable.

## Phase 1.11 validation

Added `telegram/transport.py`, `tests/test_telegram_transport.py`, and `tests/personal_finance/test_telegram_compatibility.py`. Updated the AI News sender to delegate HTTP delivery and moved the existing sender tests to the shared HTTP mock boundary. Added tests for ordered HTML chunks, delivery after a failed chunk, and the existing summary fallback path. Offline tests reused one transport for two explicit destinations and sent a composed Finance report in plain-text mode to its explicit destination.

| Check | Result |
| --- | --- |
| Ruff, Black, strict mypy, `pip check`, `git diff --check` | Passed. Black and mypy checked 79 files. |
| Focused Telegram suite | 39 passed, including the four existing sender cases. |
| Focused Finance suite | 227 passed. No warnings. |
| Full suite, with and without coverage | 346 passed in each run, including the behavioral coverage of all 311 previous cases and the 85 existing AI News cases. Zero failures or skips. Both runs reported the existing Gemini SDK deprecation warning. |
| Statement coverage | 96% overall (2,973/3,091), 92% application source (1,302/1,415), and 100% Personal Finance (342/342). |
| Telegram transport coverage | 100% statements (56/56) and branches (14/14). The wrapper also reached 100% statements and branches. |

The shared transport uses a single HTTPS POST, normal TLS verification, and a configurable 10-second connect/read timeout. The wrapper uses the existing 30-second timeout, HTML mode, and configured destination. The stricter success check rejects malformed responses and non-boolean `ok` values. Blank legacy configuration fails locally. Routine logs omit sensitive fields, and a scoped urllib3 filter suppresses send URLs in connection-pool diagnostics. Requests environment overrides and redirect following are disabled.

Runtime checks used Python 3.14.5. The changed Python files passed the Python 3.12 grammar check. A local 3.12 runtime was unavailable. A fresh process imported and constructed the transport with six configuration variables removed, dotenv disabled, and outbound connections and DNS blocked. It loaded neither the AI News wrapper and settings nor AI provider, Finance settings, market data, or report modules. No live calls were made.

## Phase 1.12 validation

Added `personal_finance/delivery.py` and `tests/personal_finance/test_finance_delivery.py`. The adapter binds an explicit destination and makes one plain-text transport call for a valid report. It rejects blank, invalid, or oversized content locally. The Finance cap is 4,000 UTF-16 code units. Mocked integration verified accepted and unavailable Finance reports, same-token delivery through two distinct routes, and no cross-route fallback on failure. AI News callers, HTML, timeout, and chunk order were preserved.

| Check | Result |
| --- | --- |
| Ruff, Black, strict mypy, `pip check`, `git diff --check` | Passed. Black and mypy checked 81 files. |
| Focused Finance suite | 253 passed, including 26 new delivery cases. |
| Focused Telegram and Finance delivery suite | 65 passed. |
| Full suite, with and without coverage | 372 passed in each run, including all 346 earlier cases and all 85 original AI News cases. Zero failures or skips. The existing Gemini SDK deprecation warning remains. |
| Statement coverage | 96% overall (3,124/3,242), 92% application source (1,322/1,435), and 100% Personal Finance (362/362). |
| Finance delivery coverage | 100% statements (20/20) and branches (8/8). |

Runtime validation used Python 3.14.5. Both new Python files passed the Python 3.12 grammar check. A local 3.12 runtime was unavailable. A fresh process constructed the adapter with all six configuration variables removed, dotenv disabled, and network access blocked. Import and construction loaded shared transport and Requests independently of settings, the AI News wrapper, and finance market data, calculation and report modules. The same process then ran an offline Finance send without AI credentials or `CHAT_ID`. No dependencies changed and no live sends occurred.

## Phase 1.13 validation

Added `personal_finance/application.py` and `tests/personal_finance/test_finance_application.py`. The service coordinates the injected feature, formatter, composer, and delivery adapter. It skips disabled runs, handles only expected market data retrieval failures, and keeps data availability separate from delivery success. The [Finance guide](modules/PERSONAL_FINANCE.md#application-service) records all seven outcomes.

| Check | Result |
| --- | --- |
| Ruff, Black, strict mypy, `pip check`, `git diff --check` | Passed. Black and mypy checked 83 files. |
| Focused application suite | 31 passed. No warnings. |
| Focused Finance suite | 284 passed, including 31 new application tests. |
| Full suite, with and without coverage | 403 passed in each run, including all 372 earlier cases and all 85 original AI News cases. Zero failures or skips. The existing Gemini SDK deprecation warning remains. |
| Statement coverage | 97% overall (3,343/3,461), 92% application source (1,368/1,481), and 100% Personal Finance (408/408). |
| Application coverage | 100% statements (46/46) and branches (8/8). |

Offline end-to-end tests assembled synthetic settings, an in-memory provider, the real feature and presentation components, the Finance delivery adapter, and mocked HTTP. They verified accepted, rejected, retrieval failure, delivery failure, and disabled runs. An isolated process exercised the injected service with all six configuration variables removed, dotenv disabled, and outbound connections and DNS blocked. It loaded no Finance or AI News settings, AI providers, AI News Telegram wrapper, or concrete Gold API adapter. Runtime verification used Python 3.14.5. Both new files passed the Python 3.12 grammar check, and a 3.12 runtime was unavailable locally.

## Phase 1.14 validation

Added `app/personal_finance_main.py` and `tests/personal_finance/test_finance_main.py`. The independent command is `python -m app.personal_finance_main`. Import has no startup side effects. `main()` configures console logging, loads only the repository-root `.env` with process values taking precedence, validates Finance settings, composes the existing provider, feature, application, and delivery components, resolves an explicit IST report date, and maps outcomes to process exit codes. AI News configuration and runtime modules are not imported.

The entry point uses a fixed standard-library UTC+05:30 timezone, avoiding a Windows IANA timezone database dependency. Runtime and integration verification used Python 3.14.5. Python 3.12 grammar compatibility passed; a local Python 3.12 runtime remains unavailable.

| Check | Result |
| --- | --- |
| Ruff, Black, strict mypy, `pip check`, `git diff --check` | Passed. |
| Entry-point tests | 36 passed, including production composition, mocked commodity and Telegram HTTP, status mapping, configuration isolation, and the execution guard. |
| Full suite, with and without coverage | 439 passed, including 320 Personal Finance tests and all 85 original AI News tests. Zero failures or skips. The existing Gemini SDK deprecation warning remains. |
| Statement coverage | 97% overall (3,690/3,811); 93% application source (1,446/1,559); 100% Personal Finance (408/408). |
| Entry-point coverage | 100% statements (78/78) and branches (10/10). |
| Fresh-process checks | Import without configuration and guarded execution with missing synthetic configuration returned code 2. Dotenv was disabled, DNS and socket connections blocked, and no AI News settings, providers, or Telegram wrapper loaded. |

Process codes are 0 for SUCCESS or SKIPPED, 1 for FAILED delivery, 2 for Finance configuration errors, 3 for DEGRADED delivery of an unavailable report, and 4 for unexpected ordinary exceptions. Unexpected errors are logged by stage and exception category without raw messages or tracebacks.

## Technical debt and open verification

- The AI News wrapper selects one configured destination. The Finance entry point binds its configured destination explicitly; production bot permissions and destination identity still require verification. AI News settings still validate AI credentials at import and parse the SMTP port even when email is disabled.
- AI News orchestration ignores individual Telegram send results and logs broad exceptions without explicitly failing the job. Its chunker does not account for HTML structure, grapheme clusters, or Telegram's post-parsing length rules. Section-aware Finance splitting remains deferred.
- Sequential RSS retrieval, best-effort publisher verification, in-memory deduplication, and hard-splitting long HTML paragraphs limit reliability.
- Quality CI uses Python 3.14, scheduled GitHub Actions uses 3.12, and the deployment workflow is triggered independently of quality CI. Confirm VM timezone and which schedules are active before adjusting production scheduling.
- Production limits for quote age, timestamp skew, and future tolerance are unapproved. Typical upstream data delay and skew, weekend and holiday behavior, delivery-time freshness, retry policy, and explicit onward redistribution terms remain open. Confirm the production VM's Python version and scheduler configuration, finance bot access and destination, and the proposed 07:05 IST schedule before rollout. See the [decision register](DECISIONS.md) and [finance design](modules/PERSONAL_FINANCE.md).

## Phase 1.15 integration and regression review

Phase 1.15 reviewed the cumulative implementation through the independent Finance entry point. The review added focused end-to-end and subprocess cases to `tests/personal_finance/test_finance_main.py`. The production composition path was exercised with synthetic settings, deterministic quote timestamps, mocked market-data and Telegram HTTP, and offline audit hooks. No runtime defect was confirmed and no application code changed in this phase.

| Check | Result |
| --- | --- |
| Ruff, Black, strict mypy, `pip check`, `git diff --check` | Passed. |
| Personal Finance tests | 338 passed. |
| Full suite | 457 passed, 0 failed, 0 skipped; all 85 original AI News regression cases remain. One existing Gemini SDK `DeprecationWarning` remains. |
| Overall statement coverage | 97% (3,762/3,883). |
| Application source coverage | 93% (1,446/1,559), excluding tests. |
| Personal Finance statement coverage | 100% (408/408). |
| Focused statement and branch coverage | Settings 100% (84/84 statements, 18/18 branches); shared transport 100% (56/56, 14/14); Finance delivery 100% (20/20, 8/8); application service 100% (46/46, 8/8); entry point 100% (78/78, 10/10). |
| Configuration and network isolation | Synthetic configuration; dotenv disabled; DNS and socket connections blocked by an audit hook; all external HTTP boundaries mocked. |
| Tracked coverage data | `.coverage` remained unchanged; coverage output used a temporary file. |

The detailed requirements matrix, integration acceptance outcomes, security review, platform limits, and production blockers are in [Personal Finance release readiness](modules/PERSONAL_FINANCE_RELEASE_READINESS.md). No live endpoints, credentials, email, production infrastructure, or scheduler were used.

## Pending and next step

Phase 1.15 review is complete. **Git Checkpoint 4 is the current local checkpoint milestone.** Phase 1.16 — Production Deployment Preparation — is underway. Phase 1.17 — Cron Scheduling and Production Verification — remains pending explicit approval and verification. The application is ready for deployment preparation but not verified or approved for live production activation. Production freshness thresholds, representative provider behavior, redistribution terms, actual Telegram destination identity and bot permissions, proxy requirements, VM Python/dependencies, dotenv deployment, active schedules and overlap, Finance cron, exit-code handling, controlled live execution, and rollback remain unresolved. No deployment or schedule changes were made.


## Phase 1.16.1 Oracle VM environment audit

The operator-authorized read-only SSH identity check succeeded. The VM runs Ubuntu 24.04.5 LTS on x86_64 with 2 CPUs and Python 3.12.3 in the existing application venv. All inspected runtime dependency versions match the repository pins and `pip check` passed. The system timezone is UTC with NTP synchronization reported active. The deployed repository is clean on `main` at `8b55e374ce2152cc00da133b9fc941b83b35f1bd`, an ancestor of local Checkpoint 4; no fetch was performed. See the sanitized [Oracle VM audit](deployment/ORACLE_VM_ENVIRONMENT_AUDIT.md).

Confirmed activation blockers include the deployed root `.env` permission mode `0664` (world-readable and group-writable) and the fact Checkpoint 4 is not deployed. Cron is active with the existing AI News job; schedule ownership and potential GitHub Actions overlap are deferred to Phase 1.16.2. No VM state was changed, no configuration values or log contents were read, and no application or external API was run. Production activation remains unapproved.

**Next:** Phase 1.16.2 — Existing Deployment and Scheduler Audit. Production configuration permission correction, code deployment, schedule changes, and live verification require separate approval.


## Phase 1.16.2 deployment and scheduler audit

A read-only review found local and deployed hashes for the deployment runner, cron runner, and cron template match. VM cron is configured daily at 00:30 UTC (06:00 IST). GitHub Actions also defines an AI News schedule at the same UTC time and manual dispatch; GitHub-side enablement and execution history were not verified. The push-to-main deployment workflow is independent of quality CI and resets the deployed checkout in place before dependency installation, with no rollback or deployment lock. The complete findings and compatibility matrix are in the [deployment and scheduler audit](deployment/DEPLOYMENT_AND_SCHEDULER_AUDIT.md).

The previously observed root dotenv mode `0664` remains an activation blocker; no configuration values or production state were changed. Proxy compatibility, scheduler ownership, overlap controls, Finance exit-code observability, and rollback remain open. Phase 1.16.3 - Gold API Production Suitability and Freshness Assessment is next. Production activation remains unapproved.


## Phase 1.16.3 initial Gold API assessment

Current official API documentation and terms were reviewed, and three conservative paired quote observations were completed (two local pairs and one pair from the existing VM venv). The API contract remained compatible; all six requests returned valid HTTP 200 responses. Observed common-reference quote ages ranged from about 14.3 to 31.0 seconds and timestamp skew was one second in each pair. The VM pair verified point-in-time direct HTTPS/TLS with Requests environment overrides disabled. The small Friday sample is insufficient for production thresholds; weekend/holiday, closing, reopening, and the proposed 07:05 IST time remain unobserved. Redistribution to a private Telegram group is not expressly addressed by the reviewed terms. See [Gold API production assessment](deployment/GOLD_API_PRODUCTION_ASSESSMENT.md). Phase 1.16.3 is partially complete; thresholds and production activation remain unapproved.


## Phase 1.16.4 Telegram channel verification

Read-only Telegram Bot API verification confirmed the bot identity, the AI News channel, and the owner-supplied replacement Finance channel as distinct destinations. The bot is an administrator with `can_post_messages=true` in both. An earlier supplied Finance identifier returned HTTP 403; the replacement resolved successfully. The shared transport forwards channel identifiers without code changes. No send method was called, so actual message delivery remains unverified. The Finance identifier has not been added to production configuration, and the existing dotenv permission blocker remains. See [Telegram destination verification](deployment/TELEGRAM_DESTINATION_VERIFICATION.md). Production activation remains unapproved.


## Phase 1.16.5 Personal Finance configuration readiness

Phase 1.16.5A is complete. Following explicit approval and verification that the regular repository-root dotenv file is owned by the same account used for application, cron, and deployment, its mode was changed from `0664` to `0600`. Owner, group, size, and modification timestamp were unchanged in post-change metadata; the application account retained read/write access. No dotenv values were read. The VM lacks `getfacl`, so extended ACL entries could not be checked. The prior permission mode created a potential exposure risk, not evidence of compromise; no credentials were rotated.

Phase 1.16.5B is complete. A sanitized preparation overlay template explicitly disables Finance and leaves all production freshness thresholds unset. An isolated synthetic dotenv file was actually loaded through the entry point's initializer; process values took precedence, missing required settings failed safely, and both disabled and enabled synthetic configurations were validated. No AI provider credentials were needed and no network access was allowed. `.gitignore` excludes `.env`, and Git metadata shows no tracked `.env`.

Phase 1.16.5C — final production Finance configuration — remains pending. The Finance destination has not been added to production; feature enablement and thresholds remain unset/unapproved. Phase 1.16.3A is complete, while representative observations (1.16.3B) and threshold/redistribution decisions (1.16.3C) remain pending. Production activation remains unapproved. See the [configuration readiness assessment](deployment/PERSONAL_FINANCE_CONFIGURATION_READINESS.md).

**Next:** Phase 1.16.6 — Deployment Infrastructure and Exit-Code Handling. No production Finance configuration, application execution, schedule, message delivery, or code deployment occurred in Phase 1.16.5.


## Phase 1.16.6A deployment architecture design

The design-only review inspected the current Actions workflows, deployment and cron scripts, both application entry points, dependencies, logging, and prior VM/configuration audits. It confirms that quality and push deployment are independent; deployment resets the live checkout to moving `origin/main`, reuses and mutates the active venv, and has no rollback or lock. VM cron and the Actions digest both define the same AI News time, while workflow enablement/history remains unverified. No workflow, shell, Python, dependency, dotenv, permission, or scheduler change was made.

The proposed target is a Python 3.12/3.14 regression matrix with one lint/type job; a same-workflow, main-only deploy job gated on every required check; exact validated commit SHA; versioned releases with external shared configuration/logs/lock; manifest-aware environments; one advisory operational lock; separate application runners with exact exit-code preservation; and one authoritative scheduler. VM cron is the recommended scheduler owner, subject to approval. These are proposals, not approved decisions or tested recovery guarantees.

The detailed option comparisons, runner/lock contracts, rollback design, infrastructure test plan, implementation phases, and owner decisions are in [Deployment Infrastructure Design](deployment/DEPLOYMENT_INFRASTRUCTURE_DESIGN.md). Phase 1.16.6A is complete; its deployment architecture was adopted as the target in Phase 1.16.6B. Phase 1.16.5C, Phase 1.16.3B/C, and production activation remain pending.


## Phase 1.16.6B quality CI and deployment gating

The local quality workflow now runs Ruff, Black, and strict MyPy once on Python 3.14, and the full regression suite with coverage on Python 3.12 and 3.14 (`fail-fast: false`). Tests receive synthetic AI News and Finance values, dotenv loading is disabled, and a Python-level DNS/socket guard is active during pytest. Quality jobs contain no production secret references. The matrix has not run on GitHub; local Python 3.12 is unavailable.

The local deployment workflow has a disabled gate requiring static and both runtime test jobs, restricted to a trusted push on `main`, and carries the event SHA as the future target. Its condition includes literal `false`; its only step is a non-mutating disabled notice. The separate legacy push deployment workflow was removed from the local target. Hosted GitHub state was not changed; no workflow was triggered and no deployment occurred. The AI Daily Digest workflow remains unchanged pending controlled scheduler migration.

Local validation passed: Ruff, Black, strict MyPy, `pip check`, 338 Personal Finance tests, and 457 total tests including all 85 original AI News cases. Overall statement coverage is 97%; Personal Finance coverage is 100%. The tracked `.coverage` file is unchanged. No new dependencies or coverage thresholds were added. `actionlint` and PyYAML were unavailable, so workflow validation was static/structural rather than parser or GitHub execution verification. See [Quality CI and Deployment Gating](deployment/QUALITY_CI_AND_DEPLOYMENT_GATING.md).

Phase 1.16.6B is complete locally. **Next:** Phase 1.16.6C — Shared Operational Lock and Independent Application Runners — requires approval. Exit-code, lock wait, versioned release, environment matching, rollback, and scheduler ownership decisions are recorded for later implementation; none of those scripts or production controls changed here. Phase 1.16.5C, Gold API follow-ups, controlled delivery, and production activation remain pending.


## Phase 1.16.6C shared lock and independent runners

The local repository now includes `scripts/runner_common.sh`, an updated AI News `scripts/run.sh`, and a new `scripts/run_personal_finance.sh`. Both invoke their existing Python entry point with an explicit venv interpreter, establish the selected app root, use the same stable `operations.lock`, append separate application output, and write separate sanitized UTC runner events. New files are private under umask `077`; unsafe existing lock/log files fail preflight without automatic permission changes. Exit 75 means lock contention, 78 means runner preflight failure, and Python application status is preserved unchanged. There are no retries.

Linux-only infrastructure tests were added for status propagation, paths with spaces, append logs, permissions, lock contention/serialization, descriptor lifetime, and signal forwarding. This Windows host has no WSL or Bash/flock, so those tests could not execute locally and are pending the Ubuntu Actions matrix. ShellCheck is also unavailable. No production VM, cron, dotenv, deployment script, application code, or hosted workflow was modified. Existing production log modes and the actual lock path still require verification before using the new runner there. See [runner and locking design](deployment/APPLICATION_RUNNERS_AND_OPERATIONAL_LOCKING.md).

Local validation passed Ruff, Black, strict MyPy, `pip check`, 457 tests, and 338 Personal Finance tests. The 36 Linux runner cases were skipped on Windows. Repository-wide Python statement coverage is 91% with the skipped test module counted; application source remains 93% and Personal Finance remains 100%. The tracked coverage database is unchanged.

Phase 1.16.6C implementation is locally complete subject to Linux CI evidence. **Next:** Phase 1.16.6D — Controlled Deployment and Recovery. Versioned releases, deployment lock integration, rollback, scheduler migration, final Finance configuration, provider follow-up decisions, and production activation remain pending.

## Phase 1.16.6C-V Linux verification preparation

The local host has no Linux/WSL, Bash, or `flock` environment; the 36 Linux runner cases remain unexecuted. Preparation review found no confirmed runner implementation defect, but identified a test cleanup risk: the SIGTERM test's synthetic child may remain alive if its readiness assertion fails, and several concurrency cases do not unconditionally reap subprocesses on early failure. Harden process cleanup before publication. The quality workflow also needs an explicit validation-branch push filter; its current local filters are `main` and `develop` plus pull requests.

Local workflow review shows a literal-false deployment gate and synthetic, secret-free quality jobs. However, hosted GitHub workflows are unverified: the local daily send workflow remains scheduled/manual, and deleting the local legacy deploy workflow does not prove its hosted counterpart is gone. A read-only hosted workflow inventory and separate approval for local fixes, commit, branch publication, and workflow execution are required. No remote access, staging, commit, push, or workflow run occurred. See [Linux infrastructure verification plan](deployment/LINUX_INFRASTRUCTURE_VERIFICATION_PLAN.md).

Phase 1.16.6C-V is preparation only; Linux runtime verification remains pending. Phase 1.16.6D must not begin until the Ubuntu validation passes and separate approval is given. Phase 1.16.5C, Gold API follow-ups, production scheduler migration, and activation also remain pending.

## Phase 1.16.6C-V pre-publication corrections

Approved local test cleanup and the exact quality-workflow validation-branch trigger are implemented. Ruff, Black, strict MyPy, 338 Personal Finance tests, and 457 total tests pass; the 36 Linux-only runner tests skip on Windows. They remain pending Ubuntu execution. No production runner code changed.

Read-only GitHub API inspection found the hosted legacy deployment workflow active and restricted to `main`; hosted AI Daily Digest is disabled due to inactivity. The proposed validation branch is absent. The quality workflow at the validation snapshot uses synthetic configuration, while the current hosted quality definition contains production-named secret references. Branch protection, Actions policy settings, webhooks, and integrations could not be inspected without administrative access. Publication is not fully cleared pending a read-only admin review of these items. No branch, commit, publication, or workflow run was made. See [Linux infrastructure verification plan](deployment/LINUX_INFRASTRUCTURE_VERIFICATION_PLAN.md).

## Phase 1.16.6C-V.3C and V.4: Linux validation result

The approved validation checkpoint `28fbb695678f80769f5dd20b32de16f484e72db2` was published to `origin/validation/linux-runner-infrastructure`. Remote `main` remained `8b55e374ce2152cc00da133b9fc941b83b35f1bd`; local `main` remains unchanged. Workflow run [47418524365](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/47418524365) matched the push, branch, and SHA, but concluded failure. Python 3.12.16 and Python 3.14.10 each reported 491 passed, two failed, zero skipped out of 493; all 36 Linux runner cases executed in both, with the same two test setup failures. Overall coverage was 96% on both legs. Ruff and Black passed. Strict MyPy reported four unused type-ignore comments in the runner tests (lines 123, 130, 141, 152). The deployment job was skipped. No retry or correction was made. Linux infrastructure verification remains failed/incomplete; Phase 1.16.6D is not ready to start. See the [verification plan](deployment/LINUX_INFRASTRUCTURE_VERIFICATION_PLAN.md).

## Phase 1.16.6C-V.5 local corrections

The first failed run remains documented. In `tests/test_application_runners.py`, the invalid-state-path test now creates its already-existing `tmp_path` parent idempotently, and the no-configuration test removes optional environment keys safely. Four unused platform-specific typing suppressions were removed and replaced by a dynamically checked test helper for Linux process-group signaling. No production code, runner, workflow, dependency, or deployment gate changed.

Local Python 3.14.5 validation passed Ruff, Black, strict MyPy, `pip check`, 338 Personal Finance tests, and 457 full-suite tests. All 36 Linux-only runner cases are skipped on Windows. Overall coverage is 90%; Personal Finance coverage is 100%. Linux CI remains pending; the second run must pass all 493 tests on both matrix versions with zero skips and deployment skipped.

## Phase 1.16.6C-V.5 second run status

Follow-up commit `972bed5d9e03daa2e42230dcebc977649610331d` was pushed as a fast-forward to `validation/linux-runner-infrastructure`; remote `main` remains `8b55e374ce2152cc00da133b9fc941b83b35f1bd`. [Quality and Deployment Gate run 47421701973](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/47421701973) matches the branch/SHA and reports overall Success. The static job is shown successful, both runtime matrix jobs completed, and deployment was skipped. Exact runtime versions, test totals, zero infrastructure skips, and coverage cannot be read because job logs require sign-in and the public API was rate-limited. Linux verification is **PARTIALLY VERIFIED**, not accepted. Request both runtime test summaries before proceeding to Phase 1.16.6D.

### Phase 1.16.6C-V.6 — accepted Linux verification and D.1 design

The repository owner supplied screenshots and detailed pytest execution logs for Quality and Deployment Gate workflow 12, run 47421701973, on validation commit 972bed5d9e03daa2e42230dcebc977649610331d. This evidence was reviewed; it was not independently retrieved through authenticated CI log access. Static quality passed and deployment was skipped. Python 3.12.16 and Python 3.14.10 each passed 493/493 tests on GitHub-hosted Linux, with zero failures or skips and all 36 runner infrastructure tests executed and passed. Dependency installation, pip check, and Linux capability preflight passed. Overall statement coverage was 97% on each runtime (4,275 statements / 148 missed on 3.12; 4,232 / 148 on 3.14); Personal Finance production statement coverage was 100%. These Python figures are not shell coverage. The reported Google GenAI _UnionGenericAlias and Node.js punycode deprecation warnings are non-blocking; dependencies were not changed.

Linux infrastructure verification is **PASS** for GitHub-hosted Ubuntu, and Phase 1.16.6C including verification is complete. Oracle VM behavior, production deployment, scheduler migration, release activation, and rollback remain unverified; production activation remains unapproved. Phase 1.16.6D.1's release-directory/lifecycle design is accepted as the basis for local implementation; it does not approve a production path.

### Phase 1.16.6D.2 — exact-SHA source preparation

The local preparation component accepts an explicit local Git worktree, existing private deployment root, and full commit SHA; materializes committed blobs (not the working tree), verifies source bytes/modes, writes minimal atomic `source_prepared` metadata, and publishes to the SHA directory with Linux no-replace rename under the stable operations lock. It does not fetch, create an environment, run applications, validate dependencies, or change release pointers. A prepared source is ineligible for activation.

Focused Windows portable validation passed 10 tests using an approved writable temporary location. The full expanded suite collected 525 tests: 467 passed and 58 skipped (36 existing Linux runner cases and 22 new Linux release-publication cases); all 338 Personal Finance tests passed. Ruff, Black, strict MyPy, and `pip check` passed. Overall Python statement coverage was 81% including tests, `app` source coverage was 96%, app plus Finance production coverage was 99%, Finance was 100%, and the new preparation module measured 26% because Linux-only paths did not execute. Python 3.12 grammar parsing passed, but no local Python 3.12 runtime was available. The accepted Phase 1.16.6C Linux CI run verifies the runners only, not D.2. D.2 Linux execution is still pending. Production paths and state remain untouched. See [Exact-SHA Candidate Preparation](deployment/EXACT_SHA_CANDIDATE_PREPARATION.md).

### Phase 1.16.6D.2-V.1 — implementation review

Static review found a **BLOCKER** in candidate extraction: `Path.mkdir(parents=True, mode=0700)` can create implicit parent directories with umask-derived permissions, while candidate verification rejects any group/other permission bits. The tracked source contains `.github/ci/sitecustomize.py` under an otherwise implicit `.github` parent, so a conventional `0022` umask can prevent preparation of the actual tree. D.2 is not accepted and Linux validation should wait for an approved correction and a multi-level permissive-umask test. The review also records Git test-hook isolation, a direct `RENAME_NOREPLACE` race assertion, Git CI preflight, crash durability, and trusted ancestor-path assumptions as follow-up findings. No code, tests, workflow, or production state was changed in V.1. See [Exact-SHA Preparation Verification](deployment/EXACT_SHA_PREPARATION_VERIFICATION.md).


## D.2-V.1A

D.2-V.1A corrections are implemented locally. Windows results were 467 passed and 75 Linux skips. Linux verification remains pending for 542 cases per runtime. D.2 remains unaccepted.


## D.2-V.1B

V.2 stopped before staging on a Git lazy-fetch gap. V.1B corrected it and verified three transport-sentinel cases on Windows. Local results are 470 passed and 76 skipped out of 546. D.2 remains unaccepted pending Linux verification.


## D.2-V.4A

D.2-V.4A corrects the two test issues from run 47621976360. Each Linux leg had 544 passes, 2 failures and zero skips. Linux revalidation and D.2 acceptance remain pending.


## D.2-V.4A.1

V.4A.1 adds ten safety regressions for lock, publication, pointer, reuse and cleanup failures. Linux verification and D.2 acceptance remain pending.


## D.2 closure and D.3.1 design

D.2 is accepted in its GitHub Linux scope. Owner-supplied evidence for run 47623140886 established 556 passes with zero failures and skips per runtime. D.3.1A finalizes the proposed contract for review. D.3.2 implementation and production deployment require separate approval. See the [dependency environment contract](deployment/DEPENDENCY_ENVIRONMENT_DESIGN_AND_CONTRACT.md).

## D.3.2 scoped environment bootstrap

D.3.2 now verifies pristine exact-SHA releases and bootstraps a final-path environment inside the existing shared lock. Schema v1 remains unchanged and the environment is scoped to the current attempt. Local Windows validation passed. Linux runtime validation remains pending. D.3.3 and production deployment require separate approval.


## D.3.2-V.1 safety review

Windows validation remains provisional. The [implementation review](deployment/DEPENDENCY_PREPARATION_IMPLEMENTATION_REVIEW.md) found that a known writer can outlive shared lock ownership after failed termination. Corrective approval and Linux runtime verification remain pending before D.3.3.


## D.3.2-V.1A writer supervision

Writer supervision and guarded failure paths are implemented locally. Windows reports 476 passes and 136 Linux skips. Operational acceptance, Linux checkpoint publication and D.3.3 remain pending.


## D.3.2-V.2 checkpoint blocked

Final review reproduced a shared Bash runner guard bypass. No checkpoint was staged or committed. Linux verification and D.3.3 remain blocked.


## D.3.2-V.2A local correction

The shared runner guard bypass is locally corrected. Windows results remain 476 passed and 136 skipped. Linux verification and resumption of V.2 require separate approval.


## D.3.2-V.2 resumed checkpoint

V.2A is accepted locally and the V.2 checkpoint gate passed. Windows reported 476 passes and 136 Linux skips out of 612. Linux runtime acceptance and D.3.3 remain pending.


## D.3.2-V.3B

V.3B addresses the hosted interpreter fixture failure from run 47632607354 without changing production trust policy. Windows validation reported 478 passes and 143 Linux skips out of 621. Linux verification and D.3.3 remain pending.


## D.3.2-V.3C

V.3C reviewed the scoped fixture correction and passed local validation. The corrective checkpoint awaits separate approval for publication and Linux verification. Production trust policy, deployment authorization and D.3.3 remain unchanged.


## D.3.2-V.3D / V.3E

Corrective checkpoint `9488c9da514d96ae28eb84ec19c1d6ad5c3b9161` was published and run 47633905984 failed on both Linux runtimes: 604/621 passed, 17 failed, zero skipped. The earlier interpreter-trust fixture blocker no longer prevented execution. Fifteen failures stop at environment-entry validation (`environment_path_unsafe`); one each are fault-injection wrapper interface defects involving `shutil.rmtree` and `os.open(dir_fd=...)`. The exact invalid environment entry remains unknown. V.3E corrected only the two test wrappers; Windows validation passed 478/621 with 143 Linux skips and all 338 Finance tests. A Linux-only, sanitized filesystem diagnostic requires separate approval. D.3.2 remains unaccepted; deployment and D.3.3 remain unauthorized.


## D.3.2-V.3E.1

A temporary opt-in Linux environment diagnostic and separate validation-branch workflow are prepared locally. F3/F4 test-only corrections remain accepted; F2 is unresolved and production validation is unchanged. The diagnostic targets the existing real-venv test, then runs the two F3/F4 cases independently. Windows does not execute its active Linux path. No diagnostic workflow was triggered or published. Remove the temporary helper/workflow after evidence review; D.3.2 remains unaccepted.

Final local rerun: focused deployment 21 passed/143 Linux-only skips of 164; Personal Finance 338 passed; full suite 478 passed/143 Linux-only skips of 621, zero failures. Coverage including the inactive helper is 67% overall; dependency preparation is 76/369 (21%). Ruff, Black, strict MyPy, pip check and diff checks pass. Linux diagnostic execution and workflow validation remain pending.


## D.3.2-V.3E.2A

The temporary diagnostic now uses bounded, nonblocking, no-follow reads with descriptor type/identity checks and explicit incomplete-inspection reporting. Twelve temporary safety tests were added (ten Linux-only, two portable); the temporary workflow runs them before F2 and leaves F3/F4 independent after capability checks. Windows validation: diagnostic tests 2 passed/10 skipped; focused deployment 21 passed/143 skipped of 164; Finance 338 passed; full suite 480 passed/153 skipped of 633, zero failures. Full coverage is 66%, including temporary diagnostic code; Linux target is 633 passes with zero skips per runtime. F2 is unresolved; F3/F4 require Linux execution; D.3.2 remains unaccepted.


## D.3.2-V.3E.2B

Corrected temporary diagnostic configuration control flow after review found an uninitialized `fields` access for missing or non-regular `pyvenv.cfg`, which could suppress accumulated findings. Field checks now run only after successful parsing; missing, non-regular and incomplete reads are reported distinctly, with prior filesystem findings retained. Two portable inspector cases were added. Windows validation: diagnostic module 14 collected (4 passed, 10 Linux-only skipped); focused deployment 21 passed/143 skipped of 164; Finance 338 passed; full suite 482 passed/153 skipped of 635, zero failures. Ruff, Black, strict MyPy, pip check and diff checks pass. F2, safe-open Linux execution and F3/F4 Linux verification remain pending; D.3.2 is not accepted.


## D.3.2-V.3F.1

Hosted runs 47655823485 and 47655823567 on checkpoint `fb558322cba855349db858d352e21aede851a6db` failed overall. Static quality passed; production deployment was skipped. Both matrix runtimes reported Ubuntu 26.04.1 LTS/Git 2.56.1. All 14 temporary diagnostic cases and selected F3/F4 tests passed on both. Each full regression collected 635, passed 620, failed 15, and skipped zero; D.3.2 remains unaccepted.

At the original V.3F.1 review, Python 3.12 evidence identified four owned mode-0777 activation files (`bin/activate`, `bin/Activate.ps1`, `bin/activate.fish`, `bin/activate.csh`) rejected at the writable-mode check. Production venv child umask is configured 0077. Local Python 3.14.5 `venv` source copies template modes after file creation, a plausible mechanism, but hosted template modes are not independently known. Python 3.14 rejected an unapproved symlink at the separate line-399 path; its exact diagnostic record was then unavailable and was recovered in V.3F.1A below. The original proposal was limited to mode normalization of the four explicitly observed attempt-owned files, under the live lock and writer guard, preserving the strict validator. Retain diagnostic evidence, then remove the three temporary diagnostic files in the permanent correction checkpoint. F2 remains unresolved; F3/F4 are accepted only for their selected test scope.


## D.3.2-V.3F.1A

Recovered Python 3.14 evidence identifies `bin/\U0001d70bthon` (U+1D70B MATHEMATICAL ITALIC SMALL PI), an owned mode-0777 symlink rejected at the strict unapproved-symlink check. Local Python 3.14.5 POSIX `venv` source intentionally creates this exact alias only on 3.14 with UTF-8 filesystem encoding. Proposed allowance is exact-name and runtime-gated, retaining selected-base/internal-fingerprint checks and rejecting any unrelated external target. Four mode-0777 activation files were also observed on both runtimes. Proposed normalization now rejects hard links and modifies only four exact files through verified descriptors. Proposed permanent additions: 20 cases, provisional final suite 641. Keep diagnostics until the permanent correction checkpoint records findings, then remove the three temporary files. F2 remains unresolved; implementation and Linux acceptance require separate approval.


## D.3.2-V.3F.2

Implemented attempt-scoped normalization of only the four observed activation files after supervised writer termination and identity recheck, under the operations lock and recovery guard. Verified directory-relative descriptors, no-follow/nonblocking file opens, ownership/type/single-link and identity checks precede `fchmod(stat.S_IMODE(mode) & ~0o022)`; the final validator stays strict. Added exact U+1D70B alias allowance gated by the selected base probe’s Python 3.14 version and UTF-8 filesystem encoding, retaining existing destination and fingerprint checks. Added 20 permanent tests (four portable, 16 Linux-only), for 641 permanent cases; combined collection with unchanged temporary diagnostics is 655. Windows validation: 486 passed, 169 skipped, zero failures; all 338 Finance tests passed; static checks passed. Linux implementation paths remain unverified. The temporary diagnostics describe the pre-correction contract and are not authoritative; remove them in V.3G. F2 and D.3.2 remain pending Linux verification.
# D.3.2-V.3G corrective checkpoint status

The permanent F2 correction and diagnostic removal are locally reviewed. Three temporary diagnostic files and their 14 temporary cases were removed; sanitized historical evidence from workflow runs 47655823485 and 47655823567 is preserved. The permanent suite now contains 641 cases. F3/F4 remain accepted only within their previously verified test scope.

Post-removal Windows validation collected 641 tests: 482 passed, 159 platform skips, zero failures. All 338 Personal Finance tests passed. Static quality, dependency consistency, Python 3.12 grammar parsing, and diff checks passed. Linux verification is still required for the activation permissions and Python 3.14 U+1D70B alias behavior; F2 and D.3.2 are not finally accepted. No publication has occurred in this phase.
# D.3.2-V.3H.1 — F5 local test correction

The owner-reviewed run 47661366025 reported 641 collected, 640 passed, one failed, zero skipped on each Linux runtime (Python 3.12.16 and 3.14.10); JUnit XML was generated, static quality passed, and production deployment was skipped. The remaining `environment_normalization_failed` result was caused by the missing-Python fault fixture omitting the required `bin` directory. The fixture now creates an owner-only `bin` directory while still omitting the executable, so strict validation can reach the intended `environment_python_missing` result. Production source is unchanged. Local validation and the Linux-only case remain pending; D.3.2 is not accepted.
Local V.3H.1 checks passed: Ruff, Black, strict MyPy, dependency consistency, Python 3.12 grammar check, and diff check. Dependency-preparation tests collected 77 (12 passed, 65 Linux-only skipped); Personal Finance passed 338; the full 641-test suite passed 482 with 159 platform skips and no failures. Coverage: 6,357 statements, 4,298 covered, 2,059 missing (68%). Bash and Linux validation were unavailable. The corrected missing-Python fixture case was skipped on Windows and needs Linux verification. Production source remains unchanged; no commit or publication was made.
# D.3.2 — ACCEPTED (Linux verified)

Formal closure is based on owner-reviewed Quality and Deployment Gate run 47662698477, attempt 1, for `b0e7198ab9fbcae1049c2135522611b45de123e2`. Static quality and both Linux regression jobs succeeded; production deployment was skipped. Python 3.12.16 and 3.14.10 each passed all 641 tests with zero failures, skips, or deselections. The JUnit zero-skip validation succeeded. F1–F5 are resolved within the tested scope. Full run and coverage evidence is recorded in `docs/deployment/DEPENDENCY_PREPARATION_IMPLEMENTATION_REVIEW.md`.

This acceptance is limited to D.3.2 dependency-environment preparation. Production VM compatibility, operational resource and egress controls, metadata transition, activation, rollback, and readiness verification remain deferred. D.3.3 — Controlled Dependency Installation — is ready for separate implementation authorization; it has not begun.
## D.3.3.1 — Dependency installation design

D.3.2 remains formally accepted and Linux verified. D.3.3.1 documented the controlled-installation contract and dependency inventory. D.3.3.2's private, one-shot, wheel-only installer foundation is implemented locally and remains fail-closed because no approved offline artifact source exists. Linux verification, artifact provenance, OS-level egress enforcement, and the `sgmllib3k==1.0.0` exception remain unresolved. D.3.3 is not complete or accepted.

## D.3.3.2 local implementation status

The fixed private offline installer foundation is implemented locally in `scripts/prepare_dependencies.py`. The runtime manifest has one shared 64 KiB committed-blob limit, enforced through immutable Git object type and size preflight in fingerprinting, materialization, and dependency preparation. Eighteen targeted permanent cases were added: 15 portable and three Linux-only. The permanent suite now collects 697 tests; Windows validation collected 697 (518 passed, 179 Linux-only skipped, zero failed), with the 118-case dependency-preparation module reporting 33 passed and 85 skipped. The artifact resolver still fails closed before pip; synthetic invocations do not install packages. I1 aggregate deadline remains **OPEN — mandatory before artifact-source activation or real installation**. Linux verification and the artifact provenance/egress gates remain open. See `docs/deployment/CONTROLLED_DEPENDENCY_INSTALLATION_DESIGN.md` for coverage and validation detail. D.3.3.2 is not Linux accepted; D.3.3 is not complete.

### D.3.3.2-C-R.1 — C-R1 test-only correction

The materialized-manifest replacement test now asserts `candidate_source_mismatch`, the category raised by `_verify_materialized_source` during `_validate_existing_release` before installer launch. Production source, validation order, and exception categories are unchanged. The Linux-only test remains pending hosted execution; this does not close C-R1. The permanent inventory remains 697. I1 remains **OPEN — mandatory before artifact-source activation or real installation**.

### D.3.3.2-V.3C — F6 corrected locally

Run 47749666582, attempt 1, tested `4d2d6757b99f3c5b756ea864d9a23aadb078ed86`. Both Linux jobs failed the same pending-signal regression: Python 3.12.16 job 146399380268 and Python 3.14.10 job 146399380248 each collected 697, passed 696, failed one, and skipped zero. Both tracebacks ended with the expected context-level `dependency_attempt_interrupted` from `_attempt_signals`. Static quality passed; JUnit XML was generated, but the zero-skip gate was not established. Production deployment was skipped.

At the V.3C checkpoint, the existing test had been corrected to expect both installer-preflight interruption rejection and the enclosing attempt-context interruption; Linux verification was pending. This historical status is superseded by the V.4 result below. A completion marker proves the in-context no-launch, one-shot, and guard checks completed before teardown. Post-exit assertions cover handler restoration, attempt-owned guard/environment/workspace cleanup, and exact schema v1 source-prepared metadata preservation. Production files and interruption semantics are unchanged. Inventory remains 697.

The corrected Linux-only node and all 697 permanent cases must pass on Python 3.12 and 3.14, with zero failures/skips/deselections, successful JUnit generation and zero-skip validation, static checks passing, and production deployment skipped. I1 aggregate preparation deadline remains **OPEN — mandatory before artifact-source activation or real installation**. The artifact resolver remains fail-closed; D.3.3.2 is not Linux accepted and D.3.3 is not complete.

V.3C local Windows validation: corrected node collected and skipped as Linux-only; dependency preparation 118 collected (33 passed, 85 skipped); release preparation 50 collected (50 skipped); exact-SHA input validation 28 passed; Personal Finance 338 passed; full suite 697 collected (518 passed, 179 skipped, zero failed). Ruff, Black, strict MyPy, pip check, Python 3.12 grammar parsing, and diff check passed. Coverage was 7,110 statements, 4,592 covered, 2,518 missing (65%); Personal Finance 408/408 (100%). The existing Google GenAI deprecation warning was observed. The Linux-only regression has not passed Linux execution.

## D.3.3.2 — ACCEPTED / Linux verified (fail-closed scope)

Accepted exact checkpoint: `1189fe283ff8025120044238a4a3605aa1048359`. Quality and Deployment Gate run 47759134317 (run 21, attempt 1) succeeded. Static quality job 146429255322; Python 3.12 job 146429255571; Python 3.14 job 146429255606. Production deployment job 146430341455 was skipped.

On Ubuntu 26.04.1 LTS, Git 2.56.1, Pytest 9.1.1, Python 3.12.16 and Python 3.14.10 each passed 697/697 permanent tests with zero failures, skips, or deselections. Durations were 91.02 s and 145.00 s, respectively. Python 3.12 had zero pytest warnings; Python 3.14 had the existing unrelated Google GenAI `_UnionGenericAlias` deprecation warning. Static quality, dependency setup, pip check, Linux/Git capability checks, JUnit generation, and configured zero-skip validation succeeded. Coverage and evidence limitations are recorded in the dependency preparation implementation review and Linux verification plan.

F6 is **CLOSED / Linux verified**: both interruption boundaries, no-launch and one-shot checks, body completion, cleanup, guard removal, signal-handler restoration, and schema v1 preservation remain covered by the committed test. No production signal change was needed. I2, I4A–I4D, and C-R1 are closed / Linux verified; I3 is closed. Historical failure run 47749666582 and its F6 mismatch remain preserved.

Acceptance is limited to the implemented fail-closed installer foundation. The production artifact resolver remains unconditional; CI package installation was only for the test environment. **I1 remains OPEN — mandatory before artifact-source activation or real installation.** The aggregate deadline, artifact source/provenance, egress enforcement, production resource and Oracle VM validation, dependency integrity, persistent metadata, configuration validation, activation, rollback, orchestration, and production readiness remain outstanding. D.3.3 is incomplete; candidate dependency installation and production deployment remain disabled.

The workflow catalog retained an active entry for the removed diagnostic workflow, but its file was absent from `main` and the verified checkpoint and no run for the exact checkpoint SHA was reported. Deployment skip is workflow evidence, not direct production verification; repository administration settings and external systems were not independently checked.

Next proposed phase: separately authorized **D.3.3.3 design and provenance review** for the exact `sgmllib3k` source-build exception. This does not approve an artifact source or authorize implementation.

### D.3.3.3.1 — Source-build exception design and provenance review

The read-only review found that feedparser 6.0.12 declares unconditional `sgmllib3k` with no version constraint; the local environment has sgmllib3k 1.0.0, but its original artifact provenance is unknown. PyPI lists only an sdist for 1.0.0, no wheel, and no provenance attestation. The published digest is not an independently verified or approved artifact. Source/build files and requirements remain uninspected. The proposed architecture is a separately controlled external Linux wheel-preparation boundary, followed by wheel-only offline candidate installation after all gates. Details and observed metadata are in `docs/deployment/CONTROLLED_SOURCE_BUILD_EXCEPTION_DESIGN.md`.

**D.3.3.3.1 design complete; no build or artifact approved.** I1 remains **OPEN / mandatory before artifact-source activation or real installation**. The candidate resolver remains hard-disabled. Next proposed gate: separately authorize D.3.3.3.2 for exact source acquisition, independent identity verification, and non-executing archive/build-configuration inspection. Do not enable candidate installation.

### D.3.3.3.1A - Feedparser upgrade feasibility

A read-only official-metadata review found that Feedparser 6.0.13 replaced `sgmllib3k` with `feedparser-sgmllib`; 6.0.14 declares `feedparser-sgmllib>=2,<3`. Release 2.1.0 publishes a universal wheel and metadata for Python 3.12/3.14. Feedparser 6.0.14 plus `feedparser-sgmllib==2.1.0` is the leading **test candidate only**. This does not establish artifact contents, complete dependency resolution, Linux compatibility, parser behavior, artifact approval, or production readiness. The earlier estimate of 11 tests in `tests/test_fetcher.py` was corrected in D.3.3.3.1B: the module contains 12 functions and 12 cases, all mocking `feedparser.parse`. A real synthetic parser baseline was proposed as D.3.3.3.1B. The existing sgmllib3k source-build design remains the fallback pending a separate strategy decision. No dependency, application, test, or environment change was made. This supersedes the earlier proposed immediate move to D.3.3.3.2: first authorize the real parser baseline and a separate D.3.3.3.1C strategy decision; retain the source-build path if selected.

**I1 remains OPEN - mandatory before artifact-source activation or real candidate installation.** The aggregate 960-second deadline remains unimplemented; artifact provenance, full dependency closure, egress enforcement, resource validation, integrity, metadata, activation, recovery, and production-readiness gates remain open. The resolver remains hard-disabled. See [the feasibility review](deployment/FEEDPARSER_DEPENDENCY_UPGRADE_FEASIBILITY.md).

### D.3.3.3.1B - Real parser integration regression baseline

Added 17 portable cases in `tests/test_feedparser_contract.py` (9 collected) and `tests/test_fetcher_integration.py` (8 collected), with two shared synthetic RSS/Atom fixtures. The installed Feedparser 6.0.12 / sgmllib3k 1.0.0 parser is exercised directly on bytes and through the unmodified `_fetch_news` fetcher using local paths; parser output is not mocked. Windows Python 3.14.5 results: both modules passed independently and together twice; existing mocked `tests/test_fetcher.py` passed 12/12; full suite 714 collected, 535 passed, 179 existing platform skips, zero failures. Python 3.12 grammar parsing, Ruff, Black, strict MyPy, and pip check passed. No application defect requiring a production change was established. Invalid-date integration exposes Feedparser's deprecation warnings for its `updated` aliases. Overall statement coverage is 7,265 statements, 4,753 covered, 2,512 missing (65%); `news/fetcher.py` is 101/106 (95%), the new test modules are 100%, and Personal Finance remains 408/408 (100%). Details are in [the parser baseline](deployment/FEEDPARSER_INTEGRATION_REGRESSION_BASELINE.md).

These are local Windows results; Linux and Python 3.12 runtime validation remain pending. The 17 new tests add no skips. The committed runtime dependency versions and both manifests are unchanged. The Feedparser 6.0.14 / feedparser-sgmllib 2.1.0 pair remains only a candidate: no artifact was acquired or installed, and no compatibility comparison or strategy decision has occurred. Preserve the controlled sgmllib3k source-build fallback. **I1 remains OPEN - mandatory before artifact-source activation or real candidate installation.** The candidate resolver remains hard-disabled. Next proposed gate: separate review of D.3.3.3.1B, then authorization of D.3.3.3.1C dependency-strategy decision.

## Project scope realignment — Stage 1 minimum MVP deployment readiness

The active product priority is the first automated Personal Finance Gold–Silver Ratio report while preserving AI News. The existing implementation and tests provide the feature; no new application behavior was needed in this stage. The parser baseline previously expanded the suite to 714 cases, with all 17 added cases passing on Windows. Stage 1 added seven Linux-only deploy-script cases. Final local Windows coverage collected 721 tests: 535 passed, 186 platform-specific skips, zero failures; all new parser cases passed, and all seven deploy integration cases skipped because Bash/`flock` execution is Linux-only. Overall statement coverage was 4,779/7,397 (65%). Consolidated hosted Linux verification remains pending.

Stage 1 replaces the old `scripts/deploy.sh` behavior (`reset --hard origin/main` followed by unconditional pip installation) with an explicit full-commit, clean-checkout deployment that uses the existing VM virtual environment and the shared application operations lock. It refuses runtime manifest changes, validates the environment before and after checkout, preserves `.env`, `.venv`, and `logs/`, records the previous revision, and restores it on post-checkout validation failure. It never installs packages or invokes release preparation or the candidate dependency installer. Focused Linux deployment integration tests cover revision rejection, dirty worktree, shared lock, exact checkout, protected local state, manifest change rejection, and rollback; they are not executable on the local Windows host and require the next Linux run.

The GitHub Actions `daily.yml` production digest workflow was removed from the active branch workflow tree; its history remains in Git. VM cron is the intended sole production scheduler: keep AI News at `30 0 * * *`; Finance `35 1 * * *` is proposed only and must not be enabled before the first approved live report. Quality CI retains static checks and Python 3.12/3.14 regression, with automatic deployment disabled. Local `main` still contains the legacy ungated deployment workflow; the merge result must remove or neutralize it before integration.

The concise [Personal Finance MVP deployment runbook](deployment/PERSONAL_FINANCE_MVP_DEPLOYMENT_RUNBOOK.md) records the proposed Finance settings (`90/45/5` seconds), exact-revision rollout, no-send validation, rollback, first live send, and later cron enablement. These freshness values are provisional engineering choices, not provider guarantees, and require owner approval. Actual production configuration and cron were not changed; no VM or external service was contacted.

**Deferred infrastructure remains intact.** The custom dependency resolver still fails closed; I1 remains open and mandatory only before activating that custom installer/artifact path, which the conventional MVP deployment does not use. Feedparser migration, source-build exception, artifact provenance, aggregate installer deadline, persistent metadata, advanced activation/recovery, and orchestration are suspended and retained without activation.

### Simplified MVP delivery stages

1. **Minimum readiness adjustments — complete.** Conventional exact-revision deployment, safe rollback checks, runner log permissions, and workflow safety are in place.
2. **Consolidated checkpoint and hosted Linux verification — complete.** Commit `1de1e8fe9e7c351403b0e3e8738907da52e00eb4` passed the accepted hosted quality gate on Python 3.12 and 3.14; the main quality run also passed.
3. **Production configuration and controlled deployment — complete.** The verified revision is deployed on the existing VM; the existing venv was reused without package installation.
4. **First live Personal Finance report — complete.** The live run returned exit 0 with feature `AVAILABLE`, application `SUCCESS`, Telegram API acceptance, and operator-confirmed channel receipt.
5. **Cron scheduling — active; first scheduled verification pending.** AI News remains at `30 0 * * *` (00:30 UTC / 06:00 IST); exactly one Finance entry is installed at `35 1 * * *` (01:35 UTC / 07:05 IST). The first natural executions and corresponding logs have not yet been verified.

Gold API redistribution permission remains unconfirmed and is an outstanding operational consideration for ongoing automated distribution; it was deferred for the initial private report. The approved thresholds remain operating choices, not provider guarantees. This MVP progress does not mark D.3.3 complete or make custom dependency installation operationally ready.

### Quality-gated production deployment

The existing quality workflow now contains a production deployment job eligible only for successful pushes to `main` after static quality and both runtime regression jobs pass. It deploys the exact workflow SHA through the conventional VM deployment script, serializes deployments without cancelling an active run, skips stale targets, and requires strict pinned SSH host verification. Validation and development branch pushes, pull requests, and failed quality runs remain non-deploying. Production has not been changed by this workflow preparation. GitHub Actions secret-name availability could not be independently read; before main integration, verify `VM_HOST`, `VM_USER`, and `VM_SSH_KEY`, and configure `VM_KNOWN_HOSTS` with the verified host entry if absent. The custom dependency installer remains inactive.

### V1.1.1 — EUR/INR report enhancement

The compact Personal Finance report includes Frankfurter EUR/INR alongside USD/INR. Each direct pair request is validated and fails independently; EUR/INR failure does not affect USD/INR conversions, commodities, or report delivery. The report displays both rates and effective dates, with Frankfurter attribution. USD/INR alone converts gold and silver; Decimal calculations and the existing commodity freshness policy are preserved. V1.1.1 is included in the V1.2 Checkpoint 1 implementation baseline below. No AI News behavior, production schedule, or runtime dependency changed for the currency feature.

## V1.2 Checkpoint 1 — accepted implementation and validation

**Accepted implementation commit:** `9aa58e25a300c15da75c322db1478fdf5cdccfd9`.
**Accepted corrective commit:** `0099b1190e5d9f6850e923bc8344fa93e4abab63` (test-only; parent is the implementation commit).
**Hosted verification:** Quality and Deployment Gate, run 31 / `49778775127`, exact corrective SHA. Static quality passed; Python 3.12 and Python 3.14 Linux regression jobs passed, including the configured zero-skip validation. No production deployment ran from the validation branch.

The implementation provides a reusable standard-library SQLite repository for seven possible series: gold and silver USD spot snapshots, derived gold INR/10 g and silver INR/kg, Gold–Silver Ratio, USD/INR, and EUR/INR. Schema v1 stores `market_observations` and `observation_sources`, exact Decimal text, effective/observation date, IST collection date, source timestamp, UTC collection timestamp, currency, unit, source, observation type, quality, and source links for derived values. The absolute database location is configured through `FINANCE_MARKET_HISTORY_PATH`; the default is the sibling `.personal-finance-data/market_history.db`, outside the checkout. POSIX directory and file permissions are 0700/0600. The first accepted scheduled observation per instrument and IST date is canonical; repeats are idempotent. Currency reference identity includes pair, effective date, and normalized rate, so a reused rate is not written as a newly published rate. Invalid/stale values cannot replace accepted rows. Persistence happens before Telegram delivery; storage failure is reported while valid current-price reporting remains available.

At the original implementation checkpoint, focused history/application/settings/entry-point validation passed 162 tests. After the fixture correction, local Windows Python 3.14.5 validation passed 596 tests with 187 platform-specific skips and zero failures (783 collected); the POSIX parent-permission test is intentionally not executable on Windows. Ruff, Black, strict MyPy, pip check, and `git diff --check` passed. Hosted run 31 verified both Linux runtimes with zero failures and zero skips; the [V1.2 roadmap record](ROADMAP.md) identifies the accepted run and commits. Tracked `.coverage` remained unchanged. Neither Checkpoint 1 commit changed the runtime dependency manifests. No Checkpoint 1 deployment or live provider/Telegram call occurred.

Gold API historical access, storage, derived-data, and graphical redistribution rights remain unresolved; its free history allowance is limited and requires an API key. Frankfurter offers daily history, but underlying contributor data terms govern; blanket storage/redistribution permission is not established. Gold API live redistribution clarification also remains open. Matplotlib remains approved in principle only: Linux wheel metadata exists for the supported Python versions, but runtime compatibility, Oracle VM resources/headless rendering, and a controlled dependency deployment procedure remain to be validated. See [ADR-037](DECISIONS.md#adr-037-personal-finance-daily-market-history) and the [Personal Finance module guide](modules/PERSONAL_FINANCE.md).

## V1.2 Checkpoint 2: historical analytics

Implemented exact derived-input provenance within SQLite schema v1, consistent read/write validation, and point-in-time Decimal analytics. The daily text report includes compact dated previous observations where compatible history exists. Offline synthetic fixtures cover sparse dates, revisions, comparison alignment, storage integrity and independent history failure. Provider-specific backfill and production historical collection remain gated on applicable data rights. Matplotlib and Telegram media delivery remain Checkpoint 3 work. See the [Personal Finance module guide](modules/PERSONAL_FINANCE.md#checkpoint-2-historical-analytics).

Local Windows Python 3.14.5 validation passed 616 offline tests with 190 platform skips and 69% overall coverage. The analytics module reached 98% coverage. Ruff, Black, strict MyPy, pip check and diff whitespace checks passed. The tracked coverage file was preserved.

## V1.2 Checkpoint 3 — graphical reporting

Implemented the Matplotlib 3.11.2 Agg commodity, ratio and currency dashboards and text-first Telegram photo or album delivery. Offline synthetic coverage includes mixed availability, provenance of stored chart series, attachment construction and independent render and delivery failures. Four synthetic PNGs were generated outside the checkout and reviewed for layout and glyphs. See the [Finance module guide](modules/PERSONAL_FINANCE.md#checkpoint-3-graphical-reporting) for measurements and the proposed Checkpoint 4 deployment transition. Production deployment, Oracle VM resource validation and provider data permissions remain pending.

Local Windows Python 3.14.5 validation passed 650 offline tests with 190 platform skips and 71% overall coverage. The dashboard renderer reached 99% coverage. Ruff, Black, strict MyPy, pip check and diff whitespace checks passed. The tracked coverage file was preserved.

The operator accepted the Checkpoint 3 design. The final rendering pass adds header and footer clearance, chart legends, latest-stored value callouts, plain-language aligned comparisons, weekday FX gap preservation, and a compact partial-history layout. Four synthetic samples were regenerated outside the checkout for visual review.

## V1.2 Checkpoint 4 readiness assessment

The accepted candidate and both hosted Linux quality legs were verified at run 36. The read-only Oracle VM assessment confirmed a clean detached checkout at the current main SHA, a healthy conventional CPython 3.12.3 environment, both production cron schedules, and an absent production history database. The [deployment runbook](deployment/PERSONAL_FINANCE_MVP_DEPLOYMENT_RUNBOOK.md#v12-checkpoint-4-readiness) records the hash-verified wheel set, locked one-time dependency transition, rollback, and offline synthetic smoke procedure. Production activation and the VM smoke remain pending separate authorization and applicable data rights.

Final technical preparation reconciled the runbook with the existing offline manifest-guard test and prepared a verified offline wheel bundle. An isolated VM rehearsal is feasible within the observed resources and remains pending authorization to create, populate, run and remove an owner-only scratch workspace. Production activation and historical data rights remain pending.

The authorized Oracle VM rehearsal passed on 16 December 2026 UTC for release candidate `b4ed2a9f95b75981a16e248638337eacc851c823` and implementation `2da85afafbe066762ac08a5b948bd5c4d4ba9214`. All ten offline wheel additions installed in the isolated CPython 3.12.3 venv and passed pip check. The network-blocked smoke verified four 1080 x 1440 PNGs, isolated persistence and backup/restore, with 15.878 s overall duration and 175,020 KiB peak RSS. Cleanup removed the exact workspace and released the operations lock. Production stayed healthy on `8bed684c9e66898b05331d20403141ed17af828f`, with unchanged cron, configuration and runtime, and no history database. See the [rehearsal measurements](deployment/PERSONAL_FINANCE_MVP_DEPLOYMENT_RUNBOOK.md#oracle-vm-rehearsal-results). Provider data rights and production activation authorization remain outstanding.

## Personal Finance V1.2 production activation

The operator approved `f8d35664b24a084339c21e2b10f249cc2407d231` and accepted [run 38](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/49803286586) as exact-SHA quality evidence with a one-time waiver of separate main-branch CI. Main was fast-forwarded under a verified temporary workflow hold, followed by the locked offline dependency transition and activation on the VM. The workflow was restored to active, and no deployment run was queued. The runtime-manifest guard was preserved.

Production passed pip check and the network-blocked smoke. The single controlled Finance execution exited 0 and Telegram's API accepted the text report; operator receipt is pending confirmation. It persisted seven observations, including three derived values whose exact input links were verified. Graphical delivery was not attempted because first-day history was insufficient. Natural scheduled execution and actual production graphical delivery remain pending operational acceptance. AI News configuration, the 06:00 IST and 07:05 IST schedules, and the approved release remained intact. Automatic CI/CD was restored to its original enabled state. The verified rollback revision and virtual-environment backup remain available. See the [deployment runbook](deployment/PERSONAL_FINANCE_MVP_DEPLOYMENT_RUNBOOK.md#production-activation-result) for backup and measurements.

The operator deferred Gold API and Frankfurter usage clarifications for this release. Provider permission has not been established. Historical backfill remains disabled.
