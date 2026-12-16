# Architecture decision register

Approved entries capture project direction. Proposed entries require verification or approval before adoption.

| ID | Title | Status | Context | Decision | Rationale | Alternatives considered | Consequences |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ADR-001 | Repository continuity | Approved | The AI News project has existing history and automation. | Retain its GitHub repository and name. | Preserve continuity. | Rename or create a second repository. | New modules share repository history and CI. |
| ADR-002 | Separate finance domain | Approved | Finance has distinct data and workflows. | Introduce Personal Finance as a separate application domain in a modular monolith. | Keep domain boundaries clear. | Extend AI News orchestration or use a separate service. | Finance gets its own domain and orchestration. |
| ADR-003 | Ratio feature ownership | Approved | Gold–Silver Ratio is the first finance capability. | Implement it within Personal Finance. | Keep related market features together. | A standalone ratio application. | Future finance features can share its domain facilities. |
| ADR-004 | AI News compatibility | Approved | Existing reports have established consumers and scheduling. | Preserve existing AI News functionality. | Avoid regressions. | Replace the current pipeline or schedule. | Run AI News regression checks with finance changes. |
| ADR-005 | Independent execution | Approved | Each application has independent dependencies and scheduling needs. | Use separate executable entry points. | Isolate failures and configuration. | One entry point running all jobs. | Each job can run independently. |
| ADR-006 | Shared infrastructure | Approved | Both modules need notifications and logging. | Reuse infrastructure where practical. | Avoid duplication. | Duplicate adapters or share domain logic too. | Shared adapters need explicit, compatible inputs. |
| ADR-007 | Finance Telegram group | Approved | News and finance have different audiences. | Use a separate finance destination. | Route reports to their intended subscribers. | One combined Telegram group. | Validate the finance destination before sending. |
| ADR-008 | Financial numeric type | Approved | Quote arithmetic requires decimal precision. | Use Decimal for financial calculations. | Preserve decimal values and defer display rounding. | Binary floating point or fixed integer scales. | Adapters must preserve numeric precision when decoding quotes. |
| ADR-009 | Aware timestamps | Approved | Quotes and jobs cross timezones. | Use timezone-aware timestamps. | Make age comparisons and reporting unambiguous. | Naive local times. | Normalize and validate timestamps at boundaries. |
| ADR-010 | Quality standards | Approved | CI already validates code quality. | Maintain Ruff, Black, strict mypy, pytest, and coverage standards. | Keep checks consistent. | Introduce a separate finance quality toolchain. | Finance code follows existing project quality configuration. |
| ADR-011 | Incremental delivery | Approved | The platform will grow beyond AI News. | Implement approved features incrementally. | Keep changes reviewable and verifiable. | Build the full platform upfront. | Later phases require explicit approval. |
| ADR-012 | Repository-based context | Approved | Future coding sessions need durable context. | Maintain requirements, decisions, module design, and status in the repository. | Make the checkout sufficient for handover. | Rely on chat histories. | Update affected records as implementation progresses. |
| ADR-013 | Initial commodity provider | Approved | Finance needs gold and silver quotes. Phase 1.3 verified the public endpoint contract. | Use unauthenticated Gold API live prices for XAU and XAG. | Both assets are available on a common documented basis without credentials. | Other commodity data APIs. | Provider timestamps reflect retrieval. Freshness and closure policy remain open. See the [verification report](modules/COMMODITY_MARKET_DATA_API.md). |
| ADR-014 | Quote basis | Approved | Ratio inputs must be comparable. | Use provider-reported USD spot prices per troy ounce. | Gold API documents this basis for both assets. | Local currency or another common unit. | Validate the returned currency and use the documented asset unit. Upstream venue and geographic coverage remain unverified. |
| ADR-015 | Reuse Telegram token | Proposed | Finance needs Telegram access. | Consider reusing the existing bot token. | Simplify operations. | Separate finance bot. | Verify group permissions and accept shared token lifecycle if approved. |
| ADR-016 | Finance destination setting | Approved | One global chat ID serves AI News today. | Require `PERSONAL_FINANCE_CHAT_ID` in Finance settings and use `CHAT_ID` only for optional collision detection. | Make finance routing explicit and avoid accidental delivery to the AI News destination. | Separate full bot configuration or another setting name. | Locally equivalent identifiers are rejected. Telegram destination verification and transport changes remain future work. |
| ADR-017 | Feature flags | Proposed | Future capabilities may need independent toggles. | Add configuration flags when a concrete need arises. | Keep operational control available. | Separate commands or always-enabled reports. | Extra configuration will need defaults and tests. |
| ADR-018 | Finance schedule | Proposed | The finance report needs its own schedule. | Consider 07:05 IST. | Keep finance delivery distinct from the news run. | Other slots or on-demand execution. | Confirm quote freshness expectations and server timezone before changing cron. |
| ADR-019 | Historical storage | Superseded by [ADR-037](#adr-037-personal-finance-daily-market-history) | Later analytics need persisted snapshots. | Evaluated SQLite for single-VM operation. | Low operational overhead. | Files or an external database. | ADR-037 records the approved design. |
| ADR-020 | Finance feature interface | Proposed | Several finance features may eventually share orchestration. | Consider a lightweight interface when multiple features justify it. | Extract proven common behavior. | Direct function calls or an upfront plugin system. | Defer abstraction until concrete use cases reveal the interface. |
| ADR-021 | Commodity foundation and model scope | Approved | Phase 1.1 combines package creation with commodity domain implementation for this iteration. | Use a standard-library-only domain with frozen, slotted dataclasses, a `StrEnum` for symbols, and a computed Decimal ratio property. | Keep quote validation and ratio calculation independent of configuration and infrastructure. | Land an empty skeleton first or implement a separate calculator. | Later adapters consume the model contract. Future implementation steps still require approval. |
| ADR-022 | Commodity quote provider contract | Approved | Finance calculations need interchangeable quote sources. | Use a synchronous structural protocol returning a validated quote for the requested symbol or raising `CommodityMarketDataError`. | Adapters can be substituted without changing domain models or calculation code. | Nominal inheritance, a provider registry, or a batch or asynchronous interface. | Implementations own runtime enforcement. |
| ADR-023 | Gold API adapter policy | Approved | Phase 1.4 authorizes the first implementation of the synchronous quote contract. | Use Requests with 10-second connect and read timeouts, exact Decimal decoding, `updatedAt` normalized to UTC, and `Gold API` as the source. | Preserve provider precision and provenance through existing dependencies. | A separate HTTP client or a new transport abstraction. | One request per call. Runtime failures surface through the existing market data error. Retry and freshness policies remain open. |
| ADR-024 | Commodities section formatting | Approved | Phase 1.5 needs reusable presentation for an existing ratio. | Use a pure plain-text function with `ROUND_HALF_UP` for two-decimal display, quote-specific provenance, and Asia/Kolkata display time. | Keep formatting deterministic and independent of providers, settings, and transport. | A formatter class or Telegram-specific markup. | Small positive values that would display as zero use a less-than marker. A composer and transport handling remain separate work. |
| ADR-025 | Gold–Silver Ratio retrieval service | Approved | Phase 1.6 connects commodity retrieval to the existing ratio model. | Inject the provider protocol and an aware UTC-default clock. Retrieve gold and then silver, then read the clock and construct the ratio. | Keep provider selection outside the feature and make order and timing testable. | Concrete adapter construction or concurrent retrieval. | Provider errors propagate unchanged and the model validates quote compatibility. Presentation, messaging, and freshness policy are separate work. |
| ADR-026 | Quote freshness assessment | Approved | Phase 1.7 needs a repeatable way to detect stale or incompatible provider timestamps. | Use an immutable standalone policy with explicit timedelta limits for quote age, skew, and future tolerance. Compare UTC instants against the ratio calculation timestamp and accept equality. | Keep time arithmetic exact, surface all issues, and leave enforcement to later orchestration. | Hardcoded defaults, a separate clock, or provider-specific closure rules. | No production thresholds or enforcement are approved. Delayed delivery may require a separate check. |
| ADR-027 | Typed ratio feature outcomes | Approved | Phase 1.8 integrates retrieval and freshness assessment at the feature boundary. | Inject the service and explicitly configured policy, then return frozen accepted or rejected results that validate their assessment state and retain both objects. Propagate retrieval and domain exceptions unchanged. | Preserve rejection evidence and give consumers a typed presentation boundary. | Returning formatted text, discarding rejected quotes, or treating retrieval failures as freshness issues. | Future callers must branch before formatting. Production thresholds and delivery-time policy remain open. |
| ADR-028 | Finance report composition | Approved | Phase 1.9 needs a daily report that can include commodity and future financial sections. | Keep a pure, generic composer with an explicit date and ordered immutable text sections. Commodity presentation renders accepted results through the existing formatter and rejected results as unavailable with reasons and provenance. | Keep feature-specific presentation outside the report layout and preserve other sections when a commodity result is rejected. | Commodity-specific composition or a generic feature framework. | Retrieval-failure handling and HTML escaping remain application and delivery responsibilities. |
| ADR-029 | Explicit Finance settings | Approved | Phase 1.10 needs configuration that runs independently of AI News. | Load from an injected mapping or the process environment. Use frozen settings, hide Telegram credentials and destination from repr, validate feature state and timeout, and construct the existing freshness policy from explicit integer seconds when enabled. | Avoid import-time configuration side effects and support isolated testing. | Reuse the AI News singleton or load dotenv inside the module. | Dotenv initialization belongs to the future entry point. Python callers can still use microsecond-level policy precision. No production freshness defaults are approved. |
| ADR-030 | Shared Telegram transport | Approved | Phase 1.11 separates reusable delivery from AI News settings. | Inject the token and require a destination on each send. Omit parse mode for plain text and retain HTML through the legacy wrapper. Require a 2xx response with Boolean `ok: true` and sanitize logging. | Support both domains while preserving the existing AI News caller contract. | An implicit default destination or a second infrastructure package. | Expected failures return `False`. Routing, chunking, and presentation stay with callers. Environment-derived Requests settings and redirects are disabled. |
| ADR-031 | Destination-bound Finance delivery | Approved | Phase 1.12 needs explicit Finance delivery alongside the existing AI News route. | Inject the shared transport and bind one explicit destination. Validate a single plain-text report against a local 4,000 UTF-16 code-unit cap and propagate the transport result. | Prevent per-report destination mistakes and leave application composition outside the adapter. | Per-send routing overrides or reusing the AI News HTML chunker. | Invalid reports fail locally. Section-aware splitting and deployment verification remain deferred. |
| ADR-032 | Personal Finance run orchestration | Approved | Phase 1.13 combines the Finance feature and delivery adapter into a single reporting workflow. | Inject the optional feature and delivery, use a caller-supplied date, and record independent run and quote-availability statuses. Handle only expected market data retrieval errors with a fixed unavailable section. | Preserve the difference between missing data and failed delivery without exposing provider errors. | Generic feature registries, broad exception handling, or internal dependency construction. | Disabled runs skip delivery. Unexpected errors propagate to the future entry point. No process exit codes are defined here. |


## ADR-033 ? Independent Personal Finance entry point

**Status:** Approved for Phase 1.14.

**Context:** Finance requires an executable composition root without importing AI News startup configuration or changing the established AI News command.

**Decision:** Add `python -m app.personal_finance_main`. During explicit execution, load only the repository-root `.env` without overriding process environment values, validate Finance settings before runtime dependency construction, assemble existing adapters, derive the report date using fixed IST (UTC+05:30), and translate run outcomes into exit codes 0, 1, 2, 3, or 4 as documented in the Personal Finance guide. Keep module import inert and catch unexpected ordinary exceptions only at the process boundary with sanitized logging.

**Rationale:** Independent startup, configuration, delivery, and failure handling preserve module isolation while reusing the completed application components. The fixed offset is deterministic and avoids host timezone and timezone-database dependence for IST.

**Alternatives considered:** Reuse `app.main` or `app.settings`; discover dotenv files in arbitrary parent directories; use the host local date; create a new composition framework; apply default freshness thresholds.

**Consequences:** Missing dotenv files are harmless when environment configuration is complete. Finance thresholds remain explicit. Exit code 3 identifies degraded data despite accepted delivery. Production credentials, destination access, scheduler behavior, and VM Python version still require verification.

## ADR-034: Quality CI and inactive deployment gate

**Status:** Approved in Phase 1.16.6B.

**Decision:** Use one workflow with static checks once and full Python 3.12/3.14 runtime tests using synthetic configuration and no production credentials. A future deployment job requires every quality job, a trusted push to `main`, and the exact event SHA, with stale targets rejected. The job remained disabled until the MVP rollout approvals. The current workflow enables deployment only for successful quality-gated pushes to `main`.

**Rationale:** Ensure a commit is tested before any future deployment and make this phase incapable of deploying.

**Consequences:** The local legacy deploy workflow is removed, but hosted GitHub state is unchanged until an approved push. Exact-SHA validation is not implemented by the VM script yet.

## ADR-035: Deployment operations target contracts

**Status:** Approved target architecture; release/deployment portions remain deferred.

**Decision:** Use versioned release directories, a stable active pointer, dependency environments matched to releases, external shared configuration/log/lock state, and one shared advisory lock. Candidate lock waits are 60 seconds for applications and 600 seconds for deployment. Runner-only statuses are 75 for lock contention and 78 for preflight failure; preserve Finance statuses 0 through 4. VM cron is the target production scheduler, with duplicate Actions delivery removed only through controlled migration. Do not automatically retry applications, especially Finance status 3.

**Rationale:** Improve rollback and prevent simultaneous application/deployment mutations while retaining the existing VM and modular monolith.

**Consequences:** Workflow-related decisions were implemented locally in Phase 1.16.6B. The shared runner lock and application runners were implemented locally in Phase 1.16.6C; release management, rollback, and scheduler migration remain deferred.

## ADR-036: Shared operational lock and application runners

**Status:** Approved and implemented locally in Phase 1.16.6C; Linux execution verification pending.

**Decision:** Keep `scripts/run.sh` as the AI News runner and add `scripts/run_personal_finance.sh`, both using a small shared Bash helper and one Linux exclusive `flock`. Resolve the application root from the runner path unless explicitly supplied. Use an external sibling state directory by default, named `operations.lock` for both applications, a 60-second acquisition wait, runner codes 75 (contention) and 78 (preflight failure), and preserve application exit codes. Append app output to separate logs and sanitized UTC lifecycle records to separate runner logs. Create new operational paths with `umask 077`; reject unsafe existing owned paths rather than changing permissions.

**Rationale:** The two scheduled applications and future deployment must not overlap, and callers need an explicit interpreter, stable working directory, independent log, and observable process result.

**Consequences:** Existing checkout and cron invocation remain supported. A future release deployment must keep `APP_ROOT`'s stable logical path or set one shared `APP_STATE_DIR`, `APP_LOG_DIR`, and release-specific `APP_PYTHON`. Direct Python execution bypasses the lock. Linux locking, signal, and file descriptor behavior still requires Ubuntu CI execution. Production adoption also requires checking existing log modes and state-path ownership; runners do not chmod existing files.

## Phase 1.15 integration review record

Phase 1.15 added no new runtime architecture decision. The cumulative Finance execution path and AI News regressions were verified with synthetic configuration, deterministic quote data, mocked HTTP, and blocked DNS/socket connections. The reviewed implementation remains the composition and boundary design recorded in ADR-026 through ADR-033.

The review retains the shared transport behavior recorded in ADR-030: `ok: true` is required after HTTP success, redirects and Requests environment overrides are disabled, and errors are sanitized. Whether production requires a proxy remains unverified. Full evidence and open activation decisions are recorded in [Personal Finance release readiness](modules/PERSONAL_FINANCE_RELEASE_READINESS.md).

### D.1 design status note

The detailed layout and lifecycle in [Release Layout and Lifecycle Contracts](deployment/RELEASE_LAYOUT_AND_LIFECYCLE.md) was accepted as the basis for local implementation in D.1; it does not approve a production root or production adoption. D.2 implements local exact-SHA source preparation using Git tree/blob reads and no-replace Linux directory publication. Its Linux runtime verification remains pending. No production mutation occurred. The concrete production root, account/permission model, bootstrap cutover, and cleanup procedure remain subject to later review.


## D.2-V.1A

D.2 review corrections retain the source-prepared schema v1 and Linux no-replace publication. Required Linux CI rejects skips using pytest JUnit results. This does not authorize deployment.


## D.2-V.1B

Require Git's no-lazy-fetch capability and deny all Git transports in exact-SHA source preparation. The subprocess wrapper sanitizes inherited Git overrides. Remote acquisition remains a separate deployment responsibility.


## D.3.1 design review

The [dependency environment contract](deployment/DEPENDENCY_ENVIRONMENT_DESIGN_AND_CONTRACT.md) elaborates ADR-035. Proposed implementation details, including schema v2 and the package install policy, await approval.


## D.3.2-V.1A writer supervision

Use a durably armed guard under the existing operations lock as the fail-closed fallback for dependency writers. Descriptor inheritance by itself is insufficient with explicit unlock, and writing a guard only after failure could leave the operation unprotected.

## ADR-037: Personal Finance daily market history

**Status:** Approved for V1.2 Checkpoint 1.

**Decision:** Persist validated daily observations in a standard-library SQLite file outside the Git checkout. Use exact Decimal text, a reusable instrument/provenance schema, IST report dates for scheduled snapshots, provider effective dates for published currency references, and explicit source links for derived INR prices and the Gold–Silver Ratio. Keep the first valid persisted observation per instrument/IST date canonical; make replays idempotent; never replace an accepted observation with stale or invalid input. Persist before Telegram delivery and degrade only the historical-storage status if the database is unavailable.

**Rationale:** Daily history is the minimum substrate for the requested analytics without a server database, ORM, new dependency, or change to AI News. External storage survives exact-checkout deployment and keeps operational observations out of Git.

**Alternatives considered:** JSON/CSV files, a database server, storing only rendered values, or making persistence a prerequisite for Telegram delivery.

**Consequences:** SQLite schema version 1 includes observation and input-association tables. The database defaults to the checkout's parent `.personal-finance-data/market_history.db` and can be overridden with `FINANCE_MARKET_HISTORY_PATH`; the POSIX directory/file modes are 0700/0600. Historical backfill and public-data storage/redistribution rights remain unresolved and are not approved by this decision. The conventional deploy path does not install dependencies and preserves external state. Matplotlib remains a later checkpoint and requires separate dependency/deployment review.

**Validation record:** Implementation `9aa58e25a300c15da75c322db1478fdf5cdccfd9` and test-only correction `0099b1190e5d9f6850e923bc8344fa93e4abab63` were accepted after Quality and Deployment Gate run 31 (`49778775127`) passed static quality and the Python 3.12/3.14 Linux regression jobs with zero skips. The correction made the POSIX test fixture establish secure parent permissions and added isolated coverage for rejecting an insecure parent; repository permission validation did not change. Checkpoint acceptance does not approve historical data rights, backfill, Matplotlib, or production rollout.
