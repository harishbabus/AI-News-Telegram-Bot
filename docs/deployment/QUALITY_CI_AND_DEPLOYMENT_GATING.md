# Quality CI and deployment gating

**Phase:** 1.16.6B
**Status:** local workflow implementation and the owner-evidenced GitHub-hosted quality run are complete; production deployment remains unverified and inactive.
**Production activation:** not approved.

## Previous workflow arrangement

Before this change, `.github/workflows/quality.yml` ran one Python 3.14 job for Ruff, Black, MyPy, and pytest, and its test step received production-named GitHub secrets. A separate `.github/workflows/deploy.yml` triggered on every push to `main`; it invoked SSH and the VM script that resets the live checkout to `origin/main` and installs dependencies, without depending on quality. `.github/workflows/daily.yml` separately defines scheduled and manual AI News delivery.

## Local target workflow

The single `.github/workflows/quality.yml` now defines:

| Job | Runtime | Work |
| --- | --- | --- |
| `static_quality` | Python 3.14 | Install existing requirements; run Ruff, Black check, and strict MyPy once. |
| `runtime_tests` | Matrix Python 3.12 and 3.14; `fail-fast: false` | Install existing requirements, print interpreter version, run `pip check`, then run the full suite with coverage. |
| `deploy` | Not executed | Depends on both jobs and expresses trusted-main/success conditions, but includes a literal `false` condition. Its only step prints an inactive notice; it contains no SSH action, secrets, or production-mutating command. |

Workflow permissions are `contents: read`. Existing dependency declarations and tool configuration were not changed. There is no `fail_under` setting in the repository, so no new coverage percentage gate was introduced. Each matrix leg writes coverage into its runner temporary directory, not the tracked `.coverage` file.

## Synthetic configuration and test network guard

The runtime matrix uses clearly synthetic BOT_TOKEN, AI and destination values; the AI News and Finance destinations are distinct. Synthetic finite freshness limits satisfy tests which exercise enabled Finance settings. Email is explicitly disabled. `PYTHON_DOTENV_DISABLED=1` prevents tests from reading a runner checkout dotenv file. The quality workflow has no `secrets.*` references.

During pytest only, `PYTHONPATH` loads `.github/ci/sitecustomize.py`, which rejects Python socket DNS/connect audit events and replaces standard DNS/connect entry points with failures. Existing isolated subprocess tests also install their own network guards. Dependency installation occurs before this guard and necessarily uses the package-index network; that is separate from application tests. This is Python-process-level blocking, not a host firewall or a claim that native extensions cannot bypass it.

The guard and all test fixtures use synthetic data. No Telegram, email, AI provider, or commodity service call is intended. The local 457-test suite also passed with this guard active. No real credentials were passed to test jobs.

## Deployment gate and trusted events

The future `deploy` job has `needs: [static_quality, runtime_tests]` and requires a push to `refs/heads/main` plus successful results for both required jobs. There is no `always()` expression. Failure, cancellation, or skipping of either quality job cannot satisfy the success conditions. Pull requests and `develop` pushes are excluded. The literal `false && ...` is the deployment inactivity safeguard; even successful checks and a main push cannot execute the job today.

The job carries `DEPLOY_TARGET_SHA: ${{ github.sha }}` as the future target contract. It has no step that consumes the value. It is sourced from the trusted push event context, not user input, and is not interpolated into a shell command. The eventual Phase 1.16.6D deployment interface must validate the commit ID on both sides, prove commit availability and allowed `main` ancestry, reject stale/out-of-order targets, and never substitute `origin/main` or another SHA. The current VM script has no such interface and is not invoked.

The job-level concurrency group `production-deployment` has `cancel-in-progress: false`; this is preparatory only while the job remains false. Workflow concurrency groups by pull-request number or ref. Superseded PR/non-main runs may be cancelled; in-progress `main` quality runs are not cancelled. GitHub permits only a limited pending run per concurrency group, so this is not a FIFO guarantee. The VM must independently reject stale deployment targets when deployment is implemented.

No GitHub Environment approval is assumed to exist. Before activating a future deployment job, require explicit owner approval, complete Phase 1.16.7 review, and verify any configured production environment/reviewer controls. A future activation must also preserve least privilege and keep VM secrets scoped to that job only.

## Safe transition and legacy deployment

The separate local `.github/workflows/deploy.yml` has been removed from the target repository. The former SSH action and push-triggered call to the legacy in-place deploy script are therefore not present in the local target. The legacy script itself was not changed.

These are local working-tree changes only. The currently hosted GitHub workflow has **not** been disabled by this edit; until an approved push applies workflow changes, the remote definition may continue to trigger. No GitHub workflow was triggered, queried, or modified remotely in this phase. Before any future push/merge, separately review existing Actions runs and coordinate a migration window for any already-running legacy deployment. After the change reaches the default branch, verify the hosted workflow inventory before treating the legacy path as retired.

The current deploy job remains permanently false in this phase. It is not a placeholder call to the old script. Future deployment activation follows release implementation, offline Linux testing, rollback review, and separate production approval; no push should be treated as authorization to deploy or activate Finance.

## AI Daily Digest migration

`.github/workflows/daily.yml` remains unchanged. Its schedule and manual dispatch can provide a second AI News delivery route if enabled; actual GitHub enablement and run history are still unverified. The target architecture is VM cron as sole production delivery scheduler: retain the existing 06:00 IST VM schedule, then, during a separately approved controlled migration, verify cron ownership, review any Actions runs, remove/disable the hosted delivery schedule, and remove or convert its manual dispatch so it cannot remain a secret-bearing production send path. Manual production runs should later use the shared VM runner. No schedule or delivery path was changed here. The proposed Finance time remains 07:05 IST and is not configured.

## Workflow actions and verification

The local quality workflow retains `actions/checkout@v4` and `actions/setup-python@v5`; the unchanged daily workflow uses the same version tags. Tags are mutable references, not verified immutable commit SHAs. No action SHA was guessed, no new action was added, and no independent verification of those refs was performed. Review and pin verified SHAs in a separately approved supply-chain hardening change. The old deployment reference `appleboy/ssh-action@v1.2.0` is removed from the local target deployment workflow along with that workflow.

`actionlint`, PyYAML, and an equivalent workflow validator are not installed in the current environment; no tools were installed. Workflow syntax/structure and the event/job contract were checked locally with static assertions and review, but GitHub Actions parsing and execution were not verified. Workflow enablement, branch protection, production Environment approval, and current hosted workflow inventory remain unverified.

## Offline deployment eligibility contract

| Event | Quality status | Current deployment eligible? | Future eligible after implementation and explicit activation approval? |
| --- | --- | --- | --- |
| Pull request | All pass | No | No |
| Push to `develop` | All pass | No | No |
| Push to `main` | Static quality fails | No | No |
| Push to `main` | Python 3.12 fails | No | No |
| Push to `main` | Python 3.14 fails | No | No |
| Push to `main` | A required job is cancelled or skipped | No | No |
| Push to `main` | All pass, gate remains inactive | No | No |
| Trusted push to `main` | All pass, deployment implemented, stale-SHA checks pass, and separately approved | No in this phase | Yes, after implementation and approval |

The static contract check verifies that the current workflow contains the main-only event and successful dependency conditions, that the `false` safeguard remains present, and that no deployment secret or action is exposed. It does not simulate an actual GitHub run.

## Local validation results

| Validation | Result |
| --- | --- |
| Ruff / Black / strict MyPy | Passed. |
| Python 3.14 Personal Finance suite | 338 passed. |
| Python 3.14 full suite | 457 passed, including all 85 original AI News regressions. |
| Overall statement coverage | 97%. |
| Personal Finance statement coverage | 100%. |
| `pip check` | Passed; no broken requirements. |
| Network guard | Active for local pytest process; external HTTP boundaries remain mocked. |
| Python 3.12 local runtime | Unavailable; matrix runtime remains pending GitHub execution. |
| Tracked coverage data | Unchanged; coverage wrote to a separate file. |

The existing Gemini SDK deprecation warning remains. No test count or coverage threshold was added solely to increase reported coverage.

## Remaining dependencies

Before Phase 1.16.6C, implementation must preserve the approved 60-second app and 600-second deploy lock waits, runner codes 75/78, Finance exit codes 0 through 4, and no automatic retries. Phase 1.16.6D must implement exact-SHA release deployment, versioned directories, matched dependency environments, stable external config/log/lock state, stale request rejection, and rollback. Phase 1.16.6E must test it on Linux. Phase 1.16.7 must review it before any deployment activation request.

The `.github/workflows/daily.yml` delivery path, production Finance configuration, provider observations/threshold decision, workflow enablement, branch protection, action SHA pinning, proxy requirements, and scheduler migration remain outstanding. Production deployment and activation remain unapproved.

## Stage 1 MVP scope realignment

The daily Actions digest workflow has now been removed from the active
`validation/linux-runner-infrastructure` tree; its previous definition remains
in Git history. VM cron is the intended sole production scheduler, while the
existing quality workflow retains Python 3.12/3.14 regression and static
checks. The quality workflow's deployment job remains explicitly disabled.
This branch change does not modify the VM crontab or verify remote workflow
settings. Local `main` still contains the historical ungated `deploy.yml`; the
integration diff must remove or neutralize it before a merge can trigger it.

The conventional `scripts/deploy.sh` now requires a full commit SHA already
available in the VM's local Git object store, rejects dirty checkouts and
runtime-manifest changes, and serializes checkout through the existing
application operations lock. It validates the existing venv, checks
dependencies without installing them, preserves `.env`, `.venv`, and logs,
and records/restores the prior revision. Deployment remains a manual, separately
approved operation; the script has not been run against the VM. Focused Linux
shell integration cases are part of the permanent regression suite and require
hosted execution because the development host is Windows.

## Phase 1.16.6C-V update

The local quality workflow now accepts an ordinary push only to the exact branch `validation/linux-runner-infrastructure`, in addition to the existing `main`, `develop`, and pull-request triggers. The static job checks Bash syntax, LF endings, and the intended non-executable Git mode because runners are invoked with Bash. The matrix fails before pytest if Ubuntu/Bash/`flock` is unavailable and prints skip reasons. Deployment retains the literal-false safeguard and main-only condition.

The Windows test harness now tracks each asynchronous runner/lock holder in a dedicated process session and performs bounded group termination, escalation, reaping, and pipe cleanup on teardown and timeout. All 36 runner cases remain; they still skip on Windows. Ruff, Black, strict MyPy, 338 Finance tests, and the full suite pass (457 passed, 36 skipped). No Linux runtime behavior has been verified.

Read-only public GitHub metadata confirms hosted Code Quality is active, the legacy deployment workflow is active and restricted to `main`, and AI Daily Digest is disabled due to inactivity (its recent scheduled run records are successful). The proposed validation branch is absent and the remote exposes only `main`. The hosted Code Quality definition uses production-named secret references; the proposed snapshot replaces it with synthetic configuration. Hosted Actions policy, branch protection, repository hooks, and app integrations could not be inspected with available unauthenticated access. Therefore workflow-level review shows the branch does not match the legacy deploy trigger, but publication is not fully cleared pending repository-admin confirmation of the inaccessible settings/integrations. No secrets were read and no workflow was triggered. See [Linux infrastructure verification plan](LINUX_INFRASTRUCTURE_VERIFICATION_PLAN.md).

## Validation-branch execution result

Run `47418524365` was triggered by the approved push of `28fbb695678f80769f5dd20b32de16f484e72db2` to `validation/linux-runner-infrastructure`. Python 3.12.16 and Python 3.14.10 each collected 493 tests and reported 491 passed, two failed, zero skipped, and 96% overall coverage. Both failures were in `tests/test_application_runners.py`: a test attempted to create a temporary parent directory that already existed, and another popped absent `AI_PROVIDER` from its synthetic environment. All 36 Linux cases executed; two failed. Dependency installation, `pip check`, and capability preflight passed.

Strict MyPy reported four unused `type: ignore` comments in `tests/test_application_runners.py` (lines 123, 130, 141, 152; `unused-ignore`) while checking 86 files. Ruff and Black passed. Deployment was skipped. The Actions job-log endpoint returned HTTP 403; the available annotations gave only generic exit code 1. No retry or change was made. See the [Linux verification plan](LINUX_INFRASTRUCTURE_VERIFICATION_PLAN.md).

## Phase 1.16.6C-V.5 local correction record

The first CI run remains a failed historical result. The runner tests were corrected only for the observed existing-`tmp_path` parent and optional missing `AI_PROVIDER` setup assumptions. Four stale `type: ignore[attr-defined]` comments were replaced by a test-only dynamic lookup helper for Linux process-group signaling, retaining strict MyPy and platform compatibility.

Local Python 3.14.5 checks now pass Ruff, Black, strict MyPy, and `pip check`. The full suite passes 457 tests and skips the 36 Linux-only runner cases on Windows; Personal Finance passes 338 tests. No workflow, application, runner, dependency, or deployment-gate changes were made. Follow-up CI acceptance requires 493/493 passing with zero skips on each supported Ubuntu runtime and the deployment job skipped.

## Phase 1.16.6C-V.5 second run

Follow-up commit `972bed5d9e03daa2e42230dcebc977649610331d` was pushed as a fast-forward to the existing validation branch. [Run 47421701973](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/47421701973) is for that branch and commit, with event `push`, and the run page reports overall Success. The static quality job is shown successful, the two runtime matrix jobs completed, and the deployment job was skipped.

Detailed job logs were sign-in gated, and the public Actions API rate limit was exhausted. Exact Python versions, pytest totals, zero-skip confirmation, individual runtime step conclusions, and coverage are therefore not verified from available evidence. Do not equate the overall green run with the required 493/493 per matrix leg. The run page and branch-filtered workflow page show no production deployment or delivery run associated with this push. Request per-job summaries from the repository owner before closing Linux verification.

## Phase 1.16.6C-V.6 accepted run evidence

The owner supplied and the project reviewed detailed logs/screenshots for [run 47421701973](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/47421701973), workflow 12, on commit 972bed5d9e03daa2e42230dcebc977649610331d. This is owner-provided evidence, not independent authenticated log retrieval.

- Static quality: SUCCESS. Overall workflow: SUCCESS. Production deployment: SKIPPED.
- Python 3.12.16 on Linux: dependency installation and pip check passed; 493 collected, 493 passed, zero failures/skips; all 36 runner tests passed; capability preflight passed; 97% Python statement coverage (4,275 statements, 148 missed).
- Python 3.14.10 on Linux: dependency installation and pip check passed; 493 collected, 493 passed, zero failures/skips; all 36 runner tests passed; capability preflight passed; 97% Python statement coverage (4,232 statements, 148 missed).
- Personal Finance production statements, Finance entry point, and shared Telegram transport each reported 100% statement coverage; the runner Python test module reported 92% on both runtimes. These figures do not measure shell coverage.

Linux infrastructure verification is **PASS** for GitHub-hosted Ubuntu, and Phase 1.16.6C is complete. The first failed run and correction history remain recorded. Oracle VM execution, deployment, activation, and rollback are not verified. Non-blocking warnings were reported for Google GenAI _UnionGenericAlias deprecation on Python 3.14 and Node.js punycode during setup; no dependency change was made.


## D.2-V.1A

Each required Linux regression leg checks for Git and emits JUnit XML alongside pytest's normal output and coverage. A successful pytest execution with any reported skips fails the job. Publication tests exercise renameat2 directly. The inactive deployment condition is unchanged.


## D.2-V.1B

V.1B adds git --no-lazy-fetch --version to the Linux capability preflight. Full regression execution and JUnit zero-skip enforcement remain required.


## D.2 corrective verification closure

Run 47623140886 passed both Linux legs and both JUnit gates. Deployment was skipped. See the [D.2 closure](EXACT_SHA_PREPARATION_VERIFICATION.md#d2-final-verification-closure). GitHub Actions and Google GenAI deprecation warnings remain non-blocking technical debt.
