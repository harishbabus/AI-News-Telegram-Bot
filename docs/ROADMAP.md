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

### Phase 1.16.6C-V.3C and V.4: validation execution (historical first run)

The exact approved checkpoint was published to `validation/linux-runner-infrastructure`; remote `main` did not move. Its quality run, [47418524365](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/47418524365), failed. Python 3.12.16 and Python 3.14.10 each reported 491 passed, two failed, zero skipped from 493, including execution of all 36 Linux runner cases; the same two failed due to temporary-directory and synthetic-environment test setup assumptions. Coverage was 96% on both legs. Ruff and Black passed. Strict MyPy found four unused type-ignore comments in the runner tests (lines 123, 130, 141, 152). Deployment was skipped. At that checkpoint Linux verification was not accepted; the subsequent correction and successful second run are recorded below.

### Phase 1.16.6C-V.5 - local correction status (before second-run evidence)

The first Ubuntu run exposed two test setup assumptions and four stale MyPy ignores. The tests now handle an existing temporary parent and absent `AI_PROVIDER`; platform-specific process-group signaling is accessed through a checked test helper with no ignore comments. Local quality and regression checks pass, but Windows skips all 36 Linux runner cases. At that checkpoint the follow-up run was pending; it has since passed as recorded under Phase 1.16.6C-V.6 below.

### Phase 1.16.6C-V.5 - follow-up CI status (before detailed evidence)

The approved follow-up commit was published to the existing validation branch. Run `47421701973` reports overall Success for the expected push; the static job is successful, two runtime jobs completed, and deployment was skipped. Per-runtime test totals, zero capability skips, coverage, and exact Python versions remain unavailable because job logs require sign-in and the public API was rate-limited. The owner later supplied detailed evidence, recorded under Phase 1.16.6C-V.6 below.

### Phase 1.16.6C-V.6 — Linux verification accepted

Owner-provided screenshots and detailed pytest logs for workflow 12/run 47421701973 (commit 972bed5d9e03daa2e42230dcebc977649610331d) were reviewed. Python 3.12.16 and 3.14.10 on GitHub-hosted Linux each passed 493 tests, including all 36 Linux runner tests, with zero failures or skips. Static quality, dependency installation, pip check, and capability preflight passed; deployment was skipped. Python statement coverage was 97% in each leg. Evidence was not independently retrieved through authenticated logs. Linux infrastructure verification is **PASS** for GitHub-hosted Ubuntu; Phase 1.16.6C is complete. Oracle VM runtime, deployment, and rollback remain unverified.

### Phase 1.16.6D sequence

- **D.1 — Release directory layout and lifecycle contracts:** accepted as the basis for local implementation. The production root and adoption procedure remain unapproved. See [Release Layout and Lifecycle Contracts](deployment/RELEASE_LAYOUT_AND_LIFECYCLE.md).
- **D.2 — Exact-SHA candidate preparation:** locally implemented but **not accepted**. V.1 review found a blocker in implicit nested-directory permissions that may reject the actual repository tree under a conventional umask. Linux publication/runtime integration verification is pending approved correction and test hardening. See [Exact-SHA Candidate Preparation](deployment/EXACT_SHA_CANDIDATE_PREPARATION.md) and [Exact-SHA Preparation Verification](deployment/EXACT_SHA_PREPARATION_VERIFICATION.md).
- **D.3 — Release-specific dependency environments:** pending.
- **D.4 — Shared configuration and candidate validation:** pending.
- **D.5 — Atomic release activation:** pending.
- **D.6 — Rollback and failure recovery:** pending.
- **D.7 — Deployment orchestration and workflow integration:** pending; deployment remains hard-disabled.
- **E — Complete infrastructure integration verification:** pending after D.2–D.7.

No production release path, configuration, runner, deployment script, workflow, cron, or VM state was changed in D.1 or D.2.


## D.2-V.1A

D.2-V.1A corrections are implemented locally. D.2-V.2 remains pending and requires the updated Linux matrix to pass all 542 tests per runtime with zero skips.


## D.2-V.1B

D.2-V.1B completed locally after V.2 stopped on the lazy-fetch finding. Resume checkpoint review with 546 expected tests and mandatory zero skips on both Linux runtimes. D.3 remains pending.


## D.2-V.4A

D.2-V.4A corrected the private-directory fixture and the shared permissions category expectation. The local corrective checkpoint and Linux revalidation require separate approval. D.3 remains pending.


## D.2-V.4A.1

V.4A.1 expands the corrective checkpoint Linux target to 556 passes per runtime with zero skips. D.3 remains pending.


## D.2 closure and D.3.1

D.2 accepted after corrective run 47623140886. D.3.1A resolves the proposed install policy, lifecycle schema, budgets and implementation sequence. D.3.2 eligibility and final-path venv creation await explicit approval of the [dependency environment contract](deployment/DEPENDENCY_ENVIRONMENT_DESIGN_AND_CONTRACT.md).

## D.3.2 local implementation

Candidate eligibility and scoped final-path venv creation are implemented locally. Verify the real Linux cases on both supported interpreters before acceptance. Controlled package installation remains D.3.3 work.


## D.3.2-V.1 review gate

Review and approve a scoped correction for writer and lock lifetime before the next Linux checkpoint or D.3.3. See the [implementation review](deployment/DEPENDENCY_PREPARATION_IMPLEMENTATION_REVIEW.md).


## D.3.2-V.1A writer supervision

D.3.2-V.1A is ready for corrective review. A separately approved Linux checkpoint must verify all 612 tests per runtime before accepting the writer and lock correction. D.3.3 remains gated.


## D.3.2-V.2 corrective review gate

Correct the shared runner guard condition under separate approval, then repeat checkpoint review. V.3 publication remains a separate approval.


## D.3.2-V.2A

The narrow shared runner guard fix passed isolated Bash behavior checks on Windows. Resume checkpoint review only after approval. Linux verification and D.3.3 remain pending.


## D.3.2-V.2 resumed checkpoint

The next step is D.3.2-V.3 controlled validation branch publication and Linux runtime verification, subject to separate approval. Each runtime must pass all 612 cases with zero failures and zero skips. D.3.3 remains blocked.


## D.3.2-V.3B

Review and approve a test-only V.3B checkpoint before a separate validation-branch push. The next Linux target is 621 passes with zero failures and zero skips per runtime. D.3.3 remains blocked.


## D.3.2-V.3C

V.3C is the local test-only checkpoint. Publication and Linux validation require separate approval. The target remains 621 passes per runtime, with zero failures and skips. D.3.3 remains blocked.


## D.3.2-V.3D / V.3E

Run 47633905984 exposed 15 Linux environment-tree validation failures and two test fault-injection interface defects. V.3E fixes the `rmtree` and `os.open` test wrappers only. The violating `.venv` entry is unknown, so production validation remains unchanged pending an approved sanitized diagnostic on Linux. Re-run both Python matrix legs with 621 passes, zero failures/skips and successful JUnit gates after that evidence and any separately approved correction. D.3.2 is not accepted; D.3.3 remains blocked.


## D.3.2-V.3E.1

The temporary opt-in Linux diagnostic records the real venv filesystem state before production validation and separately runs the corrected F3/F4 cases. The trigger is restricted to the validation branch and deployment is absent. A Linux run and any production correction require separate approval. Remove the temporary diagnostic artifacts after evidence review; D.3.2 remains unaccepted.

Final local rerun remained at 621 collected, 478 passed, 143 Linux-only skips, zero failures; Finance had 338 passes. The diagnostic plugin is inactive in normal test execution. Windows cannot resolve F2 or exercise the temporary workflow; Linux runtime evidence and final D.3.2 acceptance remain pending.


## D.3.2-V.3E.2A

The temporary diagnostic safe-read correction adds 12 safety cases (ten Linux-only, two portable) and a prerequisite workflow step before F2. Windows validation reports 480 passed and 153 Linux-only skipped of 633, with zero failures; the Linux full-suite target is 633 passes, zero failures/skips per runtime. Temporary diagnostic infrastructure must be removed after evidence review. F2 remains unresolved and D.3.2 is not accepted. Publication and hosted execution require separate approval.


## D.3.2-V.3E.2B

The temporary diagnostic now handles missing and non-regular `pyvenv.cfg` without uninitialized-field access and retains earlier filesystem findings. Two portable `_inspect_environment` cases were added. Windows validation: 635 collected, 482 passed, 153 Linux-only skips, zero failures; diagnostic module 4 passed/10 skipped; Finance 338 passed. Static checks and `pip check` passed. Linux diagnostic and safe-open tests, F2 resolution, F3/F4 verification, publication and D.3.2 acceptance remain pending separate approval.


## D.3.2-V.3F.1

Linux evidence confirms four owned mode-0777 activation scripts are rejected by Python 3.12 at the existing writable-bit check. The production child umask remains 0077; local venv source shows copied template modes can override it, but hosted template mode provenance is not directly observed. At the original V.3F.1 review, the Python 3.14 unapproved-symlink record was unavailable; it was recovered in V.3F.1A below. The original design normalized the four explicit activation leaves under the current attempt, shared lock and writer guard, using a verified file descriptor and removing only group/other write bits; it retained the strict validator. The original nine-test proposal was provisional. Preserve diagnostic findings and remove the three temporary diagnostic artifacts with the permanent correction checkpoint. F2 remains unresolved, D.3.2 remains unaccepted, and D.3.3 remains blocked.


## D.3.2-V.3F.1A

The recovered Python 3.14 record identifies the exact intentional alias `bin/\U0001d70bthon` (U+1D70B) rejected at the symlink allowlist branch; the resolved target remains unknown. Local Python 3.14.5 POSIX venv source conditionally creates it on 3.14/UTF-8 under `bin`. Proposed exact-name/runtime-gated allowance retains selected-base and internal-fingerprint checks and rejects all unrelated external targets. Normalize only the four observed activation scripts with descriptor-based `mode & ~0o022`, requiring owned regular single-link files and preserving compliant modes. The revised permanent test proposal is 20 cases and 641 total tests. F2 remains unresolved; D.3.2 and D.3.3 remain blocked pending implementation approval and Linux verification.


## D.3.2-V.3F.2

Implemented the narrow activation-script permission normalization under the live attempt, lock and writer guard, with descriptor identity, ownership, regular-file and single-link checks. The exact mode transform removes only group/other write. Added exact U+1D70B Python 3.14/UTF-8 alias eligibility from the selected interpreter probe while preserving existing destination and fingerprint validation. Twenty permanent cases were added (four portable; 16 Linux-only); permanent inventory is 641, or 655 with the unchanged 14 temporary diagnostics. Windows suite: 486 passed, 169 skipped, zero failures; Linux behavior remains unverified. Remove the temporary diagnostic helper, safety tests and workflow in D.3.2-V.3G. F2 and D.3.2 remain pending full Linux verification; D.3.3 remains blocked.
# D.3.2-V.3G next gate

The local corrective checkpoint removes the temporary diagnostic helper, tests, and workflow while preserving the 641-case permanent regression inventory and historical evidence. Next proposed activity: D.3.2-V.3H controlled publication of the reviewed corrective checkpoint and final Linux verification. Target each runtime (Python 3.12 and 3.14): 641 passed, zero failures, zero skips; static quality, dependency consistency, Linux/Git capabilities, and both JUnit zero-skip gates must pass. The production deployment job must remain skipped. These outcomes are pending; D.3.2 and D.3.3 remain blocked pending evidence review and approval.
# D.3.2-V.3H.1 next gate

The F5 test fixture now supplies the owner-only `bin` directory required by production activation normalization and still omits the interpreter. The expected missing-interpreter error remains unchanged. Next: complete local validation and review the unstaged test/documentation changes, then obtain separate approval for a test-correction checkpoint and controlled Linux publication. No commit, publication, rerun, D.3.2 acceptance, or D.3.3 work is authorized in this phase.
V.3H.1 local validation is complete for the test-only fixture correction. Windows results: 641 collected, 482 passed, 159 Linux-only skips, zero failures; the missing-Python case itself was skipped. Next gate is a separately authorized test-correction checkpoint and controlled Linux publication, then review both runtime results and JUnit zero-skip evidence. D.3.2 acceptance remains pending; D.3.3 remains blocked.
# D.3.2 closure and next phase

D.3.2 is **ACCEPTED — Linux verified** for the reviewed dependency-environment scope. The owner-reviewed exact-SHA Linux matrix passed 641/641 tests on Python 3.12.16 and Python 3.14.10, with zero failures, skips, or deselections; static quality and JUnit zero-skip validation passed, and production deployment was skipped. See the deployment implementation review and Linux verification plan for workflow identifiers, coverage, warnings, and deferred requirements.

Next proposed phase: **D.3.3 — Controlled Dependency Installation**, ready for separately authorized implementation. This acceptance does not establish production deployment readiness and does not authorize implementation by itself.
## D.3.3.1 design outcome

D.3.2 is accepted. D.3.3.1 documented the runtime dependency inventory, reproducibility limits, supervised pip invocation contract, resource/network controls, source-build exception design, and recovery matrix. D.3.3.2's fixed offline installer foundation is implemented locally and remains hard-disabled before pip because no approved artifact source exists. Do not enable package installation until the aggregate deadline, artifact identity/provenance, source-resolution policy, and egress controls are reviewed and verified. D.3.3 is not implemented or accepted.

## D.3.3.2 local implementation status

The fixed offline installer foundation, bounded committed runtime-manifest reads, and targeted manifest/signal regressions are implemented locally. Eighteen permanent cases were added (15 portable, three Linux-only), bringing the inventory to 697; Windows validation collected 697 (518 passed, 179 skipped, zero failed). The production path still fails closed because no approved offline wheelhouse exists; synthetic tests do not install packages. I1 aggregate attempt deadline remains **OPEN — mandatory before artifact-source activation or real installation**. Linux verification, source artifact provenance, egress enforcement, and the `sgmllib3k` exception remain open. Next gate: D.3.3.2-C-R narrow corrective implementation review, followed by separately authorized controlled Linux verification. Do not implement the source-build exception or enable package installation under this checkpoint.

### D.3.3.2-C-R.1 — replacement regression

At the C-R checkpoint, the Linux-only manifest-replacement regression was corrected to assert `candidate_source_mismatch`, produced by materialized-source verification before installer launch. Production behavior was unchanged. Linux execution was then pending; that historical state is superseded by V.4 below. Keep the artifact resolver fail-closed and I1 open.

### D.3.3.2-V.3C — F6 pending-signal regression

Both Linux jobs in run 47749666582 (attempt 1; checkpoint `4d2d6757b99f3c5b756ea864d9a23aadb078ed86`) failed the same node, each with 697 collected, 696 passed, one failed and zero skipped. The test now checks both the installer preflight's `dependency_attempt_interrupted` rejection and the enclosing context's propagation of the latched interruption. A body-completion marker protects the inner assertions; teardown checks cover restored SIGINT/SIGTERM handlers, removal of the guard, environment and scratch workspace, and unchanged schema v1 metadata. This is test-only. The pending Linux status recorded at this phase is superseded by the V.4 evidence below.

Next gate: locally validate the correction, then separately authorize a checkpoint and controlled Linux matrix on Python 3.12 and 3.14. Require all 697 tests to pass with zero failures/skips/deselections, successful JUnit zero-skip validation, static quality success, and production deployment skipped. I1 remains **OPEN — mandatory before artifact-source activation or real installation**. Keep the candidate installer fail-closed; D.3.3.2 is not Linux accepted.

V.3C local Windows checks passed: 697 collected, 518 passed, 179 Linux-only skipped, zero failed; the corrected node itself was skipped. Ruff, Black, strict MyPy, pip check and Python 3.12 grammar validation passed. At that phase, F6 awaited Linux verification; this historical state is superseded by V.4 below. The next-gate recommendation recorded at that time was D.3.3.2-V.3D local corrective checkpoint review. I1 remains open and the artifact resolver disabled.

### D.3.3.2-V.4 — Formal scoped acceptance

**D.3.3.2 is ACCEPTED / Linux verified** only as the fail-closed dependency-installer foundation at checkpoint `1189fe283ff8025120044238a4a3605aa1048359`, Quality and Deployment Gate run 47759134317. Python 3.12.16 and 3.14.10 each passed all 697 tests with zero failures/skips/deselections; the configured JUnit zero-skip gates and static checks passed. Production deployment was skipped. Detailed runtime and coverage evidence is in `DEPENDENCY_PREPARATION_IMPLEMENTATION_REVIEW.md` and `LINUX_INFRASTRUCTURE_VERIFICATION_PLAN.md`. Historical failed run 47749666582 remains preserved.

F6, C-R1, I2, I4A–I4D are closed / Linux verified; I3 is closed. V.3E, V.3F, and V.4 are complete. **I1 remains OPEN — mandatory before artifact-source activation or real installation.** The artifact resolver remains hard-disabled; D.3.3 is incomplete, and no operational installation or production readiness is accepted.

Next proposed gate: separately authorize **D.3.3.3 — Controlled sgmllib3k Source-Build Exception design and provenance review** before implementation. Do not use that review to approve or activate a runtime artifact source.

### D.3.3.3.1 — Design and provenance review

Design-only investigation is complete in `docs/deployment/CONTROLLED_SOURCE_BUILD_EXCEPTION_DESIGN.md`. PyPI identifies `sgmllib3k==1.0.0` as an sdist-only release with no published provenance; the exact source archive, build requirements, output wheel, and cross-runtime compatibility remain unverified. The proposed approach is a separately controlled external Linux wheel build, then audited wheel-only offline installation, subject to separate approvals. No artifact is approved, and the production resolver remains hard-disabled. I1 remains **OPEN / mandatory before artifact-source activation or real installation**.

Next proposed gate: separately authorize **D.3.3.3.2 — Controlled Artifact Acquisition and Identity Verification** to acquire the exact official source artifact and inspect its archive/build configuration without executing package code. This does not authorize building a wheel or enabling the candidate installer.

Subsequent planned phases remain:

1. D.3.3.4 — Aggregate Deadline and Recovery.
2. D.3.3.5 — Complete Offline Installation Regression.
3. D.3.3-V — Final Installation Acceptance.
4. D.3.4 — Dependency Integrity Verification.
5. D.3.5 — Persistent Metadata Transition.
6. D.4 — Shared Configuration Validation.
7. D.5 — Atomic Release Activation.
8. D.6 — Rollback and Failure Recovery.
9. D.7 — Deployment Orchestration.
10. E — Offline Integration Verification.
11. 1.16.7 — Deployment and Rollback Readiness.

Real candidate installation stays blocked until all mandatory prerequisites, including I1, are implemented and verified.

### D.3.3.3.1A - Feedparser upgrade feasibility review

Official release metadata identifies Feedparser 6.0.14 plus `feedparser-sgmllib==2.1.0` as a promising candidate for eliminating the `sgmllib3k` source-build requirement in the affected dependency subgraph. This is metadata-based feasibility only; no artifact, resolver, parser compatibility, full closure, or operational readiness has been verified. Keep the D.3.3.3.2 through D.3.3.3.5 controlled source-build path as fallback. The next proposed gate is **D.3.3.3.1B - Real Parser Integration Regression Baseline** against the current installed versions, followed by D.3.3.3.1C strategy selection. This supersedes the earlier proposal to advance directly to D.3.3.3.2; do not begin source acquisition until the baseline and strategy decision are complete. Details and official metadata are in [the feasibility review](deployment/FEEDPARSER_DEPENDENCY_UPGRADE_FEASIBILITY.md).

I1 remains **OPEN - mandatory before artifact-source activation or real candidate installation**. No dependency upgrade, artifact acquisition, source build, or candidate installation is authorized by the feasibility result.

## Project scope realignment — Personal Finance MVP delivery

The immediate objective is automated delivery of the Gold–Silver Ratio report through the existing Oracle VM while preserving AI News. Prefer the current validation branch and its tested implementation. Retain advanced deployment and dependency infrastructure without activating it.

**Stage 1 — Minimum readiness adjustments (locally implemented; Linux tests pending).** Use exact-commit conventional deployment with the existing venv and shared operations lock; reject dirty checkouts and runtime manifest changes; record/restore the previous revision; remove the GitHub Actions production digest workflow from the active branch; keep quality CI and automatic deployment disabled; document proposed Finance configuration and a manual runbook. Do not modify VM configuration or cron.

**Stage 2 — Consolidated checkpoint and hosted Linux verification (complete).** The accumulated work is integrated at `1de1e8fe9e7c351403b0e3e8738907da52e00eb4`; hosted Python 3.12 and 3.14 regressions and the main quality workflow passed. The legacy deployment and daily digest workflows are absent from the active production path; automatic deployment remains inactive.

**Stage 3 — Production configuration and controlled deployment (complete).** The exact tested commit is deployed on the existing VM. Approved Finance configuration was applied securely, the existing venv was reused without package installation, and the previous revision/configuration backups remain available for rollback. The one-time verified-script bootstrap and production log-permission correction are documented in the runbook.

**Stage 4 — First live Finance report (complete).** One operator-authorized live run completed successfully; Telegram API acceptance and actual receipt were confirmed. Gold API redistribution permission was not established and remains an outstanding consideration for ongoing automated distribution. Do not automatically retry an ambiguous send or exit code 3.

**Stage 5 — Cron scheduling (active; natural-run verification pending).** After confirmed live delivery, one Finance VM cron entry was installed at `35 1 * * *` (01:35 UTC / 07:05 IST); AI News remains at `30 0 * * *` (00:30 UTC / 06:00 IST). A private pre-change crontab backup is held outside the repository. The next expected runs are 2026-12-08 00:30 UTC / 06:00 IST and 01:35 UTC / 07:05 IST, respectively. Verify each natural execution and its application log; do not manually execute either application for this check. Roll back scheduling by restoring the backup or removing only the Finance line.

Proposed initial Finance configuration for owner approval is `PERSONAL_FINANCE_CHAT_ID=<verified finance destination>`, `FINANCE_GOLD_SILVER_RATIO_ENABLED=true`, timeout `10`, maximum quote age `90`, maximum timestamp skew `45`, and future tolerance `5` seconds. The three freshness limits are provisional operating choices, not Gold API guarantees; stale quotes retain the existing unavailable-report behavior. Reuse `BOT_TOKEN` and add no AI-provider credential for Finance.

The new [MVP deployment runbook](deployment/PERSONAL_FINANCE_MVP_DEPLOYMENT_RUNBOOK.md) covers exact-revision deploy, no-send validation, rollback, live execution, and delayed cron enablement. The deploy integration tests require Linux Bash and `flock`; local Windows validation cannot execute them, so include them in the next consolidated hosted run.

The Finance feature is deployed and enabled; the first live report was received by the operator and Finance cron is active. First naturally scheduled execution evidence remains pending. Gold API redistribution permission remains unconfirmed and requires follow-up for ongoing distribution; no provider permission is claimed. Oracle VM cron is the production scheduler; automatic GitHub Actions deployment remains inactive. The custom candidate installer remains fail-closed. I1 remains **OPEN and mandatory before custom artifact-source activation or real custom candidate installation**, but does not block this conventional path, which does not invoke it.

These stages supersede the prior proposal to continue immediately into source-build or Feedparser migration implementation for MVP delivery. Those designs and the source-build fallback remain preserved for later need; they are not started or accepted by this roadmap update.

### D.3.3.3.1B - real parser baseline complete locally

The current installed Feedparser 6.0.12 / sgmllib3k 1.0.0 baseline now has 17 portable real-parser and fetcher integration cases, using two synthetic local RSS/Atom fixtures. Windows CPython 3.14.5: 714 full-suite cases, 535 passed, 179 existing platform skips, zero failures; the new cases all pass. This establishes only local baseline behavior, not Linux/Python 3.12 runtime compatibility or candidate compatibility. The source-build fallback remains available and no candidate dependency is approved. See [the baseline report](deployment/FEEDPARSER_INTEGRATION_REGRESSION_BASELINE.md).

Next proposed gate: separately review D.3.3.3.1B, then authorize **D.3.3.3.1C - Dependency Strategy Decision**. Do not begin candidate acquisition or migration before that decision. I1 remains **OPEN - mandatory before artifact-source activation or real candidate installation**; the installer remains fail-closed.

## V1.2 — historical market tracking and graphical reports

**Accepted baseline:** Checkpoint 1 implementation `9aa58e25a300c15da75c322db1478fdf5cdccfd9`; test-only correction `0099b1190e5d9f6850e923bc8344fa93e4abab63`. Quality and Deployment Gate run 31 (`49778775127`) passed static quality and both Linux regression jobs on Python 3.12 and 3.14 with zero failures and zero skips. The test correction made the parent-permission fixture deterministic and added POSIX permission rejection coverage; production implementation and security validation were unchanged. This is validation-branch acceptance only; main and production were not changed.

**Checkpoint 1 — persistent daily history (complete and accepted).** Stdlib SQLite schema v1 stores validated scheduled gold/silver USD snapshots, derived gold INR/10 g and silver INR/kg, Gold–Silver Ratio, and independently available USD/INR and EUR/INR references. It preserves exact Decimal values, effective/collection/provider dates, source/type/quality metadata, and links derived observations to source observations. The database is external to the checkout at the default sibling `.personal-finance-data/market_history.db`, configurable by `FINANCE_MARKET_HISTORY_PATH`, with POSIX 0700/0600 permissions. First valid scheduled observation per instrument/IST day is canonical and repeatable runs are idempotent; invalid/stale values cannot replace accepted rows. Storage failure does not block current-price reporting. No runtime dependency changed.

**Checkpoint 2 — eligible backfill and historical analytics (not started).** First establish applicable Gold API historical access, storage, derived-data, and redistribution rights; review Frankfurter contributor terms as well. Backfill, if permitted, is a separate explicitly invoked, bounded, resumable, rate-limit-aware operation, never part of daily runs. Never fabricate data or silently combine historical closes with scheduled snapshots. Historical INR requires compatible historical FX no later than the price observation. Calculate previous-day values/changes; 1D, 7D, 30D and 90D returns; observed highs/lows by period; 7-day and 30-day moving averages; gold-versus-silver relative performance; ratio history; USD/INR and EUR/INR histories; historical USD and INR commodity performance and the difference between those returns. Use calendar targets with documented bounded weekend/holiday fallback, report actual comparison dates and coverage, label partial averages, and distinguish observed daily ranges from intraday highs/lows. If rights or eligible data are unavailable, continue daily collection and let analytics history accumulate.

**Checkpoint 3 — graphical dashboards and Telegram media (not started).** Use Matplotlib with a headless PNG backend and mobile-readable dark styling; do not rely on color alone for return direction. Render actual stored data only, up to 90 available days, without interpolation, and show units, source, report date, and actual coverage. Dashboard 1: separate gold and silver historical prices, current prices and 30-day observed range, plus grouped gold/silver USD and INR returns for 1D/7D/30D/90D. Dashboard 2: ratio history, sufficient-history 7/30-day averages, current ratio, 30-day range, and period changes. Dashboard 3: USD/INR and EUR/INR history, effective dates/sources, 30-day ranges and period movements. Send compact current-price/previous-day/change text first, then available charts as a Telegram media group (one photo if only one). If history is insufficient, send text and say history is accumulating. Rendering and image-delivery failure must not suppress valid text; partial delivery is not full success and no automatic retry may duplicate a report. Matplotlib is approved in principle only: validate Python 3.12/3.14 Linux wheels and Oracle VM resource, font, and rendering requirements. The conventional deploy script rejects runtime-manifest changes, so separately approve a safe conventional dependency/deployment procedure before changing dependencies. Do not reactivate the deferred custom installer.

**Checkpoint 4 — integrated validation and deployment readiness (not started).** Test persistence, backfill eligibility, analytics/fallback rules, synthetic chart rendering/resource cleanup, Telegram media-group construction, and independent partial failures offline. Run consolidated quality and Linux Python 3.12/3.14 verification with zero skips before separate deployment authorization. Include SQLite backup/restore procedures and verify external data survives deployments. AI News functionality and its existing cron remain unchanged; Finance stays at 07:05 IST. No production deployment or schedule change is authorized by this roadmap.

**Outstanding gates:** Gold API historical and ongoing redistribution terms remain unresolved; Frankfurter's data rights depend on contributing institutions, so blanket storage/redistribution permission is not established. Do not claim either provider has approved historical retention or report redistribution. Zerodha, Kite, SBI PPF, personal portfolio data, paid APIs, trading, and unnecessary infrastructure remain deferred. See [V1.2 requirements](REQUIREMENTS.md#v12--historical-public-market-monitoring), [architecture](ARCHITECTURE.md#personal-finance-historical-market-architecture-v12), [ADR-037](DECISIONS.md#adr-037-personal-finance-daily-market-history), and the [Personal Finance module guide](modules/PERSONAL_FINANCE.md).
