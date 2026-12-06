# Personal Finance release readiness

Last reviewed 2026-12-04. This review covers the completed initial Gold–Silver Ratio workflow through Phase 1.15. It verifies local behavior and mocked integration. It does not authorize live activation.

## Release scope and conclusion

The delivered workflow includes independent Finance settings and entry point, Gold API retrieval, Decimal domain calculations, explicit freshness assessment, accepted and rejected report presentation, daily report composition, destination-bound plain-text Telegram delivery, and typed execution outcomes.

**Conclusion: ready for deployment preparation; not verified or approved for live production activation.** Local integration and regression evidence is strong. Production credentials, data-quality thresholds, market behavior, Telegram access, proxy requirements, VM compatibility, deployment configuration, scheduler ownership, operational handling, and rollback still require separate verification.

Readiness labels below mean:

- **PASS** — implementation or offline behavior is verified by source review or deterministic tests.
- **FAIL** — a confirmed defect exists. No release-blocking implementation defect was found in this review.
- **NOT VERIFIED** — available local evidence cannot establish the real production condition.
- **DEFERRED** — explicitly outside the current release scope.

An offline PASS does not imply provider accuracy, Telegram readership, production access, or operational readiness.

## Requirements traceability

| Requirement or approved direction | Implementation | Existing test evidence | Status and remaining limit |
| --- | --- | --- | --- |
| Independent Finance application in the shared repository | `personal_finance/`, `app/personal_finance_main.py` | `test_finance_main.py`, isolated module execution tests | PASS offline. Repository and package import are verified; deployment is separate. |
| Shared Telegram bot token | Finance settings load `BOT_TOKEN`; composition injects it into `TelegramTransport` | `test_composition_reuses_settings_policy_and_distinct_timeouts`, `test_finance_delivery.py` | PASS offline. Actual bot credentials and membership are NOT VERIFIED. |
| Separate Telegram destinations | `PERSONAL_FINANCE_CHAT_ID`, `PersonalFinanceTelegramDelivery`, AI News wrapper uses `CHAT_ID` | Settings collision tests, route-isolation tests, entry-point HTTP integration | PASS locally. Actual destination identity and permissions are NOT VERIFIED. |
| Finance has no AI provider requirement | Finance settings and entry point avoid AI settings/providers | Finance settings tests; subprocess success with AI variables removed | PASS offline. |
| Independent explicit Finance configuration | `personal_finance/settings.py`, entry point loader | Mapping isolation tests, config failures in entry-point and subprocess tests | PASS offline. Actual production environment is NOT VERIFIED. |
| Feature enablement | `FINANCE_GOLD_SILVER_RATIO_ENABLED`; disabled composition omits commodity dependencies | Disabled feature and subprocess tests | PASS. Disabled execution does not call either external service. |
| Retrieve gold and silver | `GoldApiProvider` through `CommodityMarketDataProvider` and `GoldSilverRatioService` | Provider tests and production-composition mocked HTTP tests | PASS mocked. Live access and service continuity are NOT VERIFIED. |
| Decimal ratio calculation | `CommodityPrice`, `GoldSilverRatio.ratio` | Model and formatter precision tests; adapter numeric decoding tests | PASS. No binary float conversion enters the calculation path. |
| Quote compatibility | Domain model validates symbol, currency, unit, positive finite price, aware time | Model, provider and service tests | PASS offline. Provider basis remains subject to provider limitations. |
| Timezone-aware timestamps | Adapter parses `updatedAt` to UTC; domain rejects naive values | Adapter, model, service, freshness and formatter tests | PASS offline. `updatedAt` is provider retrieval time, not a guaranteed trade time. |
| Quote freshness and timestamp skew | Explicit `QuoteFreshnessPolicy` stored in settings | Boundary and issue tests; end-to-end stale/skew/future cases | PASS using explicit test values. Production thresholds are NOT VERIFIED and unapproved. |
| Future timestamp validation | Policy compares signed ages with explicit future tolerance | Freshness tests and entry-point future timestamp integration case | PASS offline. Provider clock accuracy is NOT VERIFIED. |
| Accepted report formatting | Existing commodity formatter, generic report composer | Full expected-output and end-to-end delivery tests | PASS offline. |
| Rejected report formatting | Result formatter omits rejected prices and ratio, retaining reasons and provenance | Result formatter tests and stale/skew/future integration cases | PASS offline. |
| Retrieval failure reporting | Application service catches only `CommodityMarketDataError` and uses a static unavailable section | Application service tests; gold and silver retrieval failure integration cases | PASS offline. Failure detail is not copied to the report. |
| Daily report composition | `FinanceReportSection` and `compose_personal_finance_report` | Generic section tests and complete pipeline tests | PASS. Report date is supplied by entry point in IST. |
| Explicit Finance destination binding | Delivery binds `PERSONAL_FINANCE_CHAT_ID`; send has no override | Delivery tests, route isolation, entry-point integration | PASS offline. Caller configuration cannot prove the destination’s real-world identity. |
| Plain-text Telegram delivery | Shared transport called with no parse mode | Delivery and full composition tests | PASS. Finance content is not HTML-escaped or split. |
| Telegram API acceptance validation | Requires 2xx plus JSON Boolean `ok: true` | Transport tests for status, rejection, JSON, and network failures | PASS mocked. Acceptance does not mean a person read the report. |
| Structured execution outcomes | `FinanceRunResult` separates run status and feature availability | Application outcome matrix tests | PASS. |
| Independent module entry point | `python -m app.personal_finance_main`, guarded `main()` | Fresh process and subprocess `runpy` guard tests | PASS in the local harness. OS/deployment launch integration remains NOT VERIFIED. |
| IST report date | Aware UTC instant converted to fixed UTC+05:30 | Midnight boundary and subprocess tests | PASS. It does not depend on host timezone or IANA data. |
| Exit-code contract | Entry point maps SUCCESS/SKIPPED 0, FAILED 1, configuration 2, DEGRADED 3, unexpected 4 | Unit mapping and isolated module execution cases | PASS offline. Deployment wrappers have not run the Finance command. |
| Sanitized failures | Configuration messages use the safe error contract; unexpected logging emits stage and exception type | Synthetic-secret caplog and subprocess tests | PASS for tested paths. |
| Offline execution | HTTP boundaries are mocked; audit hooks deny socket connection and DNS in validation | Full suite harness, transport/provider tests, subprocess harness | PASS for this validation run. No live API or message was sent. |
| AI News backward compatibility | Existing AI News entry point and wrapper remain; sender still uses HTML, `CHAT_ID`, 30-second timeout, preview disablement, and existing chunks | All 85 original AI News regression cases; Telegram route tests | PASS on tested behavior, with intentional transport differences detailed below. |

## Integration acceptance matrix

The actual entry-point composition is exercised with synthetic settings and mocked Requests sessions. One send is attempted for every enabled feature run, including expected market-data failures. No automatic request or delivery retries occur.

| Scenario | Gold API GETs | Telegram POSTs | Exit | Evidence |
| --- | ---: | ---: | ---: | --- |
| Fresh quotes, accepted by Telegram | 2 | 1 | 0 | `test_production_composition_offline_end_to_end`, `accepted` scenario |
| Stale gold | 2 | 1 | 3 | Same integration test, `stale_gold` scenario |
| Stale silver | 2 | 1 | 3 | Same integration test, `stale_silver` scenario |
| Timestamp skew exceeded | 2 | 1 | 3 | Same integration test, `timestamp_skew` scenario |
| Future timestamp beyond tolerance | 2 | 1 | 3 | Same integration test, `future_timestamp` scenario |
| Gold HTTP retrieval failure | 1 | 1 | 3 | Same integration test, `gold_retrieval_failure` scenario |
| Silver HTTP retrieval failure | 2 | 1 | 3 | Same integration test, `silver_retrieval_failure` scenario |
| Invalid gold quote payload | 1 | 1 | 3 | Same integration test, `invalid_gold_response` scenario |
| Valid quotes, Telegram API rejection | 2 | 1 | 1 | Same integration test, `telegram_rejection` scenario |
| Valid quotes, Telegram timeout | 2 | 1 | 1 | Same integration test, `telegram_timeout` scenario |
| Stale quote, Telegram API rejection | 2 | 1 | 1 | Same integration test, `stale_delivery_rejection` scenario |
| Feature disabled | 0 | 0 | 0 | `test_disabled_feature_skips_external_requests`; module subprocess case |
| Missing bot token | 0 | 0 | 2 | Invalid configuration matrix; settings tests |
| Missing Finance destination | 0 | 0 | 2 | Invalid configuration matrix; module subprocess case |
| Known Finance/News destination collision | 0 | 0 | 2 | Invalid configuration matrix; settings collision tests |
| Required freshness threshold missing | 0 | 0 | 2 | Invalid configuration matrix; settings tests |
| Invalid feature flag or timeout | 0 | 0 | 2 | Invalid configuration matrix; settings tests |
| Unexpected constructor exception | 0 before failure | 0 | 4 | Isolated module-execution unexpected case |

The execution guard was run in isolated subprocesses with synthetic configuration for success, disabled, configuration failure, degraded delivery, failed delivery, and an unexpected dependency-construction exception. All HTTP calls were intercepted by an in-process Requests stub; socket connection and DNS audit events were rejected. The package was made importable from a parent working directory, while dotenv loading was stubbed so the actual project `.env` was never read.

## Financial correctness

- Requests JSON decoding supplies `Decimal` for fractional numbers, while integer JSON values convert exactly to Decimal. Adapter tests use real offline `requests.Response` objects and assert exact coefficients.
- Domain validation rejects nonfinite or nonpositive prices, wrong commodity symbols, incompatible currency or unit, and naive timestamps.
- Gold and silver retrieval is sequential. The ratio uses the original Decimal quotes; `ROUND_HALF_UP` formatting is separate from the calculation.
- Freshness uses the calculation timestamp, UTC-normalized quote ages, absolute quote timestamp skew, and explicitly supplied limits. Equality at each threshold is accepted. Stale and future ages retain their sign in the assessment.
- Rejected quotes keep their assessment and timestamps but the report does not show the rejected prices or current ratio. Retrieval failures use a static unavailable section with no invented values or raw provider details.
- Report date is fixed IST from an aware UTC instant. Provider timestamps are formatted for display in Asia/Kolkata using the declared `tzdata` dependency.

These are offline correctness findings. Gold API accuracy, source timing, actual market observations, and quote synchronization are not guaranteed by the tests or provider contract.

## Configuration lifecycle

Finance settings do not validate at import. The entry point loads only `<repository-root>/.env` during `main()`, using `override=False`, then validates settings before constructing the provider or transport. A caller-supplied `PERSONAL_FINANCE_CHAT_ID` is mandatory; `CHAT_ID` is optional and used only for known collision checks. AI provider keys and AI News settings are not used. When the feature is disabled, no freshness thresholds are required and no commodity provider, service, or feature is assembled.

Tests verify root-path selection, `override=False`, no import-time dotenv calls, absent configuration behavior, AI News variable absence, disabled settings, and no dependency composition after invalid settings. The actual root `.env` was not loaded or modified. A direct temporary dotenv file read could not be completed in the restricted workspace because temporary-file writes and cleanup were denied; the loader call contract is verified, while direct file discovery is NOT independently verified in this review.

## Telegram destination and delivery review

AI News continues through `telegram.bot.send_message(message)`, which selects its configured `CHAT_ID`, uses HTML parse mode, disables previews, and uses the existing 30-second timeout. It receives already formatted chunks in their existing order.

Finance delivery binds its own explicit `PERSONAL_FINANCE_CHAT_ID`, sends the complete report unchanged with no parse mode, and uses the transport’s 10-second timeout. The configured commodity timeout is not passed to Telegram. Integration tests verify destination separation, no fallback, and no second route after failures.

Shared transport accepts success only for HTTP 2xx plus JSON Boolean `ok: true`. It treats HTTP errors, Telegram rejection, malformed or unexpected JSON, connection errors, and timeouts as failure. TLS verification remains enabled, redirects and Requests environment configuration remain disabled, and there are no retries. The Finance delivery adapter rejects blank/invalid Unicode input and reports over 4,000 UTF-16 code units without truncating. Finance splitting is deferred. Telegram acceptance is not confirmation of human receipt or readership.

AI News has intentional behavior differences from the prior direct Requests sender: stricter API-success validation, redirects disabled, Requests proxy/netrc environment overrides disabled, and sanitized failure logs. The old sender used Requests’ environment defaults, so an environment-proxy-dependent deployment may be affected. Production egress and proxy requirements are NOT VERIFIED; verify direct outbound HTTPS before activation. Do not add proxy behavior without a separate decision.

## Execution outcomes

| Feature result | Delivery | Run status | Exit |
| --- | --- | --- | ---: |
| Accepted | Accepted by Telegram | SUCCESS / AVAILABLE | 0 |
| Rejected | Accepted by Telegram | DEGRADED / UNAVAILABLE | 3 |
| Retrieval error | Accepted by Telegram | DEGRADED / UNAVAILABLE | 3 |
| Accepted, rejected, or retrieval error | Failed/unconfirmed | FAILED with corresponding feature availability | 1 |
| Disabled | Not attempted | SKIPPED / DISABLED | 0 |
| Configuration validation error | Not composed | — | 2 |
| Unexpected ordinary exception | No extra notification | — | 4 |

`KeyboardInterrupt` and `SystemExit` are not swallowed. Unknown outcomes fail closed. An unexpected failure is logged by stage and exception class only. No failure notification or automatic retry is sent.

## Architecture and import isolation

The domain models depend on standard-library types. Provider, application, formatting, settings, delivery, and transport boundaries are separate. The entry point is the composition root. Finance settings and the shared Telegram transport do not import AI News configuration. The Finance application service does not construct concrete HTTP clients. Finance delivery does not import the AI News sender. Fresh-process checks confirm the entry point does not load `app.settings`, `app.config`, `app.main`, AI provider modules, the summarizer, or `telegram.bot`.

No circular dependency or confirmed implementation defect was found. This review added only integration evidence; it did not change runtime behavior.

## Security and offline test safety

Synthetic markers are used for tokens, destinations, and exception contents. Settings representations omit token and destination. Configuration errors do not include supplied secret values. The shared transport does not log token-bearing URLs, raw request exceptions, response bodies, chat identifiers, or message contents. Entry-point unexpected errors log only stage and exception category; tests assert sensitive markers do not reach logs or subprocess output.

All commodity and Telegram HTTP boundaries in tests use mocks or stubs. Quality/test execution sets `PYTHON_DOTENV_DISABLED`, supplies synthetic variables, and installs an audit hook that rejects socket connection and DNS events. The isolated module harness independently applies the same network restriction. No AI provider call, email, live market request, or Telegram send occurred.

## Python, platform, and quality results

| Check | Result |
| --- | --- |
| Python 3.14.5 runtime | Verified on Windows using the project virtual environment. |
| Python 3.12 syntax | Both new entry-point files parse with Python 3.12 grammar. This is not runtime verification. |
| Python 3.12 runtime / production Linux runtime | NOT VERIFIED; no local 3.12 interpreter and no VM access in scope. |
| Windows path behavior | Root dotenv path is derived from `Path(__file__).resolve()`, not the current directory. Module harness was launched from the repository parent. |
| Linux path/runtime behavior | Source uses portable `pathlib`, fixed IST offset, standard-library APIs available in 3.12, and existing declared Requests/python-dotenv dependencies. Runtime is NOT VERIFIED. |
| Ruff / Black / strict mypy | PASS. |
| `pip check` / `git diff --check` | PASS. No dependency changes. |
| Tests | 457 passed after the focused integration additions; 338 Personal Finance tests and all 85 original AI News regression cases. No failures or skips. |
| Coverage | 97% overall (3,762/3,883); 93% application source (1,446/1,559); 100% Personal Finance (408/408). Focused statements/branches: settings 84/84 and 18/18; transport 56/56 and 14/14; delivery 20/20 and 8/8; application 46/46 and 8/8; entry point 78/78 and 10/10. |
| Warnings | Existing Gemini SDK deprecation warning remains. |

Coverage was written to a temporary coverage path. The tracked `.coverage` file hash remained unchanged.

## Confirmed defects and resolutions

No confirmed runtime defect required a production-code change. The expanded end-to-end test uses an injected fixed calculation clock so quote freshness and future-timestamp cases are deterministic. Phase 1.15 found missing cross-component test evidence for silver retrieval failure, invalid quote payloads, timestamp skew/future outcomes, Telegram timeout, pre-composition configuration rejection, and ordinary module-execution outcomes. Focused cases were added to the existing entry-point integration suite; the production composition remains the path under test.

The attempted temporary dotenv-file test could not write or clean up under the managed workspace permissions. Its temporary directories were removed. Direct file loading remains a verification limitation; no project dotenv file was touched.

## Production readiness gaps

| Open item | Classification | Required before activation |
| --- | --- | --- |
| Production quote-age, timestamp-skew, and future-tolerance thresholds | NOT VERIFIED — activation blocker | Approve values based on representative observations; do not deploy guessed defaults. |
| Representative provider timestamp observations | NOT VERIFIED — activation blocker | Observe intended run windows and compare both symbols. |
| Weekend and holiday behavior | NOT VERIFIED — activation blocker for scheduled reporting | Establish how stale/retained quotes should be reported; no calendar policy exists. |
| Upstream market data delays and accuracy | NOT VERIFIED — activation blocker for financial use | Provider disclaims timeliness/accuracy; establish acceptable reliance and report caveat. |
| Delivery-time freshness | DEFERRED — activation decision required | Reports may be delayed after calculation; decide whether a second freshness check is required. |
| Market data retry policy | DEFERRED — accepted initial limitation, activation decision required | Current behavior makes one request per quote; select operational recovery policy. |
| Telegram duplicate delivery risk | NOT VERIFIED — activation blocker | No idempotency key; confirm schedule exclusivity and duplicate tolerance. |
| Finance destination identity | PASS (read-only verification) | The owner-supplied destination resolved to the intended channel and differs from the AI News channel; it has not been written to production configuration. |
| Bot membership and permissions | PASS (read-only verification) | Bot is administrator with `can_post_messages=true` in both intended channels. Actual message delivery remains unverified. |
| Provider onward redistribution terms | NOT VERIFIED — activation blocker | Gold API terms reviewed do not expressly resolve Telegram onward redistribution. |
| Oracle VM Python runtime | NOT VERIFIED for Finance execution — activation blocker | The VM inventory confirms Python 3.12.3, but Checkpoint 4 is not deployed and the Finance application has not run there; validate it during approved deployment preparation. |
| Production dependency compatibility | PASS for inventory only; NOT VERIFIED for Finance execution | All inspected runtime package pins match the repository declarations and `pip check` passes. Validate Finance execution on the deployed Linux runtime later. |
| Finance deployment automation/configuration | DEFERRED — activation blocker | Current deploy script installs app dependencies but does not configure Finance secrets or run Finance. |
| Production dotenv permissions | PASS (mode correction only) | After explicit approval and ownership checks, the root `.env` mode is `0600`; owner/group/size/mtime remained unchanged. Values were not read. Extended ACLs could not be inspected because `getfacl` was unavailable. |
| Existing scheduler activation | NOT VERIFIED — activation blocker | VM cron is active with the AI News runner; confirm GitHub Actions activation and authoritative ownership in Phase 1.16.2. |
| Potential overlapping VM and Actions schedules | NOT VERIFIED — activation blocker | Both repository definitions show a 00:30 UTC / 06:00 IST AI News schedule; verify active dispatchers and avoid duplicate runs. |
| Finance cron schedule | DEFERRED — activation blocker | No Finance schedule is approved or configured. |
| Exit-code handling by deployment/scheduler wrappers | NOT VERIFIED — activation blocker | Existing `run.sh` uses `set -e` for AI News only; add/approve Finance wrapper and verify nonzero status handling separately. |
| First controlled live execution | NOT VERIFIED — activation blocker | Perform only after explicit operational approval and the above setup. |
| Scheduled execution verification | NOT VERIFIED — activation blocker | Verify one controlled scheduled run and monitoring after activation approval. |
| Rollback procedure | NOT VERIFIED — activation blocker | Define how to disable the Finance schedule and restore a prior release. |
| Finance report splitting | DEFERRED — technical debt | Current adapter enforces one-message length and rejects oversized reports. |
| AI News HTML/Unicode chunking limitations | DEFERRED — existing technical debt | Chunker remains unchanged and is not HTML- or grapheme-aware. |
| Tracked `.coverage` housekeeping | DEFERRED — separate repository housekeeping | File remains tracked and unchanged by this phase. |
| Gemini SDK deprecation warning | DEFERRED — dependency maintenance | Existing warning, no dependency changes authorized here. |
| Requests proxy dependence | NOT VERIFIED — activation blocker if proxy is required | Shared transport disables environment proxy/netrc settings; verify direct egress. |

## Deployment preparation decision

The current application is functionally complete for the approved initial commodity report and is **ready for deployment preparation**. Deployment preparation must resolve the activation blockers above. The application is **not ready or approved for live production activation**. No credentials were used, no production systems were accessed, and no deployment or scheduler configuration was changed.

## Phase 1.16.1 Oracle VM audit update

A later authorized read-only inventory confirmed Ubuntu 24.04.5 LTS, x86_64, Python 3.12.3 in the existing venv, matching runtime dependency pins, a clean deployed `main` worktree, UTC system timezone with synchronized NTP, and an active existing AI News cron job. The deployed commit is an ancestor of local Checkpoint 4; the Finance code is not deployed. Resource inventory suggests the initial Finance workload is light for this VM, with limited memory and no swap; no Finance performance measurement was made.

The audit confirmed the repository-root `.env` has mode `0664`, a configuration confidentiality blocker. No values were inspected and no permissions were changed. Proxy values in dotenv were not inspected; direct network connectivity was not tested. The existing schedule and potential GitHub Actions overlap require the Phase 1.16.2 scheduler audit. See the [sanitized Oracle VM environment audit](../deployment/ORACLE_VM_ENVIRONMENT_AUDIT.md).

Production activation remains unapproved. The runtime and dependency inventory does not constitute Linux execution verification, and this audit made no deployment or configuration changes.


## Phase 1.16.2 deployment and scheduler audit update

The deployment/scheduler audit confirmed a VM AI News cron entry at 00:30 UTC / 06:00 IST and a matching Actions schedule definition. Actions enablement/history remains unverified, so duplicate execution is possible but not confirmed. The push-triggered deploy job is not gated on quality CI and resets the checkout in place before reusing the virtual environment and installing requirements. The deployed shell scripts match local hashes. No Finance schedule exists.

The `.env` mode `0664` remains an activation blocker. Proxy compatibility, scheduler ownership, concurrency, Finance exit-code monitoring, and rollback remain unverified or unresolved. See the [deployment and scheduler audit](../deployment/DEPLOYMENT_AND_SCHEDULER_AUDIT.md). No production state was changed and activation remains unapproved.


## Phase 1.16.3 Gold API assessment update

The provider contract remains compatible with the existing adapter in a limited review: the API docs/FAQ currently describe unauthenticated XAU/XAG live spot prices in USD per troy ounce, UTC `updatedAt` as provider source-fetch time, and 30-second update/cache cadence. Three paired weekday observations and one VM pair returned HTTP 200 with valid fields, observed age up to about 31 seconds, and one-second skew. This is not representative freshness evidence and does not verify market closures or an SLA.

The provider advertises unlimited live price requests but prohibits spam; FAQ attribution is appreciated, not required. Terms permit commercial use but do not expressly address this private Telegram redistribution use. Obtain clarification. All production freshness thresholds remain pending. The complete evidence and follow-up plan are in the [Gold API assessment](../deployment/GOLD_API_PRODUCTION_ASSESSMENT.md). Production activation remains unapproved.


## Phase 1.16.4 Telegram channel verification update

The owner confirmed both intended routes are Telegram channels. Read-only Bot API checks confirmed the AI News channel and replacement Finance channel are distinct; the bot is an administrator with `can_post_messages=true` in each. An earlier Finance identifier returned HTTP 403; the owner-supplied replacement resolved successfully. The shared transport accepts channel identifiers without code changes. No `sendMessage` request was made, so actual delivery remains unverified. The Finance identifier has not been added to production configuration. No permission or configuration change occurred. See the [verification report](../deployment/TELEGRAM_DESTINATION_VERIFICATION.md).


## Phase 1.16.5 configuration readiness update

The earlier dotenv permission blocker has been addressed: after explicit approval and confirmation that the root dotenv owner matches the application, cron, and deployment account, the existing file mode was changed to `0600`. Owner, group, size, and modification time were unchanged; file values were not read. The VM lacked `getfacl`, so extended ACL inspection remains unavailable. The prior `0664` mode was a potential exposure risk; there is no evidence of compromise and credentials were not rotated.

Phase 1.16.5B prepared a disabled, placeholder-only Finance configuration overlay and successfully exercised actual `python-dotenv` file loading with a synthetic repository-root file. Process environment precedence, missing configuration, disabled settings without thresholds, enabled settings with explicit synthetic thresholds, collision detection, and no AI credential requirement were verified offline. No production Finance values were added. Phase 1.16.5C and production activation remain pending. See the [configuration readiness assessment](../deployment/PERSONAL_FINANCE_CONFIGURATION_READINESS.md).


## Phase 1.16.6A deployment design update

Phase 1.16.6A produced a deployment design comparing a Python 3.12/3.14 quality gate, exact-SHA deployment, versioned releases, matched dependency environments, shared locking, runners, and scheduler ownership. The workflow-related target decisions were adopted and implemented locally in Phase 1.16.6B; lock, runners, release activation, rollback, and scheduler migration remain proposals for later approved phases. See [Deployment Infrastructure Design](../deployment/DEPLOYMENT_INFRASTRUCTURE_DESIGN.md). Phase 1.16.5C, provider follow-ups, and production activation remain pending.


## Phase 1.16.6B quality CI update

The approved CI topology is implemented locally: one quality workflow with Python 3.12/3.14 runtime regression legs, one Python 3.14 static quality job, synthetic configuration, and no production secrets in quality jobs. Python-level socket/DNS blocking is active in pytest. Deployment is explicitly inactive even after successful checks; the separate legacy deploy workflow was removed locally. The daily GitHub delivery workflow remains unchanged for a future controlled migration. No hosted GitHub configuration was changed, and no deployment occurred.

Local checks passed on Python 3.14: 457 tests, including the 85 original AI News cases; 338 Personal Finance tests; 97% overall statement coverage; 100% Personal Finance coverage; Ruff, Black, strict MyPy, and `pip check`. The Python 3.12 GitHub leg and all hosted workflow behavior remain unverified. The new workflow uses mutable `actions/checkout@v4` and `actions/setup-python@v5` tags; immutable SHAs were not independently verified and no SHA was guessed. See [quality CI and deployment gating](../deployment/QUALITY_CI_AND_DEPLOYMENT_GATING.md).

Phase 1.16.6C is the next proposed implementation phase. Production configuration, representative provider observations/threshold decisions, lock/runners, release deployment, rollback, scheduler migration, and production activation remain pending.


## Phase 1.16.6C runner infrastructure update

The repository now has an independent Finance runner and a shared Bash helper used by AI News and Finance. Both select explicit application/interpreter/log/state paths, use one Linux `flock`, apply bounded acquisition, preserve Python exit statuses, append separate application logs, and record sanitized runner events. The implementation rejects unsafe existing lock/log files without changing their modes. The test suite adds Linux-only temporary-path tests for application routing, statuses, contention, cross-application overlap, lock descriptor inheritance, signal forwarding, permissions, and secret markers.

No Linux shell was available locally (WSL is not installed), so the new Linux tests are expected to skip on Windows and await execution in the existing Ubuntu Actions matrix. No production VM, cron, deployment script, or configuration was touched. Log path/mode compatibility and actual production lock ownership must be verified before controlled runner adoption. See [Application Runners and Operational Locking](../deployment/APPLICATION_RUNNERS_AND_OPERATIONAL_LOCKING.md). Phase 1.16.6D remains pending.

## Linux runner verification status

Phase 1.16.6C runner implementation is locally present, but Linux runtime verification is still pending. The Windows host skipped all 36 Linux-only infrastructure cases. Phase 1.16.6C-V identified incomplete subprocess cleanup in the runner tests and the need for an explicit quality-workflow trigger for the proposed validation branch. Both must be addressed before publication. Hosted workflow safety must also be checked read-only because local files do not establish current GitHub configuration. See [Linux Infrastructure Verification Plan](../deployment/LINUX_INFRASTRUCTURE_VERIFICATION_PLAN.md). No CI run has verified Linux behavior; this does not change the deployment-preparation conclusion into approval for activation.

## Phase 1.16.6C-V pre-publication review

The approved test cleanup and exact validation-branch workflow trigger are implemented locally. Validation preserves the 36 Linux infrastructure test cases and adds preflight checks in Ubuntu CI for Bash/`flock` capability, shell syntax, LF endings, and the scripts' `100644` Git mode (the runner contract invokes them through Bash). Windows checks pass, but 36 Linux cases remain skipped; Linux runtime verification is pending.

Read-only public GitHub metadata confirms an active legacy deployment workflow restricted to pushes to `main`, active hosted quality, and AI Daily Digest disabled due to inactivity. The proposed validation branch does not exist and is not among remote branches. Recent hosted run metadata was inspected without logs/artifacts. Repository Actions policy, branch protection, webhooks, and app integrations were inaccessible without authenticated administrative permission. Although no hosted workflow trigger for the proposed branch points to production, publication is not fully cleared until those external settings/integrations are confirmed safe. No credentials were accessed and no workflow was run. See the [Linux infrastructure verification plan](../deployment/LINUX_INFRASTRUCTURE_VERIFICATION_PLAN.md).

### Linux runner verification update

The validation run for the published checkpoint failed. Python 3.12.16 and Python 3.14.10 each executed 493 tests: 491 passed, two failed, zero skipped, with 96% overall coverage; all 36 Linux runner tests ran in both legs and two failed due to fixture setup assumptions. Strict MyPy identified four unused type-ignore comments in the runner tests. The deployment job was skipped. Linux CI is **FAILED / unresolved**, and production activation remains unapproved. No retry or implementation correction was made.

### Phase 1.16.6C-V.5 local correction

The first failed CI evidence is retained. Only runner-test setup and typing were corrected; no Personal Finance application or runner behavior changed. Local Python 3.14.5 validation passes Ruff, Black, strict MyPy, `pip check`, all 338 Personal Finance tests, and the 457-test suite; 36 Linux runner tests skip on Windows. Overall coverage is 90%, and Personal Finance coverage is 100%. Linux verification remains pending the second Ubuntu matrix run with all 493 tests passing and no capability skips.

### Follow-up Linux CI evidence

Follow-up commit `972bed5d9e03daa2e42230dcebc977649610331d` triggered [run 47421701973](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/47421701973), which reports overall Success; the deployment job was skipped. The page lists two completed runtime jobs, but individual logs require sign-in and the public API was rate-limited. Per-runtime totals, zero skips, coverage, and exact interpreter versions are not verified. Linux integration readiness remains **PARTIALLY VERIFIED** pending the owner-provided test summaries; production activation remains unapproved.

### Phase 1.16.6C-V.6 accepted Linux evidence

The repository owner supplied screenshots and detailed test logs for the exact run; the evidence was reviewed but not independently fetched through authenticated access. Python 3.12.16 and 3.14.10 on GitHub-hosted Linux each passed 493/493 tests with zero skips, including all 36 runner infrastructure tests. Dependency installation, pip check, Linux capability preflight, and static quality passed. Overall Python statement coverage was 97% on both versions; Personal Finance production statement coverage was 100%. The deployment job was skipped. Linux runner infrastructure verification is **PASS**, and Phase 1.16.6C is complete. Shell coverage is not represented by Python coverage. Oracle VM runtime, deployment, release activation, scheduler migration, and rollback remain unverified; production activation remains unapproved.
### Phase 1.16.6D.2 — exact-SHA source preparation

The local preparation component accepts an explicit local Git worktree, existing private deployment root, and full commit SHA; reads the selected commit tree and blobs; verifies the candidate; and publishes it to a SHA-named release directory without replacement. Metadata records only `source_prepared`, with dependencies not installed, validation not run, and activation inactive. Portable Windows validation passed 10 focused tests. Linux-only publication tests are not executed on Windows and remain pending an Ubuntu CI run. No Oracle VM paths, credentials, configuration, or release pointers were accessed or changed. D.3 remains pending review and must provide the release-specific environment before a candidate can proceed.

### Phase 1.16.6D.2-V.1 review status

D.2 remains unaccepted. Static review identified a blocker in restrictive permissions for implicit nested candidate directories: under a conventional process umask, the current recursive creation may produce a parent directory that candidate verification rejects. No production or runner behavior changed. Resolve this finding and the required Linux test-readiness items before preparing or publishing another validation checkpoint. See [Exact-SHA Preparation Verification](../deployment/EXACT_SHA_PREPARATION_VERIFICATION.md).


## D.2-V.1A

D.2-V.1A corrections passed local static checks and Windows regression validation, including all 338 Finance cases. Linux candidate publication and D.2 acceptance remain pending.


## D.2-V.1B

V.1B verified local-only Git object reads on Windows using synthetic promisor repositories and a transport sentinel. D.2 publication behavior and both Linux runtime legs remain pending.


## D.2-V.4A

Run 47621976360 passed all 338 Finance tests on both runtimes with 100% Finance production coverage. Two candidate preparation tests failed on both runtimes. Local test-only corrections require Linux revalidation before D.2 acceptance.


## D.2-V.4A.1

V.4A.1 adds ten Linux candidate safety regressions. Linux verification of the corrective checkpoint remains pending.


## D.2 closure and dependency preparation design

Run 47623140886 passed 556 cases on each Linux runtime, including all Finance regressions. Finance production and entry-point coverage remained 100%. D.2 is accepted in its Linux scope. Dependency preparation is at design review, and production deployment remains unauthorized.


## D.3.2-V.1A writer supervision

The Finance runner uses the shared guard gate and returns preflight status 78 on recovery-required state. All 338 Finance tests passed locally. Linux runner behavior and production deployment remain pending.
