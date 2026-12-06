# Deployment infrastructure and operational contracts

**Phase:** 1.16.6A — design only
**Review date:** 2026-12-05
**Status:** proposal; no workflow, script, application, scheduler, or production changes have been made.

## 1. Executive summary

Retain the current modular monolith and Oracle VM. The current push-to-main deployment is independent of quality CI and hard-resets the live checkout to `origin/main` before installing into the active virtual environment. It is neither commit-pinned nor recoverable as an atomic release.

Recommended target: one quality workflow validates both Python 3.12 and 3.14; only a trusted push to `main` can reach a deployment job in that same workflow, after every required quality job succeeds. The deploy job passes that event's exact `github.sha`. On the VM, validate the SHA, serialize deployment, prepare a versioned release, and switch one stable active pointer while holding a stable advisory lock. Keep configuration, logs, and lock files outside release directories. Reuse the existing venv while dependency manifests remain identical; prepare a separate candidate environment only when they change. Choose one production scheduler, with the VM cron as the proposed authority and GitHub Actions retained for quality and deployment.

These are recommendations for review. There is no approval in this phase to implement them or to activate Personal Finance.

## 2. Confirmed current architecture

The repository defines three workflows:

| Workflow | Local definition | Current behavior |
| --- | --- | --- |
| `Code Quality` | `.github/workflows/quality.yml` | Push to `main`/`develop` and pull requests. One Ubuntu job on Python 3.14 installs both requirement files, runs Ruff, Black check, strict MyPy, then pytest with coverage. It currently receives AI News secrets in its test step. |
| `Deploy to Oracle VM` | `.github/workflows/deploy.yml` | Push to `main`; a separate job invokes `appleboy/ssh-action@v1.2.0` using secret names `VM_HOST`, `VM_USER`, and `VM_SSH_KEY`, then runs `scripts/deploy.sh`. No quality dependency is declared. |
| `AI Daily Digest` | `.github/workflows/daily.yml` | UTC schedule `30 0 * * *` and manual dispatch. Hosted Ubuntu, Python 3.12, requirements install, then `python3 -m app.main` with AI News secret names. |

The local workflow definitions do not prove that the workflows are enabled on GitHub, that branch protection is active, or that any particular run succeeded. Those GitHub-side facts remain unverified. The quality workflow upgrades pip without pinning its version; the VM deployment uses its existing pip. The declared requirements pin direct packages, but the repository has no fully resolved/hash-pinned transitive dependency lock.

`scripts/deploy.sh` uses `set -e`, fetches `origin`, resets the deployed checkout hard to `origin/main`, activates the existing `.venv`, and installs runtime requirements. A reset can discard tracked VM changes; a pip failure happens after the live code has already changed. There is no target-SHA argument, candidate validation, rollback, lock, deployment concurrency policy, or post-activation health check. The ignored root `.env` is not touched by the shown script.

`scripts/run.sh` appends stdout/stderr to `logs/cron.log`, changes to the repository, activates `.venv`, and runs `python3 -m app.main`. `set -e` propagates a direct Python nonzero status but skips the finish marker on failure. It has no lock or explicit exit-status record. The VM cron definition is `30 0 * * *` (06:00 IST); GitHub Actions defines the same schedule and also supports manual dispatch. Both can run AI News if enabled. No Finance cron is configured. The existing cron log was not found to have configured rotation. Deployment and cron run as the same account.

AI News remains `python -m app.main`; it imports `app.settings`, which loads dotenv and validates AI configuration at import. Its main function catches ordinary exceptions and logs them without re-raising. The AI News caller does not use the Telegram sender Boolean to set a failing process status; email failure is logged. These are existing application contracts and operational limitations, not targets for this deployment design to refactor.

Finance is `python -m app.personal_finance_main`. It loads only the repository-root `.env` during explicit execution, preserves process-environment precedence, and returns 0/1/2/3/4 for success/skipped, failed delivery, configuration error, degraded delivery, and unexpected ordinary failure. It does not require AI News credentials. Exit code 3 can mean an unavailable-data report was already accepted by Telegram; it must not prompt an automatic rerun.

The root dotenv permission is currently `0600` after the separately approved Phase 1.16.5 correction. The file itself and its contents must remain outside release artifacts. The existing deployment and scheduler audits are historical evidence; see [deployment and scheduler audit](DEPLOYMENT_AND_SCHEDULER_AUDIT.md) and [configuration readiness](PERSONAL_FINANCE_CONFIGURATION_READINESS.md).

## 3. Confirmed weaknesses and design constraints

Confirmed weaknesses are the ungated deploy workflow, moving `origin/main` target, in-place reset, shared mutable venv, no deployment/application lock, no tested rollback, append-only unrotated application log, and duplicate-capable AI News scheduling definitions. Workflow enablement/history, branch protection, and observed application durations are not verified.

Constraints: retain the VM and modular monolith; no containers, database, new VM, paid service, new dependency, production threshold, Finance schedule, or application behavior change is proposed. The VM has two CPUs, 952 MiB RAM, no swap, and ample disk in the previous inventory. Disk capacity does not establish that concurrent dependency installation is safe in memory.

## 4. Quality CI design

The project declares exact runtime pins in `requirements.txt` and dev-tool pins in `requirements-dev.txt`. Existing package inventory and `pip check` passed on production Python 3.12.3; local full validation has been on 3.14.5. The existing quality workflow tests only on 3.14. The daily workflow runs AI News on 3.12, but this is not the complete suite or Finance runtime validation. No `requires-python` metadata is declared in `pyproject.toml`. No pinned dependency incompatibility with either version was established from the available metadata; verify by actually installing/testing both matrix legs in CI before claiming compatibility.

Recommended jobs:

1. A `checks` job installs the pinned dev and runtime requirements once on one matrix leg (or a dedicated tool job), then runs Ruff, Black check, and MyPy once. These tools validate the same source; repeating them for both runtimes adds cost without meaningful runtime coverage.
2. A `tests` matrix runs the full regression suite on Python 3.12 and 3.14. Use deterministic synthetic configuration, not GitHub secrets. Remove secret injection from test execution only after confirming tests already use fixtures/monkeypatches and can collect without the AI News settings import-time requirements.
3. Run coverage on one designated matrix leg (recommend 3.14 initially) and preserve the current coverage report. No `fail_under` threshold was found in the inspected repository configuration; do not invent a percentage gate without approval. Keep the 3.12 leg focused on full pass/fail regression so coverage files do not race or duplicate reports.
4. Apply network isolation appropriate to GitHub-hosted runners where feasible: tests must mock all HTTP boundaries and must not require public API access. A test-level socket/DNS guard is evidence for the test process; a hosted-runner firewall is a separate control and should not be claimed unless configured.

The inspected `tests/conftest.py` supplies data/provider fixtures but no suite-wide DNS/socket block. Keep external endpoints mocked and add/retain explicit offline guards for integration subprocesses; do not represent a hosted-runner firewall as present unless configured. One Python matrix doubles test execution and package installation. Cache pinned wheels where policy allows, but do not cache credentials or mutable virtual environments. Start with full tests on both versions because 3.12 is the production runtime; revisit cost only from measured CI duration.

## 5. Quality-gating options

| Option | Advantages | Risks / conditions | Assessment |
| --- | --- | --- | --- |
| One workflow: quality jobs plus deploy job with `needs` | Same run and commit; explicit dependencies; secrets can be limited to the deploy job; easiest to reason about. | Must restrict deployment job to trusted `push` on `main`; never expose deploy secrets to pull-request jobs. Matrix failures must all block deploy. Concurrency policy still required. | **Recommended simplest option.** |
| Separate quality workflow plus `workflow_run` deployment | Separates responsibilities and can observe a completed check workflow. | `workflow_run` is privileged and may run in a context with secrets. Must verify upstream workflow identity, branch, conclusion, head SHA, and trusted event; never checkout/run untrusted PR artifacts/code with deployment secrets. Artifact substitution and confused-deputy risks add complexity. | Not recommended for this repository's first gate. |
| Manual deployment workflow receiving a validated commit | Human-controlled deployment timing; useful for explicit production approval. | User-supplied SHA is not proof of validation. Must query/verify a successful trusted quality run for that exact SHA, enforce `main` ancestry, reject expressions, and manage ordering. Environment approvals are not known to be enabled. | Possible later as an additional approval layer; not a substitute for validation evidence. |

Recommend a single workflow with `deploy.needs` on every lint/type/test job and a condition requiring a trusted `push` event on `refs/heads/main`. Give ordinary jobs minimal read-only repository permissions and expose deployment secrets only to that gated job; pull-request jobs receive no deployment credentials. No assumption is made that branch protection or GitHub Environment approval exists. Add or verify those controls separately before treating the gate as enforced against direct pushes.

## 6. Exact validated commit deployment

The trusted push workflow's `github.sha` is the only automatic target source. Do not read `origin/main` as the deploy target after CI, and do not accept arbitrary shell text from a dispatch input. If a manual deploy interface is later approved, it must accept only a fixed-length hexadecimal commit ID, prove a successful trusted quality run for that exact commit, prove it belongs to the allowed `main` history, and require an explicit operator approval.

At the runner boundary, validate the SHA shape before sending it to SSH. At the VM, validate again as a commit object (e.g. `git cat-file -e "$sha^{commit}"` after a controlled fetch), validate ancestry/allowed ref, and pass it as a quoted argument rather than interpolated shell source. Fetching the exact commit or a trusted `main` ref may be needed to make the object available; never silently substitute the latest ref if the SHA is absent. Fetch is a proposed future deployment action, not performed in this phase.

Record target SHA, previous active SHA, UTC start/end, validation result, activation result, and rollback result in sanitized deployment logs. Reject an automatic target older than the active version unless it uses a separately approved rollback path. Duplicate requests for the already-active SHA should become an idempotent no-op after validation. Serialize deployments, and do not assume GitHub concurrency guarantees FIFO ordering. Keep a known-good prior release and its compatible dependency environment until the rollback window is approved and passed.

## 7. Deployment strategy comparison

| Strategy | Disk / memory | Dependencies and config | Atomicity / recovery | Complexity and fit |
| --- | --- | --- | --- | --- |
| A. Improved in-place | Lowest disk. Same small VM; dependency install can compete for limited RAM with an app. | Reuses current checkout and venv. Root dotenv naturally remains in place. | Can record old SHA and reset back, but checkout and venv mutate independently. Failure between steps can mismatch code/dependencies; not atomic. | Lowest complexity, but recovery remains weaker. Acceptable only as an interim improvement with strong lock and tested restore. |
| B. Versioned release directories | Extra source tree and optionally candidate venv per retained version; disk inventory has ample headroom, but measure actual candidate size. Candidate pip install may create memory pressure. | Keep `.env`, logs, and lock in stable shared paths. Finance currently resolves dotenv relative to its real module path, so each release needs a controlled `.env` symlink to the stable root file or an explicitly approved code/config-path change. Do not copy secrets into releases. | Candidate validation precedes active symlink switch. Same-filesystem symlink replacement can be atomic; verify filesystem and switch procedure. Previous release remains directly recoverable. | **Recommended**, with bounded retention and stable runner/config/log paths. More work than in-place but meaningful rollback without new services. |
| C. Git worktrees | Similar source disk to B, with shared Git object database; venv still adds the main duplication cost. | Same external config/venv/log requirements as B. Worktree metadata and cleanup require care. | Separate checkout can be validated before switching an active pointer; prior worktree is available for rollback. | Adds Git worktree lifecycle/pruning complexity without a demonstrated need. Not recommended over plain release directories. |

Recommend B: `/releases/<full-sha>` immutable candidate directories and a stable `current` pointer, with stable runner scripts and `shared/` state outside those releases. Preserve at least the active and previous known-good releases. Confirm same-filesystem atomic pointer replacement on the target filesystem during implementation. Existing AI News runner paths and Finance's `Path(__file__).resolve()` dotenv discovery must be addressed explicitly before switching; do not silently alter that behavior. A per-release root `.env` symlink to one external `0600` file is a candidate design, subject to security and test review.

## 8. Dependency and virtual environment strategy

The current deploy changes the live checkout before `pip install`. Exact top-level pins reduce drift but do not make a multi-package install transactional. An install can fail after some packages have changed, leaving the prior code with a partially changed environment. `pip check` afterward cannot restore packages. Because no full transitive lock is declared, a manifest hash alone does not guarantee that a later install resolves the same transitive versions.

Recommended minimal policy:

- Compute and record a stable digest over both dependency manifests and a complete resolved dependency inventory. When it matches the active environment's recorded digest, do not reinstall the same pinned dependencies during a code-only deploy; run `pip check` and offline imports instead. Before any dependency-changing deployment, decide how the full transitive graph is locked/recorded; do not claim reproducibility from the current direct pins alone.
- For a manifest change, build a candidate venv beside the candidate release or in a stable environment directory keyed by the manifest digest. Install only declared requirements there, run `pip check`, imports, and offline validation, then activate code and interpreter as a matched pair.
- Retain the previous environment until the corresponding release is outside the rollback window. Do not mutate the active environment before candidate validation.
- Measure venv disk use and installation peak memory during implementation on a nonproduction runner. On this VM, gate candidate installation with a conservative free-space check and do not perform concurrent application runs if the measured memory profile requires it.
- Keep pip cache cleanup bounded and separate from the active venv. Never delete the current or rollback environment as generic cleanup.

One venv per release maximizes isolation but duplicates all site packages. One stable venv minimizes disk use but weakens rollback when dependencies change. A manifest-keyed environment provides the practical middle ground. The existing `.venv` can be adopted for the current manifest only after its digest and installed package state are validated; this design does not rename or modify it.

## 9. Shared operational locking

Use Linux `flock` on one stable path outside release directories, proposed as `$HOME/.local/state/ai-news-finance/operations.lock`. The parent directory should be owned by the application/deployment account with mode `0700`; the lock file should be that account's `0600`. Lock-file existence is normal and does not mean it is held; the kernel advisory lock does. The same existing account runs cron and deployment. This protects only processes that use the lock.

The lock is acquired before changing the active release or shared dependency pointers, and before either application starts. Hold it until the application/deploy command and final status logging complete. Use one descriptor/lock owner and pass it to the child deliberately; do not have a runner and nested helper reacquire the same lock. Releasing the descriptor on normal exit or process death releases the advisory lock; signal handling must not leave a child detached while the parent releases it. A stable location survives symlink swaps and rollback.

Proposed, not approved: scheduled runners wait at most **60 seconds**, then log contention and exit 75 without retry; manual runs use the same rule unless separately requested. Deployment waits at most **10 minutes** for the operational lock, then exits 75 without changing active state. Serialize concurrent deployments in Actions as well; the VM lock remains authoritative for SSH/manual overlap. These values are candidates, not production settings. A long deployment may cause one scheduled run to be missed; the runner must report that outcome. Do not queue/retry an old report automatically. If measured run duration or schedule requirements disagree, revise the wait policy before implementation.

Candidate preparation in immutable directories can occur before the activation lock only if it cannot mutate the active environment or config; concurrent candidate creation still needs a deployment-specific serialization mechanism or unique SHA directories. The simplest initial implementation may hold the single lock for the complete deployment, accepting the bounded schedule-contention risk. Choose one of these lock scopes explicitly in Phase 1.16.6B/D.

## 10. Runner contracts

Keep `scripts/run.sh` as the AI News runner entry expected by cron, and add `scripts/run_personal_finance.sh`. Use explicit interpreter paths, established working directories, the shared stable lock, and separate app logs. Do not source or print `.env`; Python owns its existing dotenv behavior. Runners should write sanitized UTC start/finish records, source (`cron`/manual if safely supplied), commit SHA, application name, lock result, and final status. Append stdout/stderr to the app-specific log. Avoid pipeline-based logging unless `pipefail` and `PIPESTATUS` are handled correctly.

Preflight missing root/current release, interpreter, lock executable, log directory, or config readability and return a runner-only error before launching Python. The runner must not display environment values. Use a small runner without a generic shell framework; paths should be derived from a stable install root rather than the caller's working directory.

| Status | Meaning | Handling |
| ---: | --- | --- |
| 0 | Finance SUCCESS or SKIPPED; AI News current successful process result | Record completion; no retry. |
| 1 | Finance delivery failure | Preserve exactly; alert/observe; no automatic resend. |
| 2 | Finance configuration error | Preserve exactly; operator configuration correction. |
| 3 | Finance DEGRADED; unavailable report may already be accepted | Preserve exactly; never automatically rerun or resend. |
| 4 | Finance unexpected application error | Preserve exactly; investigate sanitized stage/category. |
| 75 (proposed runner-only) | Operational lock unavailable | No application ran; record contention, no automatic retry unless a separate schedule policy approves. |
| 78 (proposed runner-only) | Runner preflight/infrastructure failure | Application did not run; correct runner/setup and report. |
| 128+signal (candidate) | Runner/process terminated by signal | Record termination if possible; do not reinterpret as app success. |

Use `set -u` and carefully scoped checks, or run the application inside an `if` branch so `set -e` does not exit before capturing `$?`. Capture the exact child status immediately, log afterward, then `exit "$status"`. Avoid masking with `tee`, `logger`, cleanup, or a later successful command. A shell wrapper must not retry.

## 11. AI News compatibility

Do not change `app.main`, its settings, content generation, delivery order, Telegram HTML, disabled previews, or current email behavior in deployment phases. Continue to invoke `python -m app.main` through the stable runner. It has no formal return status for caught unexpected errors and its caller ignores Telegram `False`; this known behavior means runner success is not proof of successful AI News delivery. Improving that requires a separately approved application behavior phase.

Shared Telegram transport deployment also carries the previously reviewed differences: stricter JSON `ok: true` validation, redirects disabled, Requests environment overrides disabled, and sanitized transport logging. The prior audits did not establish whether a production proxy is needed. Confirm this before deploying that transport change; do not add proxy behavior without approval.

## 12. Logging and retention

Use separate stable logs, e.g. `logs/ai_news.log`, `logs/personal_finance.log`, and `logs/deploy.log`, preserving the current AI News log path during migration or deliberately retaining a compatibility alias. Record UTC timestamps with an explicit timezone suffix. Log start/end, commit, duration only if measured, lock result, app exit status, deploy activation/rollback status, and sanitized error category. Do not log tokens, destinations, full environment, message bodies, request URLs, raw response bodies, or raw secret-bearing exceptions.

Use a bounded rotation policy—candidate 10 MiB per file, five retained rotations per application and deployment log, with restrictive owner-only permissions. These sizes/counts are design candidates, not measured requirements or approved config. Validate total disk use and ownership during implementation. The existing cron log should not be truncated or removed until its retention and migration are approved. Separate logs make Finance and deployment outcomes distinguishable from AI News.

## 13. Scheduler ownership

Recommend VM cron as the single production scheduler: AI News at existing `30 0 * * *`; Finance only after explicit approval at proposed `35 1 * * *`. GitHub Actions should run quality and deployment, not scheduled production delivery. Remove/disable the Actions digest schedule only after confirming VM cron is authoritative and after explicit approval. Remove its direct-send `workflow_dispatch`, or replace it with a non-delivery validation path; it must not remain a second secret-bearing production send path. Do not assume the YAML schedule is enabled or that duplicate delivery occurred.

The 65-minute separation is nominal, not a lock substitute; application durations are not measured. Both runners and deployment must use the shared lock. Manual production execution must use the same runner. No cron or workflow schedule changes are part of this design phase.

## 14. Configuration preservation

Keep one external root dotenv file with owner-only mode, outside release and venv directories. Do not copy it into a candidate release or embed secrets in Actions artifacts. Preserve AI News keys and the Finance destination separation. Process environment precedence remains as implemented. The Finance entry point currently derives `.env` from `Path(__file__).resolve()`; versioned releases would cause that path to resolve inside the release. Before implementation, choose and test either a root `.env` symlink in each release pointing to the stable shared file, or a separately approved explicit config-path mechanism. The first avoids Python behavior changes but needs symlink ownership/mode/readability tests. Never silently change dotenv discovery.

CI uses synthetic environment values and does not need production tokens. Candidate VM validation must verify that the stable config path is readable by the runner user without reading, printing, or sourcing values; it must not require Finance thresholds while the Finance feature is not being validated as enabled.

## 15. Candidate release validation

CI responsibilities: full tests on 3.12/3.14; lint, format and type checks; coverage on one chosen leg; synthetic configuration; mocked HTTP; test network isolation. VM candidate checks: exact commit present; expected files; interpreter version; dependency manifest digest; environment matches manifest or isolated candidate venv; `pip check`; syntax/import checks; no-secret import isolation; Finance settings can parse a synthetic mapping; disabled Finance composition has no market requests/delivery; configuration path metadata/permissions are safe. Use mocks or offline commands only.

Do not run either production application as a deploy health check. Do not use actual credentials, call Gold API/Telegram, send email, or send a Telegram notification. CI verifies source behavior; VM validation verifies target runtime/filesystem/permissions. Neither alone proves successful live delivery.

## 16. Recovery and rollback

| Failure point | Proposed response |
| --- | --- |
| Fetch or SHA validation before candidate | Stop before active changes; log target and sanitized reason; keep current pointer. |
| Candidate dependency install or `pip check` failure | Discard only the candidate environment after preserving logs; active release/environment remain untouched. Do not change current pointer. |
| Candidate offline validation failure | Reject candidate; retain current pointer; record failed checks and exact target SHA. |
| Lock unavailable | Exit 75 before active mutation; preserve candidate for bounded cleanup or remove only under safe retention policy; no app retry. |
| Activation interrupted | Hold shared lock; use a recoverable pointer switch. On restart, inspect `current` and recorded previous/target IDs, then either finish or restore the prior pointer using an explicit deployment recovery command. Never infer state from directory names alone. |
| Post-activation offline validation failure | Under the same lock, switch back to recorded previous release and matching environment; verify pointer and imports, record rollback. Do not invoke production apps. |
| Insufficient disk/config inaccessible | Fail before switch; do not clean active/previous release; report actionable category without config values. |
| Failure after activation/application run | Preserve logs and commit IDs; rollback code/environment if approved. Config and schedules remain external and unchanged; separately assess whether a schema/config change is backward-compatible. |

Maintain a small release manifest outside each release or alongside it with commit SHA, dependency digest, creation time, and validation result. Keep current and previous known-good pair, and only garbage-collect older releases after verifying they are neither active nor rollback target. Rollback is proposed and untested; do not claim a recovery guarantee until implementation and fault-injection tests pass. Scheduler changes require separate rollback. Configuration changes must not be coupled to code rollback.

## 17. Infrastructure test strategy

Use shell tests on Linux CI because `flock`, symlink replacement, signals, and filesystem semantics differ from Windows. Use temporary directories, a local fake Git repository with synthetic commits, fake interpreter/application commands, and stubbed install/validation commands; no production VM or external service. Tests should prove: only validated SHA deploys; branch/trigger restrictions; all quality dependencies gate deployment; old targets are rejected; duplicate SHA is a no-op; concurrent app/deploy locks serialize; contention returns 75; runner preflight returns 78; application exit codes 0–4 remain exact; no retry on 3; candidate failure leaves active pointer and environment unchanged; successful activation switches once; failed activation restores previous release; config symlink target and mode remain unchanged; logs omit synthetic secret markers.

Workflow YAML checks can run in CI with available tooling or a small stdlib parser/structural assertion; do not add a dependency without approval. On Windows, test Python contracts and pure workflow content but do not treat mocked `flock` as Linux verification. The actual filesystem/lock/activation suite must run on Linux CI before deployment implementation is accepted.

## 18. Resources and security

The previous VM inventory found about 40 GiB free disk and ample inodes but only 952 MiB RAM and no swap. Versioned source plus a second candidate venv will increase disk use; exact sizes are unmeasured. Do not clean up by age alone. Candidate package installation and AI News LLM activity could overlap and create memory pressure; avoid changing active packages and measure installation use in CI or a disposable Linux environment. Shared locking reduces simultaneous production app memory but does not control the Actions host.

Restrict deploy secrets to a trusted `main` deployment job. Never expose them to PRs or workflow artifacts. Validate commit input before SSH; no user shell expression is accepted. Protect `.env`, lock, and logs with restrictive directory/file modes. Avoid logging `ssh-action` command payloads containing secrets. Pin third-party Actions to reviewed immutable SHAs in a separately approved security change if repository policy requires it; current workflow references use version tags. No remote command or credential was run in this design phase.

## 19. Proposed implementation sequence

| Phase | Expected files | Acceptance criteria | Risks / required owner choices |
| --- | --- | --- | --- |
| **1.16.6B — Quality CI and deployment gating** | `.github/workflows/quality.yml`, `.github/workflows/deploy.yml` or a consolidated workflow; focused CI validation | Tests pass on 3.12 and 3.14; checks once; no secrets in PR tests; deploy needs all quality jobs; main-only; exact `github.sha`; serialize deployment requests. | Approve single vs consolidated workflow, branch protection expectation, whether manual deployment remains. Verify pinned dependency compatibility and Actions permissions. |
| **1.16.6C — Shared lock and independent runners** | `scripts/run.sh`, `scripts/run_personal_finance.sh`, possible stable helper; runner tests | Both apps use explicit interpreter and same stable lock; no nested deadlock; exact app exit status; 75 contention/78 preflight; sanitized separate logs; no retries. | Approve lock path, app wait, deployment wait, runner exit codes, signal behavior, log policy. Verify `flock` availability. |
| **1.16.6D — Controlled deployment and recovery** | `scripts/deploy.sh`, stable launcher/release layout, possibly deployment manifest; deployment tests | SHA-only deploy; release validated before activation; config external and preserved; dependencies paired; active pointer atomic on target FS; tested previous release rollback; no application sends. | Approve release layout, venv strategy, retention, config symlink, disk and permissions. Risk of filesystem/symlink differences and low-memory candidate install. |
| **1.16.6E — Offline infrastructure integration verification** | Linux CI tests/fixtures; minimal workflow additions if needed | Fake-repo end-to-end deployment, failure injection, lock/concurrency, exit code, config preservation and secret-safe logs pass with egress blocked. | Approve Linux test environment; do not use production VM as sandbox. |
| **1.16.7 — Deployment and rollback readiness review** | `docs/deployment/DEPLOYMENT_READINESS_REVIEW.md` and relevant status/roadmap updates | Independent review of CI gate, exact SHA, locking, target runtime, dotenv/log permissions, rollback rehearsal in nonproduction, scheduler ownership and remaining blockers. No activation approval implied. | Owner decides whether readiness is sufficient to request a separate controlled deployment/activation phase. |

## 20. Decisions requiring approval

Before 1.16.6B implementation, approve the CI workflow topology and whether deployment requires GitHub environment approval/branch protection. Before 1.16.6C, approve lock path, wait candidates, return codes 75/78, signal handling, and log retention. Before 1.16.6D, approve release directories, symlink-based stable root, external dotenv link, dependency digest/environment policy, retention count, and rollback procedure. Scheduler ownership (VM cron vs Actions) must be separately confirmed; this design recommends VM cron but does not change either schedule. Phase 1.16.5C, Gold API follow-ups/thresholds/redistribution, actual message delivery, production configuration, and Finance activation remain pending and are not decided here.

## 21. Phase 1.16.6A acceptance criteria

This design is ready for owner review when it clearly specifies: one quality gate across both supported Python versions; trusted exact-SHA deployment only; separation of candidate, active, config, logs, and lock state; shared locking and exit contracts for both apps and deploy; no automatic retry; a single scheduler authority; external secret preservation; fault-tested rollback; and explicit decisions required before implementation. The next implementation phase is **1.16.6B — Quality CI and deployment gating**; no implementation is authorized by this document.


## 22. Phase 1.16.6B decision and implementation update

The owner adopted the quality/deployment workflow decisions in ADR-034 and the later operational target contracts in ADR-035. Only workflow-related decisions were implemented in Phase 1.16.6B:

- `quality.yml` now has one Python 3.14 static quality job and a full Python 3.12/3.14 regression matrix with synthetic configuration and test-time Python socket/DNS blocking.
- The local target has no production secret references in quality jobs. Coverage data is directed outside the tracked `.coverage` file.
- A deployment job depends on static quality and both matrix legs, requires trusted `push` on `main` and successful dependencies, carries `github.sha` as `DEPLOY_TARGET_SHA`, and is hard-disabled by a literal false condition. It has only a non-mutating status notice and no deployment secrets or SSH action.
- The separate push-triggered local `deploy.yml` workflow was removed. The current `.github/workflows/daily.yml` remains unchanged for controlled scheduler migration.
- Workflow permissions are read-only for repository contents. Root concurrency allows superseded PR/non-main runs to cancel while not cancelling in-progress main runs; a future deployment group is non-cancelling. Neither provides FIFO/stale-target protection; the VM must enforce target ordering.

The later approved target decisions remain unimplemented: versioned release directories and stable active pointer; release-matched dependency environments; external shared dotenv/log/lock state; one advisory operational lock with 60-second application and 600-second deployment wait candidates; runner-only statuses 75 and 78; preservation of Finance statuses 0 through 4; no retries; VM cron as target scheduler; controlled retirement of the GitHub delivery path; and previous-release/dependency retention. These belong to Phases 1.16.6C through 1.16.6E and 1.16.7.

This is local repository state only. The hosted GitHub workflows were not queried or changed, and the old remote deployment workflow may remain active until an approved push and controlled migration. No workflow was triggered and no deployment occurred. Python 3.12 runtime execution awaits the GitHub matrix. Phase 1.16.6B is complete locally; Phase 1.16.6C is next after approval. See [Quality CI and Deployment Gating](QUALITY_CI_AND_DEPLOYMENT_GATING.md) for exact workflow behavior and validation evidence.


## 23. Phase 1.16.6C runner implementation update

This implementation update supersedes the proposed Phase 1.16.6C contracts above. The approved Linux lock and independent runner contract is implemented locally in `scripts/runner_common.sh`, `scripts/run.sh`, and `scripts/run_personal_finance.sh`. Both applications use the same logical-root-derived or explicitly configured state directory and `operations.lock`; application wait defaults to 60 seconds, lock contention returns 75, and runner preflight errors return 78. The runners preserve all Python statuses, use explicit interpreter/root/log paths, append app output to separate logs, and emit sanitized UTC runner events. The runner lock descriptor remains inherited by the direct application child and is held through completion. Future deploy must take this same lock once for up to 600 seconds and must not launch a nested locked runner.

The implementation sets `umask 077` for newly created operational directories/files. It does not chmod existing objects; existing state, lock, and log file ownership/modes are checked and unsafe files are rejected. Production log and directory metadata were not re-inspected. The historical cron command form remains compatible by invoking `run.sh` through Bash, but cron was not changed.

Linux-only offline tests cover both runner commands, exit statuses, log append/separation, spaces in paths, preflight, contention, lock reuse and identity, same-app/cross-app serialization, deployment-style lock contention, abrupt runner death with child descriptor inheritance, and signal forwarding. This Windows host lacks WSL, Bash, and flock, so the Linux tests and shell syntax could not be executed locally; they await the Ubuntu Actions matrix. No production deployment, VM/cron change, rollback, release directory, or application code change occurred. See [Application Runners and Operational Locking](APPLICATION_RUNNERS_AND_OPERATIONAL_LOCKING.md).

The D.1 release directory and lifecycle proposal is recorded in [Release Layout and Lifecycle Contracts](RELEASE_LAYOUT_AND_LIFECYCLE.md). It elaborates the approved target architecture but does not implement or finalize paths, activation, rollback, or bootstrap migration.


## D.3.1 design boundary

The [dependency environment contract](DEPENDENCY_ENVIRONMENT_DESIGN_AND_CONTRACT.md) follows the approved release-specific environment model and supersedes this document's earlier environment reuse suggestion for unchanged manifests. Implementation awaits separate approval.
