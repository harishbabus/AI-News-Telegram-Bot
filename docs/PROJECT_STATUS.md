# Project status

Last updated 2026-12-04.

## Phase and repository

Current project name is `AI-News-Telegram-Bot`.

GitHub repository [harishbabus/AI-News-Telegram-Bot](https://github.com/harishbabus/AI-News-Telegram-Bot).

Phase 0 documentation and Phase 0.1 environment stabilization are complete. Phases 1.1 to 1.5 delivered the Personal Finance models, commodity provider contract, Gold API adapter, and commodities section formatter in local checkpoint `e8a3c14` on `main`. Phases 1.6 through 1.9 added ratio retrieval, freshness assessment, typed feature outcomes, and report composition. These phases remain uncommitted.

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

## Technical debt and open verification

- Telegram uses a global destination, imports AI News settings, and has no finance-safe routing path. Settings validate AI credentials at import, parse the SMTP port even when email is disabled, and require sender, recipient, and password when email is enabled.
- Orchestration ignores individual Telegram send results and logs broad exceptions without explicitly failing the job. Audit chat identifiers and upstream error response text before sharing logs.
- Sequential RSS retrieval, best-effort publisher verification, in-memory deduplication, and hard-splitting long HTML paragraphs limit reliability.
- Quality CI uses Python 3.14, scheduled GitHub Actions uses 3.12, and the deployment workflow is triggered independently of quality CI. Confirm VM timezone and which schedules are active before adjusting production scheduling.
- Production limits for quote age, timestamp skew, and future tolerance are unapproved. Typical upstream data delay and skew, weekend and holiday behavior, delivery-time freshness, retry policy, and explicit onward redistribution terms remain open. Confirm the production VM's Python version and scheduler configuration, finance bot access and destination, and the proposed 07:05 IST schedule before rollout. See the [decision register](DECISIONS.md) and [finance design](modules/PERSONAL_FINANCE.md).

## Pending and next step

Phases 1.6 through 1.9 are ready for the second local Git checkpoint after explicit approval. Independent Personal Finance configuration validation follows the checkpoint. Production limits, delivery-time checks, retrieval-failure orchestration, and Telegram routing remain later work. See the [roadmap](ROADMAP.md).
