# Linux Infrastructure Verification Plan

**Phase:** 1.16.6C-V.6 - verification closure
**Status:** GitHub-hosted Linux infrastructure verification PASS; Oracle VM behavior remains unverified.
**Production activation:** not approved.

## Current verification gap

The shared application runners and Linux `flock` tests are implemented locally. The development host is Windows, WSL is not installed, and no local Bash/`flock` environment or ShellCheck was found. The 36 infrastructure test cases were therefore skipped locally. Static review is not evidence of Linux process, signal, or lock behavior. The existing Ubuntu GitHub Actions matrix is the practical validation environment, provided its hosted workflow inventory is first checked read-only and the test-cleanup issue below is fixed.

## Available Linux execution alternatives

| Option | Finding | Assessment |
| --- | --- | --- |
| Existing local Linux/WSL | WSL is absent; no Bash/`flock`/ShellCheck installation was found. | Unavailable without installing prohibited tools. |
| Isolated GitHub Actions validation branch | Existing workflow uses Ubuntu runners, but its push filters currently cover only `main` and `develop`; the proposed validation branch would not run it yet. | Preferred after hosted workflow safety review, a narrow trigger addition, and separate approval to commit/publish/run. |
| Other existing isolated Linux environment | No other approved nonproduction Linux runner is established by local evidence. | Not available/verified. The production VM is explicitly excluded as a test sandbox. |

## Runner static review

The two runners source one helper and resolve the same exclusive `operations.lock` under the resolved operational state directory. The lock is not keyed by application, cwd, or release SHA. Explicit `APP_STATE_DIR` is shared by both runners. Without it, the default is derived from the logical parent of the resolved `APP_ROOT`; a release deployment that changes the application-root spelling can therefore change the default lock location. A future release layout must use a stable `current` path consistently or set the same absolute external `APP_STATE_DIR` for runners and deployment.

The runners choose an explicit interpreter, validate app root and entry-point files, and do not fall back to a global Python. They append separate application logs, use quoted path expansions, apply `umask 077` to newly created operational files, and reject unsafe existing state/log files rather than changing their permissions. They keep the lock descriptor open through child execution, and the child inherits that descriptor. Signal traps forward INT/TERM/HUP to the direct child and wait; the lock remains held while any process retains the descriptor. This is a static source review, not runtime confirmation. Independently daemonized descendants, uncatchable termination, direct Python invocation, and noncooperating processes remain outside the guarantee.

The scripts use LF line endings and are intended to be invoked with Bash. Their Git executable mode is `100644`; current scheduler conventions invoke them through `/bin/bash`, so executable mode is not needed for that invocation. The existing scheduled command and future release layout must still be checked during adoption. No production paths or permissions were inspected in this phase.

### Confirmed test-harness cleanup risk

In `test_sigterm_is_forwarded_and_lock_is_released`, the synthetic child sleeps for 20 seconds. If the readiness assertion fails before the test sends SIGTERM, the `Popen` process is not protected by `finally` cleanup and may remain alive until its sleep ends. Several concurrency tests likewise lack unconditional cleanup if an earlier assertion or bounded `communicate` fails. This does not establish a runner defect, but it is a CI reliability and process-leak risk. Add `try/finally` cleanup with bounded terminate/kill/reap behavior (ideally through a shared process-cleanup fixture) before publishing or triggering the validation branch. Then verify failure paths cannot leave a child behind. No test or runner code was changed in this preparation phase.

## Linux infrastructure test safety

The 36 cases in `tests/test_application_runners.py` are guarded by Linux, Bash, and `flock` capability checks. They create temporary application roots and synthetic executable interpreters; they do not execute `app.main` or `app.personal_finance_main`, read production dotenv files, or use production paths/credentials. Lock holders and fake applications use bounded waits, and ordinary sleeps are short. The signal test's 20-second child plus incomplete exceptional cleanup is the identified risk above. Before Ubuntu execution, the test suite should be hardened so every spawned process is reaped on assertion failure and timeout.

The capability guard should evaluate true on a standard Ubuntu GitHub-hosted runner with Bash and util-linux `flock`; CI must report the exact skip count and reason. Acceptance is 36 executed infrastructure cases and zero skips on Ubuntu. The tests exercise actual Linux advisory-lock semantics only when run there.

## Local workflow and hosted workflow assessment

The local `.github/workflows/quality.yml` triggers on pushes to `main` and `develop` and on pull requests. It does not currently trigger on `validation/linux-runner-infrastructure`. Add only that exact branch to the quality workflow push filters for the approved validation run. The deployment job retains its literal `false` guard and trusted-main condition; the validation branch cannot satisfy the main ref restriction. Do not add credentials or call the legacy deployment script.

The local `.github/workflows/daily.yml` defines a scheduled AI News run and manual dispatch with secret references. A push to the proposed validation branch does not trigger it under this local definition. The local tree deletes `.github/workflows/deploy.yml`, but that does not establish the hosted state. A hosted legacy push-deploy workflow or other secret-bearing workflow may still exist. GitHub-hosted workflow inventory, branch rules, and recent run history have not been inspected. A narrowly scoped, read-only GitHub inspection is required before any branch publication; do not retrieve secret values or trigger workflows.

Local workflow evidence is not proof of current GitHub configuration. Until hosted inventory is verified, it is not possible to establish that publication cannot trigger an independently configured deployment or application delivery workflow.

## Deployment inactivity and event contract

The local validation snapshot contains the quality workflow with Python 3.12/3.14 tests, the literal false deployment condition, and no local standalone deployment workflow. Quality jobs use synthetic variables, reference no production secrets, and have read-only `contents` workflow permission. The validation branch is not main and cannot satisfy the deploy job's trusted event/ref requirements. The actual hosted workflows remain unknown, so this is a local-only safety finding.

The daily workflow remains unchanged locally; its schedule/manual delivery path is not activated or retired by this phase. No application module, deployment command, or production service is to be executed by the validation branch.

## CI network isolation limits

The pytest job loads `.github/ci/sitecustomize.py`, which blocks Python-level socket connection and DNS operations in the pytest process. This is not an operating-system firewall and does not prove that native extensions or arbitrary subprocesses cannot access the network. The runner tests themselves invoke only synthetic shell scripts and local utilities (`bash`, `flock`, `sleep`) and contain no HTTP/network command. Existing application tests mock external service boundaries. Dependency installation occurs before the Python guard and uses package-index network access; that is separate from application-test execution. Do not claim general subprocess network isolation.

## Required Ubuntu validation

After the test cleanup fix, local workflow trigger adjustment, hosted read-only safety review, and separate publication/workflow approval, run the complete quality workflow on the isolated branch. Required evidence:

1. Static job: Ruff, Black check, strict MyPy, Bash syntax for all runner scripts, LF checks, executable-mode review, and ShellCheck only if already installed.
2. Python 3.12 and 3.14 matrix: report interpreter versions, install declared dependencies, `pip check`, full pytest suite with coverage, and no skipped Linux infrastructure tests.
3. Confirm 457 existing regressions plus 36 infrastructure cases = 493 tests, including all 85 original AI News cases, with actual pass/skip counts shown. The reported Python coverage is not shell coverage.
4. Preserve `fail-fast: false`, job timeouts, `contents: read`, synthetic configuration, no production secrets, and literal-false deployment guard.
5. Inspect the GitHub run to ensure the intended commit SHA was tested and no unexpected workflow executed. A green summary alone is insufficient if the infrastructure test module was skipped.

Action references remain mutable tags (`actions/checkout@v4`, `actions/setup-python@v5`); immutable references were not independently verified. Do not invent SHAs. This remains a supply-chain review item.

## Git preservation and publication plan

No files were staged, committed, pushed, or branched in this phase. The working `main` contains four prior local commits plus uncommitted work. Keep it intact. After the process-cleanup fix, hosted workflow review, and explicit approval, create a dedicated local branch from the current local `main`, then create one validation commit from an explicitly reviewed file list. Do not amend prior checkpoints, force-push, or use `git add .`.

The candidate snapshot consists of the reviewed local Phase 1.16.6B/C changes and required documentation, including `.github/workflows/quality.yml`, `.github/ci/sitecustomize.py`, deletion of the local legacy `.github/workflows/deploy.yml`, `scripts/run.sh`, `scripts/run_personal_finance.sh`, `scripts/runner_common.sh`, `tests/test_application_runners.py`, and the current uncommitted project/deployment documentation and preparation template. Before staging, enumerate and inspect every path in `git status --short --untracked-files=all`; exclude generated files, actual dotenv files, `.coverage`, `.venv`, caches, temporary files, and unrelated material. The new plan document belongs in the candidate documentation set. No file is staged now.

Proposed local commit message: `test(ci): validate Linux application runners`
Proposed remote branch: `validation/linux-runner-infrastructure`

The quality workflow must explicitly include that branch before publication. Publish only after separate approval and successful read-only hosted workflow review. If validation fails, fix the same validation branch and rerun; do not publish a second competing branch or deploy. After successful CI, integrate by a reviewed normal merge or cherry-pick to `main` only with separate approval; do not rewrite existing checkpoint history. If the same changes later enter `main`, avoid duplicating the validation commit by merging/cherry-picking that commit rather than recreating its diff.

## Public repository security review

The candidate files must receive a sanitized review for credentials, actual destination identifiers, SSH material, host details, credential-bearing URLs, local filesystem paths, generated coverage, caches, venvs, and temporary artifacts. `.gitignore` excludes actual `.env`, `.venv`, logs, Python caches, but `.coverage` is tracked and must remain unchanged and excluded from this publication. The actual `.env` is not tracked according to local Git metadata; do not read it. Pattern scans are useful but cannot prove absence of secrets. This phase's local path/status review found no reason to include generated coverage or environment files. Repeat a complete candidate-set review immediately before staging; do not print any matching values.

## Required approvals and production adoption

Before the next publication step, obtain separate approval for: (1) narrowly scoped read-only hosted workflow inventory, if that access is required; (2) fixing test cleanup and adding the validation branch to the local quality trigger; and (3) creating the local validation commit, publishing the dedicated branch, and allowing GitHub Actions to run. These are separate from production deployment approval. No production configuration or scheduler migration is authorized.

Production adoption remains dependent on verification of existing AI News log ownership/modes, operational state ownership/modes, VM `flock`, stable shared lock identity, existing cron invocation compatibility, and explicit stable state path for versioned releases.

## Acceptance criteria

- Hosted workflow inventory has been reviewed read-only and no publication side effect remains unexplained.
- Every spawned Linux test process is cleaned up on success, assertion failure, timeout, and interruption.
- The exact validation branch invokes only the quality workflow; deployment remains impossible and the daily send workflow is not triggered by its push.
- The Ubuntu matrix runs Python 3.12 and 3.14 and executes all 36 Linux infrastructure tests with zero capability skips.
- The complete suite passes with the expected regression count and coverage evidence; no production secret is available to quality jobs.
- No production VM, application, scheduler, Telegram, email, or Gold API operation occurs.

Until these criteria pass, Phase 1.16.6C is locally implemented but Linux runtime verification is pending, and Phase 1.16.6D must not begin.

## Approved corrections and hosted GitHub inspection

The approved local corrections are now in the working tree. `tests/test_application_runners.py` starts asynchronous children in dedicated sessions, tracks them through a pytest fixture, and terminates/reaps the owned process group on early failure; timeout paths also clean up before re-raising with captured diagnostics. The descriptor-inheritance test explicitly cleans the remaining child after checking lock behavior. No production runner code changed. The 36 parametrized cases remain 36; the Windows run skips all 36 because Linux Bash/`flock` are unavailable.

The local quality workflow now includes only `validation/linux-runner-infrastructure` in addition to its existing `main`, `develop`, and pull-request triggers. It checks Bash syntax, LF endings and the intended tracked mode (`100644`, since scripts are invoked with Bash); it fails before pytest if Ubuntu, Bash, or `flock` is missing. The runtime test step reports skips. No ShellCheck installation or action was added. Deployment remains literal-false and main-only.

A read-only public GitHub API inspection confirmed default branch `main`, remote main SHA `8b55e374ce2152cc00da133b9fc941b83b35f1bd`, only the `main` branch, no existing proposed validation branch, and no open pull requests at inspection time. Hosted workflows are:

| Workflow | Hosted state | Event scope and observed capability |
| --- | --- | --- |
| Code Quality | Active | Push to `main` and `develop`, plus pull requests. Hosted version references production-named secret variables in its quality workflow; the secrets' values were not accessed. The proposed validation commit replaces this definition with synthetic values and the exact validation branch filter. |
| Deploy to Oracle VM | Active | Push to `main` only; uses an SSH deployment action and deployment secret names. Recent five run records were completed successfully on `main`; logs/artifacts were not accessed. A validation-branch push does not match the hosted `main` filter. |
| AI Daily Digest | Disabled due to inactivity | Scheduled and manual dispatch definition; references AI/Telegram secret names and invokes AI News. Recent scheduled run metadata shows successful completions. No manual run was started. |

The three hosted definitions contain no `workflow_run`, `repository_dispatch`, or `pull_request_target` event. The deploy trigger is branch-restricted to `main`, and the daily workflow is currently inactive. The validation snapshot's workflow is the one that would handle its push; that local definition has no production secret references and the deploy job is false. This workflow-level review did not reveal a path from the proposed branch push to production deployment or delivery.

Read-only API access could not establish GitHub Actions repository policies, default workflow permissions, branch protection details, or repository webhooks. The repository owner subsequently reviewed screenshots and confirmed there are no repository webhooks, Actions is enabled with all actions/reusable workflows allowed, default workflow permissions are read-only for contents/packages, external contributors require approval, Actions cannot create and approve PRs, there are no classic branch protection rules or installed GitHub Apps, and action SHA pinning is not mandatory. Log/artifact retention is 90 days. Previous API inspection found no rulesets or deployment environments. Separately, the repository owner confirmed deployment to the Oracle VM happens exclusively through GitHub Actions and no separate external deployment service is configured. The outstanding concern about an independent external deployment integration is therefore closed. Unrelated external integrations outside the repository's deployment path are not exhaustively ruled out. No secrets were retrieved, and no hosted state was modified or triggered.

### Current validation evidence

Ruff, Black, and strict MyPy pass. Personal Finance tests pass (338). The full suite passes 457 tests and skips all 36 Linux-only runner tests on Windows. Overall coverage is 90% with those cases skipped; Personal Finance remains 100%. This is not Linux runtime evidence. The tracked `.coverage` file was not changed; coverage output used temporary paths.

The four existing local checkpoints remain intact. The local working tree is not staged. The proposed publication branch is still `validation/linux-runner-infrastructure`; the proposed commit remains `test(ci): validate Linux application runners`. No local/remote branch, commit, publication, pull request, or workflow run was created.

## Exact proposed publication file set

After separately approved test execution and publication, the working-tree paths currently in scope are exactly:

- `.github/workflows/deploy.yml` (deleted workflow)
- `.github/workflows/quality.yml`
- `.github/ci/sitecustomize.py`
- `docs/ARCHITECTURE.md`
- `docs/DECISIONS.md`
- `docs/PROJECT_STATUS.md`
- `docs/ROADMAP.md`
- `docs/modules/AI_NEWS.md`
- `docs/modules/COMMODITY_MARKET_DATA_API.md`
- `docs/modules/PERSONAL_FINANCE.md`
- `docs/modules/PERSONAL_FINANCE_RELEASE_READINESS.md`
- `docs/deployment/APPLICATION_RUNNERS_AND_OPERATIONAL_LOCKING.md`
- `docs/deployment/DEPLOYMENT_AND_SCHEDULER_AUDIT.md`
- `docs/deployment/DEPLOYMENT_INFRASTRUCTURE_DESIGN.md`
- `docs/deployment/GOLD_API_PRODUCTION_ASSESSMENT.md`
- `docs/deployment/LINUX_INFRASTRUCTURE_VERIFICATION_PLAN.md`
- `docs/deployment/ORACLE_VM_ENVIRONMENT_AUDIT.md`
- `docs/deployment/PERSONAL_FINANCE_CONFIGURATION_READINESS.md`
- `docs/deployment/PERSONAL_FINANCE_PREPARATION.env.example`
- `docs/deployment/QUALITY_CI_AND_DEPLOYMENT_GATING.md`
- `docs/deployment/TELEGRAM_DESTINATION_VERIFICATION.md`
- `scripts/run.sh`
- `scripts/run_personal_finance.sh`
- `scripts/runner_common.sh`
- `tests/test_application_runners.py`

The four existing local checkpoint commits remain untouched and would be ancestors of the validation commit. Exclude `.coverage` (tracked and unchanged), actual `.env`, `.venv`, caches, generated reports, temporary files, and any unrelated path. Recompute this list from status immediately before any later staging; do not assume it remains unchanged.

## Hosted repository settings and publication decision

At inspection time the repository exposed only branch `main`; the proposed validation branch and `develop` were absent, and there were no open pull requests. The remote default branch SHA matched the local `origin/main` reference. Public metadata returned no rulesets and no environments. Branch protection, Actions permissions/default token policy, and webhook inventory endpoints required authentication (401); app installation metadata was unavailable. No secrets or logs were requested.

**Validation-branch publication safety: acceptable for the reviewed workflow path, subject to separate explicit publication approval.** The validation push runs the changed secret-free quality workflow, does not match the active hosted deploy's `main` filter, and does not trigger the inactive daily workflow. The owner confirmed no repository webhooks and no separate external deployment service. The active legacy deployment path remains a risk for a future push to `main`; it is not retired until the approved migration is applied and verified. This safety review does not authorize publication, merge, deployment, or activation.

## Repository administrator verification (screenshots reviewed by owner)

The repository administrator manually verified the following settings. Screenshots were not added to the public repository:

- No repository webhooks are configured.
- GitHub Actions is enabled; all actions and reusable workflows are allowed.
- Mandatory full-length action SHA pinning is not enabled.
- Workflow log/artifact retention is 90 days.
- Approval is required for all external contributors.
- Default workflow token permissions are read-only for repository contents and packages.
- GitHub Actions cannot create and approve pull requests.
- No classic branch protection rules are shown.
- No GitHub Apps are installed.

Previous read-only public API inspection separately confirmed no rulesets or deployment environments were listed, the active hosted deployment workflow is restricted to pushes to `main`, and AI Daily Digest is disabled due to inactivity. The proposed validation branch was absent at that inspection. Repository settings and administrator screenshots do not rule out separately configured external integrations outside GitHub; that residual risk remains documented.

The repository owner also explicitly confirmed that production VM deployment occurs exclusively through GitHub Actions and no separate external deployment service exists. This closes the previously outstanding concern about an independent external deployment route. The limited audit does not inventory unrelated external integrations that cannot deploy code.

Future security improvements are recorded for later approval: pin GitHub Actions to independently verified immutable SHAs, require action SHA pinning, protect `main`, require quality checks, and add deployment approval controls. None is implemented in this phase. The quality workflow remains deployment-inactive.

## Publication checkpoint plan

The approved local validation branch is `validation/linux-runner-infrastructure`, based on the current `main` commit. The proposed commit message is `test(ci): validate Linux application runners`. The next publication command, requiring separate approval, is:

```powershell
git push -u origin validation/linux-runner-infrastructure
```

It has not been run. Before publication, recheck remote branch existence and hosted workflow definitions. The expected branch workflow runs static quality, Python 3.12/3.14 full regression tests, Linux runner tests, and coverage; deployment remains disabled. Acceptance still requires 493 passing tests per runtime, all 36 Linux infrastructure tests executed, and zero capability-related skips. Linux runtime verification is not complete.

## Validation branch publication and CI result: 2026-12-05

The approved checkpoint `28fbb695678f80769f5dd20b32de16f484e72db2` was published as `origin/validation/linux-runner-infrastructure`. Remote verification confirmed that branch points to the exact checkpoint and remote `main` remains `8b55e374ce2152cc00da133b9fc941b83b35f1bd`. Local `main` remains at `91c229be4127d6b86f74581969bdddd9023b448a`. No tag, pull request, merge, or production operation was created.

The resulting [Quality and Deployment Gate run 47418524365](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/47418524365) was a `push` for the expected branch and SHA. It completed with conclusion `failure`. The Python 3.12.16 and Python 3.14.10 jobs each collected 493 tests: 491 passed, two failed, and zero skipped. Both jobs executed all 36 Linux runner cases; two failed in each run. `pip check` and the Linux capability preflight passed in both jobs. Overall statement coverage was 96% in both runs. The failures were: `test_unexpected_lock_failure_is_preflight_error_not_contention` raised `FileExistsError` because its fixture-created temporary parent already existed; `test_finance_runner_does_not_require_configuration_values` raised `KeyError` while removing an `AI_PROVIDER` key absent from the synthetic environment. These are test-fixture assumptions; they do not by themselves establish a production runner defect.

The same two test failures occurred under Python 3.14.10. The static job passed Ruff and Black but strict MyPy reported four unused `type: ignore` comments at lines 123, 130, 141, and 152 of `tests/test_application_runners.py` (`unused-ignore`); MyPy checked 86 source files. These diagnostics indicate test typing annotations need review, not a confirmed production typing defect. Its subsequent shell/source validation was skipped because of the earlier job failure. The deployment job was skipped as intended.

GitHub check annotations report generic process exit code 1. The Actions job-log endpoint returned HTTP 403 using available read-only access. The browser controller also could not safely identify the browser URL. Python 3.12.16, Python 3.14.10, and MyPy output were subsequently supplied in this conversation; no additional workflow run was started. The run warned that `actions/checkout@v4` and `actions/setup-python@v5` target deprecated Node.js 20 under the current runner, but this is not established as a failure cause.

The public Actions API showed only the three failed quality jobs and the skipped deployment job for this commit. No AI Daily Digest run was triggered by this push. This does not assert that no unrelated scheduled VM activity occurred. No correction, rerun, new commit, or additional push was made. Linux CI verification is **FAILED / incomplete**. Diagnose the two runner-test setup failures and remove or correct the four stale type-ignore comments only after approval; then request approval for a correction commit and new validation run. Phase 1.16.6D must not begin until a qualifying run passes.

## Phase 1.16.6C-V.5 local correction record

The first run, `47418524365`, remains recorded above and remains failed. Its two runner-test failures were traced to test setup: `tmp_path` already creates the temporary parent used by the invalid-state-path test, and the synthetic runner environment intentionally does not define `AI_PROVIDER`. The test now uses `mkdir(parents=True, exist_ok=True)` before replacing the state path with a file, and removes optional keys with `environment.pop(key, None)` so the target variable is absent without assuming it existed.

The four `type: ignore[attr-defined]` suppressions around Linux-only `os.killpg`/`SIGKILL` APIs were removed. A small test helper now resolves `killpg` and the requested signal dynamically and checks availability before calling them. This preserves Linux process-group signaling while type-checking on Windows without broad ignores or MyPy configuration changes.

Local Python 3.14.5 validation after these edits: Ruff, Black, strict MyPy, `pip check`, 338 Personal Finance tests, and the full suite passed. The full suite was 457 passed and 36 skipped; all 36 runner tests skip on Windows because Bash/flock Linux semantics are unavailable. Overall statement coverage was 90%; Personal Finance coverage was 100%. The tracked `.coverage` file remains unchanged. These Windows results do not verify the corrected Linux test execution.

The follow-up commit must retain all 493 collected cases. The second Ubuntu run must pass all 493 on Python 3.12 and 3.14, including all 36 runner tests with zero skips; pass Ruff, Black, strict MyPy, shell/source checks and `pip check`; and skip deployment. Linux verification remains pending until that run is reviewed.

## Phase 1.16.6C-V.5 second validation run

Follow-up commit `972bed5d9e03daa2e42230dcebc977649610331d` (`fix(tests): correct Linux runner test setup and typing`) is a normal fast-forward child of first validation commit `28fbb695678f80769f5dd20b32de16f484e72db2`. It was pushed only to the existing `validation/linux-runner-infrastructure` branch. Read-only `git ls-remote` confirmed that branch points to the follow-up SHA and `main` remains `8b55e374ce2152cc00da133b9fc941b83b35f1bd`.

[Quality and Deployment Gate run 47421701973](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/47421701973) matches the follow-up commit and validation branch, uses the `push` event, and shows overall **Success**. The public run page shows the Static quality job successful, two runtime matrix jobs completed, and Production deployment skipped. The branch-filtered Actions page showed this run and the prior failed run only; no separate delivery workflow was triggered by this push.

Per-runtime test totals, exact Python patch versions, infrastructure pass/skip counts, `pip check` step results, and coverage are **NOT VERIFIED**. The job detail page requires sign-in to view logs, and the unauthenticated Actions API rate limit was exhausted. A successful workflow summary alone is not evidence that each leg collected and passed all 493 tests with zero infrastructure skips. No test output or coverage figures are inferred. Request the Python 3.12 and 3.14 pytest summary, interpreter version, coverage total, and step conclusions from the repository owner before marking Linux verification complete.

Local Windows validation on Python 3.14.5 passed Ruff, Black, strict MyPy, `pip check`, 338 Personal Finance tests, and the full suite (457 passed, 36 Linux-only skips); overall coverage was 90% and Personal Finance coverage 100%. These results do not runtime-verify Linux runner semantics. The tracked coverage file remains unchanged.

Verdict: **PARTIALLY VERIFIED**. Workflow-level success and deployment inactivity are verified; the required detailed runtime evidence is outstanding. No rerun, additional commit, or additional push was made after this follow-up.

## Phase 1.16.6C-V.6 accepted Linux verification closure

The repository owner supplied screenshots and detailed pytest execution logs for the second run. This evidence was reviewed and accepted; it was not independently retrieved through authenticated GitHub log access.

| Evidence | Python 3.12 | Python 3.14 |
| --- | ---: | ---: |
| Runtime reported | 3.12.16, Linux | 3.14.10, Linux |
| Tests collected / passed | 493 / 493 | 493 / 493 |
| Failures / skips | 0 / 0 | 0 / 0 |
| Linux runner infrastructure tests | 36 passed | 36 passed |
| Dependency install / pip check | Passed / no broken requirements | Passed / no broken requirements |
| Linux capability preflight | Passed | Passed |
| Overall Python statement coverage | 97% (4,275 statements; 148 missed) | 97% (4,232 statements; 148 missed) |
| Personal Finance production statement coverage | 100% | 100% |

Evidence is for Quality and Deployment Gate workflow 12, run [47421701973](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/47421701973), on validation/linux-runner-infrastructure, commit 972bed5d9e03daa2e42230dcebc977649610331d. Overall workflow and static quality succeeded; the production deployment job was skipped. GitHub-hosted Linux infrastructure verification is **PASS** and Phase 1.16.6C including its verification activities is complete.

Python statement coverage is not shell-script coverage. This verifies runner behavior in GitHub-hosted Ubuntu CI, not on the Oracle VM. Production deployment, VM-specific runtime behavior, scheduler migration, release activation, and rollback remain unverified and unapproved. The run reported non-blocking Google GenAI _UnionGenericAlias deprecation (Python 3.14) and Node.js punycode setup warnings; dependencies were not changed. The detailed evidence was owner-supplied because direct authenticated log retrieval was unavailable.


## D.2-V.1A

The next D.2 checkpoint targets 542 tests on each Linux runtime, including 36 runner and 49 candidate cases. Acceptance requires zero skips, good dependency and static checks, recorded coverage and a skipped deployment job. Prior runner CI remains historical evidence.


## D.2-V.1B

The V.1B checkpoint target is 546 passes per Linux runtime with zero skips, including 53 candidate and 36 runner cases. Record the Git capability check and actual candidate coverage. Deployment remains inactive.


## D.2-V.4A

Run 47621976360 failed on both Linux runtimes with 544 passed, 2 failed and zero skips. Both failures were fixture or expectation mismatches in candidate preparation tests. The fixes preserve the 546-case acceptance target. JUnit enforcement was not reached. The verification report records coverage and follow-up gaps.


## D.2-V.4A.1

V.4A.1 adds ten Linux safety regressions. The next run must pass all 556 cases per runtime with zero skips, including 63 candidate and 36 runner cases.


## D.2 accepted evidence

Owner-supplied evidence from run 47623140886 confirmed 556 passes and zero skips per runtime, including all 63 candidate cases and 36 runner cases. See the [closure record](EXACT_SHA_PREPARATION_VERIFICATION.md#d2-final-verification-closure). Oracle VM verification remains pending.


## D.3.2-V.1A writer supervision

D.3.2-V.1A expects 612 cases per Linux runtime. Verify the new lock/guard behavior for source preparation, dependency preparation and both runners, interrupted process supervision, real surviving descendants, and cleanup. Historical D.2 evidence remains scoped to its accepted checkpoint.


## D.3.2-V.2 checkpoint blocked

The shared runner guard condition was shown to bypass a present guard in a synthetic Bash reproduction. Correct it under separate approval before publishing a Linux checkpoint. V.3 still targets 612 passes and zero skips per runtime.


## D.3.2-V.2A local correction

The shared runner conditional passed the complete isolated Git Bash truth table on Windows. Existing Linux guard and runner regressions remain unchanged. Linux verification still targets 612 passes per runtime with zero skips.


## D.3.2-V.2 resumed checkpoint

V.3 requires separately approved fast-forward publication of the exact local checkpoint to validation/linux-runner-infrastructure. Python 3.12 and 3.14 must each pass 612 cases with zero failures and zero skips, including both JUnit gates, static quality, dependency and Git capability checks, runner guard symlink cases and changed D.2 regressions. Production deployment must be skipped and main must remain unchanged.


## D.3.2-V.3B

Run 47632607354 failed with 587 passes, 25 interpreter-trust failures and zero skips on both Linux runtimes. All 44 runner and 63 exact-SHA cases passed. V.3B adapts only the test fixture and adds nine trust cases. The next approved run must pass all 621 cases per runtime with zero failures and zero skips, reach both JUnit gates and skip deployment.


## D.3.2-V.3C

V.3C passed the local checkpoint gate. A separately approved validation-branch run must pass 621 cases with zero failures and zero skips on both Python 3.12 and 3.14. Both JUnit gates, static quality, dependency consistency and Linux/Git capability checks must pass. Production deployment must remain skipped.


## D.3.2-V.3D Linux failure and V.3E local corrections

### D.3.2-V.3E.1 targeted diagnostic

F3/F4 corrections are locally accepted as test-only changes. F2 is unresolved: the existing child creation umask is 0077, but the failing relative entry and exact predicate evidence remain unknown. Production validation is unchanged.

The opt-in tests/dependency_environment_diagnostics.py plugin activates only for the real-venv node when DEPENDENCY_ENVIRONMENT_DIAGNOSTICS=1. The separate .github/workflows/dependency-environment-diagnostics.yml workflow uses the validation-branch push trigger, read-only contents permission, Python 3.12/3.14, synthetic settings, disabled dotenv, the existing Python socket/DNS guard during tests, current manifests, pip check, Git/Linux capability checks and a 15-minute job timeout. It contains no deployment job. A later publication also triggers the existing quality workflow.

The diagnostic inspects before the unchanged _check_environment function and reports escaped, bounded relative-path metadata, exact matching predicates, versions, root mode/ownership, parent umask, configured (not independently observed) child umask, actual venv flags and the production validator result. It does not alter filesystem state or print file contents, absolute paths, raw exceptions or symlink destinations. It separately runs the exact real-venv, F3 cleanup and F4 guard-create nodes; the latter two continue after the diagnostic test fails, provided capability checks passed.

No local Linux/Bash runtime, actionlint, yamllint or YAML parser is available. Workflow review is static. A Linux diagnostic checkpoint and its hosted run require separate approval. Remove the temporary plugin and workflow after reviewing evidence. D.3.2 acceptance remains pending.

Run 47633905984 (run 16, attempt 1; head `9488c9da514d96ae28eb84ec19c1d6ad5c3b9161`) failed in both runtime legs: 621 collected, 604 passed, 17 failed, zero skipped. Python 3.12.16 took 41.74 seconds and reported 93% overall coverage (6,165 statements, 420 missing); Python 3.14.10 took 69.32 seconds and reported 93% (6,122 statements, 419 missing) plus one pytest warning. Dependency preparation coverage was 77% (369/84 missing) on 3.12 and 78% (369/83 missing) on 3.14. Ubuntu 26.04.1 LTS and Git 2.56.1 were reported for both. JUnit XML was written, but pytest's failure prevented the zero-skip enforcement step. Deployment was skipped.

### D.3.2-V.3E.2A diagnostic safe-open correction

The temporary diagnostic now checks regular-file type and approved scope before fingerprinting. Reads use no-follow/nonblocking opens, descriptor type and inode identity checks, post-read metadata comparison, and bounded chunks. Configuration is limited to 64 KiB; executable fingerprints are limited to 512 MiB. Unsupported or changing reads are reported as incomplete; they never count as a successful partial fingerprint. Ten Linux-specific and two portable diagnostic safety tests are added. The diagnostic safety step precedes F2; if it fails, the F2 node is skipped. F3/F4 remain separate after successful capability checks.

The temporary Linux full-suite target is 633 collected/passed, zero failures/skips per Python runtime. The extra 12 cases are temporary; after removal the permanent baseline is 621, absent separately approved permanent regression tests. Removal includes the helper, diagnostic safety-test module and temporary workflow. The safe path-based checks assume a trusted cooperating filesystem and do not prevent every concurrent hostile ancestor replacement. F2 remains unresolved, F3/F4 remain pending Linux runtime execution, and D.3.2 is not accepted. Publishing a diagnostic checkpoint will trigger both this temporary workflow and the existing Quality and Deployment Gate; neither should deploy from the validation branch.

Local Windows Python 3.14.5 validation after V.3E.2A: diagnostic tests 12 collected (2 portable passed, 10 Linux-only skipped); focused deployment 164 collected (21 passed, 143 skipped); Personal Finance 338 passed; full regression 633 collected (480 passed, 153 skipped, zero failures). Coverage was 6,682 statements, 4,402 covered, 2,280 missing (66%); `app` 180/188, Finance 408/408, shared Telegram transport 56/56, exact-SHA preparation 120/457, dependency preparation 76/369, diagnostic helper 75/413, and diagnostic tests 67/145. Ruff, Black, strict MyPy, pip check, Python 3.12 grammar and diff checks passed. Normal plugin-loaded execution without the opt-in emitted no diagnostic output. Local Bash and YAML/workflow parsers were unavailable, so syntax review was manual. These Windows results do not verify the Linux-only safe-open tests.

### D.3.2-V.3E.2B configuration reporting correction

The diagnostic's config path now distinguishes missing and non-regular `pyvenv.cfg` from successfully parsed fields. It no longer accesses uninitialized fields, and earlier filesystem findings remain emitted when config inspection is unavailable. Two portable `_inspect_environment` regression cases cover missing and directory-valued config. Windows validation: diagnostic module 14 collected (4 passed, 10 Linux-only skipped); focused deployment 164 collected (21 passed, 143 skipped); Personal Finance 338 passed; full suite 635 collected (482 passed, 153 skipped, zero failures). Ruff, Black, strict MyPy, pip check and whitespace checks passed. Coverage was 6,723 statements (4,539 covered, 2,184 missing; 68%); diagnostic helper 176/419 and diagnostic tests 102/180. The temporary Linux diagnostic target is now 635 tests per runtime; after removal, the previous permanent 621-test baseline returns unless separately authorized permanent tests are added. No Linux behavior was verified locally, and F2 remains unresolved.

The 17 failures are 15 `environment_path_unsafe` failures at the existing environment-tree check, one cleanup test replacement `AttributeError` for the missing `shutil.rmtree.avoids_symlink_attacks` attribute, and one guard-creation test replacement `TypeError` for unsupported `os.open(dir_fd=...)`. The previous interpreter-trust fixture blocker no longer prevented these paths from executing. The exact offending `.venv` entry and its mode/type/owner are not available; no production defect has been established.

### D.3.2-V.3F.1 evidence and proposed correction

Runs 47655823485 (Quality and Deployment Gate) and 47655823567 (Temporary Dependency Environment Diagnostics), attempt 1, used exact head `fb558322cba855349db858d352e21aede851a6db`. Both workflows failed overall. Static quality passed and production deployment was skipped. Both Linux runtimes reported Ubuntu 26.04.1 LTS and Git 2.56.1. The 14 diagnostic cases and selected F3/F4 nodes passed on both runtimes. Full regression on each runtime collected 635, passed 620, failed 15, skipped zero. Python 3.12.16: 62.33 seconds, zero warnings, 6,766 statements, 587 missing, 91%. Python 3.14.10: 57.62 seconds, one warning, 6,723 statements, 589 missing, 91%.

The Python 3.12 diagnostic observed 973 entries; root mode 0700 and owner match; parent umask 0022; configured child umask was not reported (null) and was not independently observed. It identified four owned regular files with mode 0777 and group/other write bits: `bin/activate`, `bin/Activate.ps1`, `bin/activate.fish`, and `bin/activate.csh`. Production raised `environment_path_unsafe` at line 403. Its separate `bin/python` diagnostic inspection was incomplete (`path_outside_approved_scope`); do not treat that as the validator cause. `_run` is configured with child umask 0077.

At the time of V.3F.1, the Python 3.14 validator had raised `environment_path_unsafe` at line 399, the unapproved-symlink branch, after 1,035 entries, but the exact symlink record was unavailable. The record was later recovered and is documented in the V.3F.1A section below. The local Python 3.14.5 `venv` implementation copies activation-template modes after creating substituted files (`shutil.copy`/`copymode`), which can override umask; hosted template modes and corresponding Python 3.12 implementation details remain unverified.

Design candidate, not yet authorized for implementation: after supervised venv creation returns, process-group termination is established, and the attempt-created directory identity is rechecked—while the shared operations lock and writer guard remain held—normalize only the explicit four observed `bin` activation-script leaves. Require a real `bin` directory, owned regular file, no symlink/special entry, and stable descriptor identity. Apply `stat.S_IMODE(mode) & ~0o022` via the verified file descriptor (0777 becomes 0755), preserving owner and other permission bits; then verify the resulting mode and identity. Fail closed; leave the strict final validator unchanged; use ordinary attempt-owned cleanup only after writer termination is confirmed. Do not use recursive chmod or alter interpreter aliases. This addresses the 3.12 evidence only. The separate 3.14 failure remains a blocker pending its exact record.

Proposed permanent cases: nine activation normalization cases (four filename/mode cases plus owner mismatch, symlink, Linux special entry, unrelated unsafe file, and normalization-failure cleanup/guard behavior). Reuse the existing real-venv success test. Provisional permanent inventory becomes 630, plus only evidence-justified 3.14 alias tests. Remove the three temporary diagnostic artifacts during the permanent correction checkpoint after retaining the sanitized evidence here. F2 remains unresolved and D.3.2 is not accepted.

### D.3.2-V.3F.1A recovered Unicode alias evidence and design

The recovered Python 3.14 diagnostic record from run 47655823567, job 146101862453, reports `bin/\U0001d70bthon` (U+1D70B MATHEMATICAL ITALIC SMALL PI) as an owned mode-0777 symlink with both group/other write and `outside_environment_unapproved`. It is not ordinary Greek pi U+03C0 or ASCII `pithon`. Four activation scripts also had mode 0777. Summary: 1,035 entries, five violations, one incomplete inspection, no truncation; root 0700 and owner-matched; parent umask 0022; child umask unknown/unobserved and configured field null. Production rejected at line 399. `bin/python` inspection was incomplete (`path_outside_approved_scope`). The record gives no resolved target, so do not claim the Unicode alias reached the selected base.

Local Python 3.14.5 `Lib/venv/__init__.py`, POSIX `EnvBuilder.setup_python` lines 301–327, intentionally adds source literal `\U0001d70bthon` only for Python 3.14 with UTF-8 filesystem encoding. It creates the link/copy under `context.bin_path` from `context.env_exe` using the relative symlink-or-copy helper. POSIX CLI default is symlinks; `--copies` copies. This establishes intentional local stdlib behavior and expected in-environment alias creation, but does not verify the exact hosted 3.14.10 implementation or target chain. The diagnostic's fully resolved outside classification can be consistent with a relative alias that follows `bin/python3.14` to the base, but that remains inference.

Recommended production design, not implementation: allow only the exact U+1D70B `thon` alias when the validated runtime is 3.14 and filesystem encoding is UTF-8, and only as a leaf directly under `bin`. Reuse the existing strict target checks: exact selected-base equality, or an approved internal alias with matching base fingerprint. Continue rejecting unrelated external targets, lookalikes, broken links and loops. Do not chmod symlinks or use broad Unicode matching. The missing target record prevents a claim that the corrected allowlist alone will make this environment valid; a permanent Linux test must prove accepted target identity and rejection of unauthorized targets.

Normalization design adds a single-link requirement (`st_nlink == 1`) for each of the four explicit activation files before descriptor-based `fchmod`; compliant files are left untouched. The proposed permanent inventory is now 20 additions: 11 activation normalization cases and nine exact-alias cases (positive base target; version and encoding gates; two lookalikes; unexpected external target; dangling and loop targets; internal fingerprint mismatch). Reuse the existing real venv integration and overlapping cleanup/recovery tests. The expected final permanent inventory is 641 (621 existing + 20). Keep all existing tests. Remove the three temporary diagnostic artifacts only in the permanent correction checkpoint after preserving findings. F2 remains unresolved and D.3.2 is not accepted.

V.3E changes only the two fault-injection replacements and this verification record. The cleanup replacement forwards the real callable interface and preserves its actual symlink-safety capability; the `os.open` replacement forwards `dir_fd` and fails only at exclusive guard creation. Local Windows results were 621 total (478 passed, 143 Linux-only skips), 164 focused deployment (21 passed, 143 skipped), and 338 Finance passed. No Bash or Linux runtime was available locally. Do not treat Windows results as verification of environment modes or the two Linux-only fault cases.

Before another Linux acceptance run, obtain separate approval for a temporary diagnostic at the test `_check_environment` boundary. After a synthetic venv is created, enumerate entries with `lstat`, report only violating relative paths, type, octal mode, effective-owner match and group/other writable bits, then invoke the unchanged production validator. Preserve the network guard, do not reveal absolute paths or file contents, and remove diagnostic instrumentation after both matrix legs. The 621-pass/zero-failure/zero-skip target and both JUnit gates remain mandatory. Production deployment remains skipped; D.3.2 remains unaccepted.


## D.3.2-V.3F.2 implementation and local validation

The implementation normalizes only the four explicit activation-script leaves after supervised venv creation and confirmed writer/process-group termination. It verifies the attempt-owned environment identity under the shared operations lock and recovery guard, opens the private environment and owned non-writable real `bin` directory, and checks each leaf without following symlinks. Leaves must be owned regular single-link files with stable lstat/fstat identity. Changed modes use `stat.S_IMODE(old_mode) & ~0o022` through descriptor-based `fchmod`; compliant files are unchanged and missing optional files are not created. Failures abort preparation and follow existing attempt cleanup/recovery behavior. The strict final validator remains unchanged.

The selected base interpreter probe now provides filesystem encoding. The exact `\U0001d70bthon` alias is permitted only for selected-base Python 3.14 with UTF-8 encoding, and only under the environment `bin` directory. Existing selected-base/internal-alias fingerprint destination checks remain in force. Other external targets, dangling links, loops and Unicode lookalikes remain rejected.

Twenty permanent regression cases were added, preserving the 621 existing cases. Four are portable; 16 filesystem/destination cases are Linux-only. The permanent inventory is 641; with the unchanged 14 temporary diagnostic cases, current combined collection is 655. Local Windows Python 3.14.5 results under the CI DNS/socket guard, synthetic settings and dotenv disabled: dependency preparation 77 collected (12 passed, 65 skipped); other focused deployment modules 107 (13 passed, 94 skipped); temporary diagnostics 14 (4 passed, 10 skipped); Personal Finance 338 passed; full suite 655 collected, 486 passed, 169 skipped, zero failures and one existing deprecation warning. Ruff, Black, strict MyPy, `pip check`, Python 3.12 grammar parsing and `git diff --check` passed. Overall statement coverage was 6,953 (4,576 covered, 2,377 missing, 66%); Linux-only behavior remains unverified here. The temporary diagnostic's pre-correction contract is not authoritative for the revised validator. Remove the three diagnostic artifacts only in D.3.2-V.3G. F2 and D.3.2 remain pending full Linux verification.
# D.3.2-V.3G — Final local corrective checkpoint

The temporary diagnostic helper, its safety-test module (14 temporary cases), and its diagnostic workflow have been removed. Historical findings from quality run 47655823485 and diagnostic run 47655823567 remain recorded in the dependency preparation implementation review. Permanent F3/F4 corrections, independent interpreter trust tests, and historical D.2/application-runner evidence are preserved. No active diagnostic activation reference remains; remaining mentions are historical documentation.

The permanent implementation now normalizes only the four exact activation files after supervised writer termination, within the attempt, shared lock, and live recovery guard. Its descriptor checks and strict final validator remain in place. The exact U+1D70B interpreter alias is gated by the selected interpreter's Python 3.14 and UTF-8 probe and retains the existing destination/fingerprint checks. These implementation paths are not yet verified on Linux.

Post-removal local Windows validation: 641 collected, 482 passed, 159 platform skips, zero failures; focused deployment 184 collected (25 passed, 159 skipped); Personal Finance 338 passed. Ruff, Black, strict MyPy, `pip check`, Python 3.12 grammar parsing, and `git diff --check` passed. Linux and Bash validation were unavailable. The final Linux target is 641 passed, zero failures and zero skips on each of Python 3.12 and 3.14, with both JUnit gates and capability checks passing. The existing production deployment gate remains disabled for validation-branch pushes. D.3.2 is not accepted; controlled publication and Linux regression are the next approval gate.
# D.3.2-V.3H.1 F5 correction record

Owner-reviewed run 47661366025, attempt 1, tested exact checkpoint `64b985a7baa5e6c6b69ae3377b093f0687922f44`. Python 3.12.16 and 3.14.10 on Ubuntu 26.04.1 LTS/Git 2.56.1 each collected 641, passed 640, failed one, skipped zero, and reported 95% overall statement coverage. JUnit XML was generated; do not infer that the final zero-skip gate passed. Static quality passed; production deployment was skipped. The real scoped-venv integration and permanent F2 correction cases passed in the owner-reviewed logs; the only failure was the synthetic missing-Python parameter. Earlier broad environment-validation failures are absent. F3/F4 corrections remain preserved.

F5 root cause was test-only: the simulated missing-Python branch created `pyvenv.cfg` but omitted the `bin` directory. Production correctly runs activation normalization before strict interpreter validation, so normalization failed on the incomplete fixture before `environment_python_missing` could be reported. The test now creates `bin` as an explicit 0700 directory, preserves the configuration file, and continues to omit the Python executable. The expected `environment_python_missing` assertion and cleanup/recovery checks remain unchanged. No production code or workflow changed. This Linux-only case still requires hosted verification; D.3.2 remains unaccepted.

## D.3.3.2-V.3C — F6 revalidation required

Run 47749666582 (attempt 1, checkpoint `4d2d6757b99f3c5b756ea864d9a23aadb078ed86`) failed the same pending-signal test on both runtimes: Python 3.12.16 job 146399380268 and Python 3.14.10 job 146399380248 each reported 697 collected, 696 passed, one failed, zero skipped. Both failures were the expected context-level `dependency_attempt_interrupted` propagating from `_attempt_signals`; static quality passed, JUnit files were generated, the JUnit zero-skip gate was not verified, and production deployment was skipped.

At the V.3C checkpoint, F6 was corrected in the existing regression only and awaited Linux execution. This historical status is superseded by the final V.4 evidence below. The test checks installer-level interruption rejection and separately expects the latched interruption at attempt-context exit. A marker proves the in-context one-shot/no-launch/guard checks completed before teardown. Post-exit assertions cover handler restoration, attempt-owned guard/environment/workspace cleanup, and unchanged schema v1 metadata. Production source and interruption semantics are unchanged. The permanent inventory remains 697.

At the V.3C checkpoint, the corrected node `tests/test_prepare_dependencies.py::test_installer_rejects_pending_signal_before_launch_and_restores_handlers` still required execution on both Python 3.12 and 3.14 Linux jobs; that pending state is superseded by the V.4 result below. I1 remains **OPEN — mandatory before artifact-source activation or real installation**.

### V.3C local validation

Windows Python 3.14.5 collected the corrected node and skipped it under its Linux-only marker. Dependency preparation: 118 collected (33 passed, 85 skipped); release preparation: 50 collected (50 skipped); exact-SHA input validation: 28 passed; Personal Finance: 338 passed; full permanent suite: 697 collected (518 passed, 179 skipped, zero failed). Full statement coverage: 7,110 total, 4,592 covered, 2,518 missing (65%); Personal Finance: 408/408 (100%). Ruff, Black, strict MyPy, pip check, Python 3.12 grammar validation and diff check passed. One existing Google GenAI `_UnionGenericAlias` deprecation warning was reported. Windows skip is not Linux verification.
### V.3H.1 local test-fix validation

The missing-Python fixture now creates only the required owner-only `bin` directory and `pyvenv.cfg`; it still has no Python executable. On Windows, dependency preparation collected 77 (12 passed, 65 Linux-only skipped), Personal Finance passed all 338, and the permanent suite collected 641 (482 passed, 159 skipped, zero failures). The F5 Linux-only case remains unexecuted locally. Ruff, Black, strict MyPy, `pip check`, Python 3.12 grammar parsing, and diff check passed. Coverage was 6,357 statements, 4,298 covered, 2,059 missing (68%). The hosted run's JUnit XML generation is known, but the final zero-skip gate is not confirmed as passed. Linux verification and final evidence review remain outstanding.
# D.3.2-V.4 formal Linux verification closure

**D.3.2 status: ACCEPTED — Linux verified** within the defined dependency-environment implementation scope. Owner-reviewed Quality and Deployment Gate run 47662698477, attempt 1, tested checkpoint `b0e7198ab9fbcae1049c2135522611b45de123e2`. Static quality job 146123615662 and regression jobs 146123615405 (Python 3.12) and 146123615654 (Python 3.14) succeeded. Production deployment job 146124130684 was skipped. Dependency installation, pip consistency, Linux/Git capability checks, JUnit generation, and the configured zero-skip gate succeeded.

Both runtimes used Ubuntu 26.04.1 LTS, Git 2.56.1, and Pytest 9.1.1. Python 3.12.16: 641 passed, zero failed/skipped/deselected, zero pytest warnings, 73.15 seconds, 6,400 statements (6,088 covered, 312 missing; 95%). Python 3.14.10: 641 passed, zero failed/skipped/deselected, one pytest warning, 55.13 seconds, 6,357 statements (6,045 covered, 312 missing; 95%). JUnit zero-skip validation succeeded. The Python 3.14 warning is the existing Google GenAI `_UnionGenericAlias` deprecation scheduled for Python 3.17. GitHub Actions Node.js deprecation notices are distinct from pytest warnings. Tests used synthetic settings, dotenv disabled, and the Python-level DNS/socket guard; no claim of OS-level network isolation is made.

Coverage on both runtimes: dependency preparation 437 statements/58 missing (87%); exact-SHA preparation 457/76 missing (83%); Personal Finance modules 100%; Finance entry point 78 statements/0 missing (100%); shared Telegram transport 56/0 missing (100%); AI News entry point 71 statements/2 missing (97%); dependency tests 633/25 missing (96%); application runner tests 366/27 missing (93%). Statement coverage only; no branch or Bash-source coverage claim.

F1–F5 and all 77 dependency preparation cases passed within the complete 641-case inventory. Historical failed runs remain preserved. Production deployment was skipped; this does not establish direct Oracle VM or production readiness. The temporary diagnostic workflow remains removed. The detailed requirements still deferred are listed in the implementation review. D.3.3 is ready for separately authorized implementation; do not treat it as part of this acceptance.
# D.3.3.2-C-R.1 manifest replacement test correction

The Linux-only `tests/test_prepare_dependencies.py::test_installer_rejects_materialized_manifest_replacement_before_launch` now expects `candidate_source_mismatch`. Its deterministic replacement occurs after the initial descriptor-safe manifest read; `_validate_existing_release` then invokes `_verify_materialized_source`, which detects the changed committed-source bytes before the later `runtime_manifest_changed` check. Production code and validation order were not changed. Local Windows execution collects but skips this Linux-only node. C-R1 remains **implemented locally; Linux verification pending**. The next hosted matrix must run all 697 tests on Python 3.12 and 3.14, with zero failures, skips, or deselections, successful JUnit generation and zero-skip validation, and production deployment skipped.

## D.3.3.2-V.3E / V.3F / V.4 — Final Linux revalidation

**D.3.3.2 — ACCEPTED / Linux verified**, limited to the fail-closed installer foundation at exact checkpoint `1189fe283ff8025120044238a4a3605aa1048359`. Quality and Deployment Gate run 47759134317 (run 21, attempt 1; push to `validation/linux-runner-infrastructure`) succeeded. Static job 146429255322, Python 3.12 job 146429255571, and Python 3.14 job 146429255606 succeeded; production deployment job 146430341455 was skipped.

Both regression jobs used Ubuntu 26.04.1 LTS (`ubuntu-26.04`), Git 2.56.1, and Pytest 9.1.1. Python 3.12.16: 697 collected, 697 passed, zero failed/skipped/deselected, zero pytest warnings, 91.02 s. Python 3.14.10: 697 collected, 697 passed, zero failed/skipped/deselected, one existing Google GenAI `_UnionGenericAlias` deprecation warning, 145.00 s. Static quality, CI dependency installation, `pip check`, Linux/Git capability checks, JUnit generation, and the configured JUnit zero-skip validation succeeded.

Overall statement coverage was 7,153 statements / 6,796 covered / 357 missing (95%) on Python 3.12 and 7,110 / 6,753 / 357 (95%) on Python 3.14. Component statement coverage: dependency preparation 680/586/94 (86%); exact-SHA preparation 486/410/76 (84%); dependency-preparation tests 976/949/27 (97%); Finance entry point 78/78 (100%); shared Telegram transport 56/56 (100%); AI News entry point 71/69/2 (97%). This is statement, not branch or Bash-source, coverage.

The uploaded hosted logs were reviewed. They provide module-level progress, not individually named output for every successful test; the F6 closure is supported by both complete passing inventories and the reviewed committed test scope. Raw JUnit XML was not independently inspected; successful zero-skip validation is established through the successful configured regression step and workflow metadata. Deployment skip is workflow metadata. Repository administration settings and external systems were not independently verified; no Oracle VM validation or operational candidate installation occurred.

The failed run 47749666582 on checkpoint `4d2d6757b99f3c5b756ea864d9a23aadb078ed86` remains documented: each runtime previously passed 696 and failed F6. The test-only correction now verifies both interruption boundaries and teardown; **F6 is CLOSED / Linux verified**. I2, I4A (bounded-read tests), I4B (manifest replacement), I4C (hard-link), I4D (pending signal), and C-R1 are also closed / Linux verified; I3 is closed. V.3E, V.3F, and V.4 are complete.

I1 remains **OPEN / mandatory before artifact-source activation or real installation**. The aggregate 960-second deadline and its budget propagation/reserves are absent. The artifact resolver remains hard-disabled. Provenance, hashes, complete dependency resolution, `sgmllib3k`, OS-level egress, production resources/compatibility, D.3.4 integrity, D.3.5 metadata, configuration validation, activation, rollback, and orchestration remain open. D.3.3 is incomplete and operational dependency installation remains disabled.
