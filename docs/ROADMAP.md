# Project roadmap

## Phase 0 — Project context initialization

Inspect the repository and working tree. Establish engineering instructions, architecture, requirements, the decision register, module guides, and a living status record. Run baseline checks in the existing environment and document results or blockers.

## Phase 1 — Personal Finance foundation and Gold–Silver Ratio

Phase 1.1 completed the package foundation and domain models in one approved iteration. The initial ratio calculation landed as a property of the ratio model. Subsequent steps require approval.

1. Complete in Phase 1.1. Create the Personal Finance and commodities packages.
2. Complete in Phase 1.1. Implement commodity symbols, quote and ratio models, and domain validation.
3. Complete in Phase 1.2. Define the synchronous commodity market data provider protocol and its failure contract. Verify both paths with an in-memory implementation.
4. Complete in Phases 1.3 and 1.4. Verify Gold API's contract and implement the approved synchronous XAU/XAG adapter. See the [verification report](modules/COMMODITY_MARKET_DATA_API.md).
5. Complete in Phase 1.1. Calculate the ratio with Decimal through the domain model property.
6. Complete in Phase 1.5. Implement and test the pure commodities section formatter for a validated Gold–Silver Ratio.
7. Complete in Phase 1.6. Orchestrate Gold–Silver Ratio retrieval through the injected provider and clock.
8. Complete in Phase 1.7. Add a standalone quote age, timestamp skew, and future tolerance policy with explicit limits. Production threshold values still require evidence and approval.
9. Complete in Phase 1.8. Coordinate retrieval and assessment using an injected policy and return typed accepted or rejected outcomes. Verify the presentation boundary offline.
10. Complete in Phase 1.9. Personal Finance Report Composer. Render accepted and rejected commodity outcomes and assemble ordered, generic sections using an explicit report date.
11. Complete. Create the second local Git checkpoint (`1ed5324`).
12. Complete in Phase 1.10. Add independent, explicitly loaded Personal Finance settings and configuration validation.
13. Complete in Phase 1.11 — Shared Telegram Transport. Separate transport from settings, preserve existing AI News calls, and verify explicit destinations and plain-text Finance compatibility offline.
14. Complete in Phase 1.12 — Multiple Telegram Destination Integration. Bind the Finance adapter to an explicit destination and verify both routes offline.
15. Complete. Git Checkpoint 3 (`a7bcbd0`).
16. Complete in Phase 1.13 — Personal Finance Application Service. Coordinate the injected feature, report preparation, expected retrieval failures, and delivery outcomes.
17. Complete in Phase 1.14 - Independent Personal Finance Application Entry Point. Load settings explicitly, assemble dependencies, and define the independent process boundary.
18. Complete in Phase 1.15. Integration and regression review of the Finance command, cross-component execution outcomes, AI News compatibility, security, and offline test safety. See the [release readiness review](modules/PERSONAL_FINANCE_RELEASE_READINESS.md).
19. Current milestone: Git Checkpoint 4 packages Phases 1.13 through 1.15. The checkpoint commit is recorded in Git history, not hardcoded in this document.
20. Phase 1.16 — Production Deployment Preparation. Phase 1.16.1 completed a read-only Oracle VM environment/runtime inventory; see [audit report](deployment/ORACLE_VM_ENVIRONMENT_AUDIT.md).
21. Complete: Phase 1.16.2 - Existing Deployment and Scheduler Audit. See [audit report](deployment/DEPLOYMENT_AND_SCHEDULER_AUDIT.md). GitHub workflow enablement remains unverified; push deployment is not quality-gated and updates the VM checkout in place.
22. Phase 1.16.3A - Initial Gold API assessment: complete; see the [assessment](deployment/GOLD_API_PRODUCTION_ASSESSMENT.md).
23. Phase 1.16.3B - Representative follow-up observations: pending weekday/session, closing, weekend, reopening, and 07:05 IST windows.
24. Phase 1.16.3C - Freshness threshold and redistribution decision review: pending follow-up evidence and provider clarification; production thresholds remain unapproved.
25. Phase 1.16.4 - Telegram destination verification: complete for read-only identity and posting-permission checks. Both destinations are distinct channels and the bot has `can_post_messages=true`; actual delivery remains unverified. See [verification report](deployment/TELEGRAM_DESTINATION_VERIFICATION.md).
26. Phase 1.16.5A - Secure existing production configuration: complete after explicit approval and metadata verification; root dotenv mode is now `0600`. Phase 1.16.5B - Configuration template and offline validation: complete. Phase 1.16.5C - Final production Finance configuration: pending separate approval and unresolved production decisions. See the [configuration readiness assessment](deployment/PERSONAL_FINANCE_CONFIGURATION_READINESS.md).
27. Phase 1.16.6A - Deployment architecture and operational contracts: complete. Phase 1.16.6B - Quality CI and deployment gating: complete locally; GitHub execution and hosted workflow state remain unverified. See [workflow review](deployment/QUALITY_CI_AND_DEPLOYMENT_GATING.md). Phase 1.16.6C - Shared operational locking and independent application runners: implemented locally; Linux tests await Ubuntu Actions execution. See [runner review](deployment/APPLICATION_RUNNERS_AND_OPERATIONAL_LOCKING.md). Phase 1.16.6D - Controlled Deployment and Recovery is next and requires approval. Phases 1.16.6E and 1.16.7 remain pending. Phase 1.16.5C final production configuration and Phase 1.16.3B/C provider follow-up remain pending. Phase 1.17 - Cron Scheduling and Production Verification remains pending explicit approval and resolved activation blockers; no Finance schedule is configured.

## Future planning

Phases 2–5 require explicit implementation approval.

| Phase | Scope |
| --- | --- |
| 2 — Historical financial data | Store commodity prices and ratios, compare with the previous day, calculate daily percentage change and seven- and thirty-day averages, monitor freshness, and prevent duplicate snapshots. |
| 3 — Financial market expansion | Add Indian and international equity indices, currency exchange rates, valuation indicators, fixed-income indicators, and configurable financial alerts. |
| 4 — Personal investment tracking | Add stock watchlists, portfolio snapshots, dividend tracking, REIT and InvIT distribution tracking, and investment performance analytics. |
| 5 — Financial intelligence | Add daily financial summaries, weekly market analysis, historical trends, optional AI commentary, and configurable personalized reports. |

## Phase 1.16.6C-V — Linux verification preparation

The Windows development host has no WSL or usable Bash/`flock`, so the 36 Linux runner tests remain unexecuted. A dedicated Ubuntu GitHub validation branch is the preferred route, but local quality triggers do not yet include the proposed branch, and hosted workflow inventory remains unverified. Static review found no confirmed runner defect; it did identify incomplete cleanup if subprocess test assertions fail. Harden the test process cleanup before publication.

The local quality workflow retains the literal-false deployment gate and synthetic, secret-free jobs. The local daily AI News schedule/manual workflow remains unchanged, while hosted workflow state cannot be inferred from the checkout. Phase 1.16.6C-V is preparation only; no remote inspection, staging, commit, push, workflow run, or production operation occurred. See [Linux Infrastructure Verification Plan](deployment/LINUX_INFRASTRUCTURE_VERIFICATION_PLAN.md).

**Next:** complete the approved local test-cleanup and validation-trigger adjustments, obtain separately authorized read-only hosted workflow review, then request explicit approval for a dedicated validation commit/branch and GitHub Actions execution. Phase 1.16.6D remains blocked pending these steps and successful Ubuntu verification. Existing production adoption prerequisites remain pending.

### Phase 1.16.6C-V — Pre-publication corrections and safety review

The runner-test subprocess cleanup is corrected locally, and the quality workflow now includes the exact validation branch plus Linux shell/capability checks. Test count remains 493 collected: 457 pass and 36 Linux-only cases skip on this Windows host. Linux execution remains pending.

Read-only hosted inspection confirmed the legacy deploy workflow is active but main-only, while AI Daily Digest is disabled due to inactivity. The proposed branch is absent. The hosted quality workflow currently has production-named secret references; the proposed validation commit's workflow replaces them with synthetic variables. Repository webhooks, Actions permissions, and branch protection details were not accessible, so publication is not fully cleared. Separate approval remains required for staging, commit, branch creation/publishing, and workflow execution. See [Linux infrastructure verification plan](../deployment/LINUX_INFRASTRUCTURE_VERIFICATION_PLAN.md).

### Phase 1.16.6C-V.3C and V.4: validation execution

The exact approved checkpoint was published to `validation/linux-runner-infrastructure`; remote `main` did not move. Its quality run, [47418524365](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/47418524365), failed. Python 3.12.16 and Python 3.14.10 each reported 491 passed, two failed, zero skipped from 493, including execution of all 36 Linux runner cases; the same two failed due to temporary-directory and synthetic-environment test setup assumptions. Coverage was 96% on both legs. Ruff and Black passed. Strict MyPy found four unused type-ignore comments in the runner tests (lines 123, 130, 141, 152). Deployment was skipped. No correction or rerun was made. Linux verification is not accepted; diagnose the failures and obtain approval before modifying or rerunning. Phase 1.16.6D remains pending.

### Phase 1.16.6C-V.5 - local correction status

The first Ubuntu run exposed two test setup assumptions and four stale MyPy ignores. The tests now handle an existing temporary parent and absent `AI_PROVIDER`; platform-specific process-group signaling is accessed through a checked test helper with no ignore comments. Local quality and regression checks pass, but Windows skips all 36 Linux runner cases. The follow-up commit and second validation run are pending; Phase 1.16.6D remains blocked until the Ubuntu matrix passes all 493 tests per runtime with zero skips and deployment skipped.
