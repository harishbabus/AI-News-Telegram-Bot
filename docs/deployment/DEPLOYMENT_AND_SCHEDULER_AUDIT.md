# Deployment and scheduler audit

Audit date: 2026-12-04. This is a read-only review of local workflow definitions and the existing VM deployment/scheduler state. No workflow was triggered, no Git remote was fetched or changed, and no production files, packages, configuration, services, or schedules were modified.

## Scope and method

Local GitHub Actions YAML, shell scripts, cron template, dependency declarations, and deployment documentation were inspected. The previously authorized SSH alias was used with strict host-key checking; the remote identity was checked before read-only inspection. Deployed shell scripts were compared with local files using SHA-256 hashes. Cron output was limited to schedule fields; command text and dotenv values were not displayed. GitHub workflow enablement and run history were not queried, so repository definitions are not proof that workflows are enabled on GitHub.

## Existing deployment architecture

Three separate workflows are defined:

| Workflow | Trigger and purpose | Runtime / checks | Deployment or delivery |
| --- | --- | --- | --- |
| `Code Quality` (`quality.yml`) | Push to `main` or `develop`; pull request | Python 3.14; installs runtime and dev requirements; Ruff, Black check, MyPy, pytest with coverage | No deployment step. Test job receives secret names `BOT_TOKEN`, `CHAT_ID`, `AI_PROVIDER`, `GEMINI_API_KEY`, and `OPENAI_API_KEY`. |
| `Deploy to Oracle VM` (`deploy.yml`) | Push to `main` | No checkout, Python setup, or quality check in this job | SSH action `appleboy/ssh-action@v1.2.0`; secret names `VM_HOST`, `VM_USER`, `VM_SSH_KEY`; invokes the VM deployment script. |
| `AI Daily Digest` (`daily.yml`) | Scheduled cron `30 0 * * *`; manual `workflow_dispatch` | Ubuntu runner; Python 3.12; installs runtime requirements | Runs `python3 -m app.main` with secret names `BOT_TOKEN`, `CHAT_ID`, `AI_PROVIDER`, `GEMINI_API_KEY`, and `OPENAI_API_KEY`. This can deliver AI News independently of VM cron if enabled. |

The quality and deploy workflows are independent. There is no `needs` dependency, shared concurrency group, conditional quality gate, explicit workflow/job timeout, or retry configuration in these workflow files. Thus, a push to `main` is defined to trigger both quality CI and deployment, but deployment is not gated on quality success. Pull-request quality checks exist in YAML; branch-protection enforcement is NOT VERIFIED. Whether any workflow is enabled and its recent run history are NOT VERIFIED without GitHub-side evidence.

A manual dispatch of `AI Daily Digest` can also run AI News. The daily workflow's schedule remains in the repository despite documentation that says VM cron is the scheduler of record.

## Deployment lifecycle and impact

The deploy workflow connects over SSH, changes to the existing repository, and calls `bash scripts/deploy.sh`. The script uses `set -e`, changes to the repository, runs `git fetch origin`, then `git reset --hard origin/main`, activates the existing `.venv`, and runs `pip install -r requirements.txt`.

These are production-mutating commands; they were inspected, not executed. The hard reset can discard tracked local changes. It does not itself remove untracked paths such as an ignored root dotenv file. Dependency installation failure stops the script after the checkout has already been reset, and the workflow should report the nonzero SSH command result. There is no rollback or health check. Deployment changes the live working tree in place; it is not atomic and can expose a partially updated version. It does not create or rewrite dotenv configuration, edit execution scripts, alter cron, or start the application. The existing venv is reused.

Since the workflow is triggered by a push to `main`, pushing Checkpoint 4 to GitHub would, if the workflow is enabled and its secrets/connection work, automatically run this deployment path. Quality failure would not prevent that separate workflow from deploying. Checkpoint 4 adds the Finance entry point but no Finance schedule; AI News cron would continue to invoke `app.main`. The push would also deploy the shared Telegram transport changes. These include stricter Telegram API success validation, disabled redirects, disabled Requests environment overrides, and sanitized failure logging. Proxy-dependent AI News operation therefore requires verification before deployment. This audit did not push or establish actual deployment success.

## Production script comparison

The deployed SHA-256 hashes matched the local repository for `scripts/deploy.sh`, `scripts/run.sh`, and `scripts/cron.txt`. The VM checkout was clean at the previously observed ancestor commit. The deployed scripts are owned by the application/deployment account and have mode `0664`; they are invoked with `/bin/bash` or `bash`, so an executable bit is not required for these paths. No production-only script difference was identified in the compared files. Files outside the repository were not exhaustively searched.

`run.sh` uses `set -e`, appends stdout and stderr to `logs/cron.log`, prints a start marker, changes to the repository directory, activates `.venv`, and invokes `python3 -m app.main`. The activated venv supplies the Python executable through `PATH`; the script does not use a literal interpreter path. A failed command exits before the finish marker and propagates a nonzero status to cron. Cron output is captured by the same appended log. The log is not known to be rotated, so unbounded growth is possible. No lock or overlap guard is present.

The deployment workflow's remote login and cron run as the same application account. The repository-root `.env` is owned by that account and ignored by Git. The deploy script neither creates nor changes its ownership or mode. Cron runs as the account that owns the crontab, which is also the dotenv owner. Whether another local account needs configuration access is NOT VERIFIED. The observed mode `0664` is group-writable and readable by other local users; this is an exposure risk, not evidence of credential compromise. Mode `0600` is appropriate if only this account should read the file, subject to confirming no deliberately authorized group consumer. Correcting mode requires a separately approved production change.

## Configuration and network settings

The existing `.env` is manually maintained or supplied outside the inspected deploy script; the exact maintenance process is NOT VERIFIED. Deployment preserves it as an ignored local file and does not source or print it. The workflow supplies AI News values through Actions secrets for the Actions-run digest; VM cron inherits the VM process environment and the AI News import path loads the repository dotenv according to existing application behavior. Finance's entry point explicitly selects the repository-root dotenv file, but Finance variables are not verified present.

No proxy or CA-bundle initialization is present in the inspected workflow or shell scripts. The Phase 1.16.1 inventory found no proxy variable names in the interactive SSH environment or crontab; dotenv contents were not inspected. Proxy and custom CA configuration in dotenv or another external source remain NOT VERIFIED. Shared Requests transport uses `trust_env=False`, so it does not use Requests environment proxy, `.netrc`, or environment CA-bundle overrides. Direct outbound connectivity was not tested. This is a deployment compatibility check, not a conclusion that direct egress works.

## AI News schedule and timezone

The VM uses UTC, cron service is active, and the user crontab has an entry at `30 0 * * *`. No `CRON_TZ` or `TZ` override was found in the inspected user crontab or inspected system cron environment files. The sanitized command targets the existing `scripts/run.sh` runner. It executes as the crontab owner, changes to the repository directory, activates `.venv`, and logs appended stdout/stderr to `logs/cron.log`. There is no lock. The configured time is **00:30 UTC / 06:00 IST daily**.

The GitHub Actions YAML independently defines `30 0 * * *`. GitHub schedule interpretation is UTC. The same `AI Daily Digest` workflow also supports manual dispatch. Repository docs describing VM cron as the scheduler do not override the YAML definition. Workflow enabled status and recent Actions executions were not verified. VM log metadata and sanitized aggregate counts from Phase 1.16.1 show recent runner start/finish and send-related records, but do not identify every dispatcher or prove Telegram acceptance.

The proposed Finance time is **07:05 IST = 01:35 UTC**, cron expression `35 1 * * *` on a UTC host. This is 65 minutes after the configured 06:00 IST AI News time, not five minutes. No Finance schedule is configured. A five-minute spacing premise does not match the documented proposal. In either case, no measured duration evidence establishes that a fixed separation prevents overlap.

### Scheduler ownership matrix

| Scheduler | Application | Defined schedule | Effective IST | Execution / configuration | Enabled and evidence | Duplicate risk |
| --- | --- | --- | --- | --- | --- | --- |
| VM user cron | AI News | `30 0 * * *` | 06:00 daily | Existing VM venv, repository runner, root dotenv behavior | Cron service active and job configured; sanitized log shows runner records, not confirmed delivery | Can overlap Actions schedule, manual run, another cron invocation, or deployment. |
| GitHub Actions `daily.yml` | AI News | `30 0 * * *` | 06:00 daily (UTC schedule) | Hosted Ubuntu, Python 3.12, Actions secrets | Workflow definition present; enabled status and run history NOT VERIFIED | If enabled, scheduled invocation matches VM cron exactly. Manual dispatch adds another path. |
| Proposed future Finance cron | Personal Finance | `35 1 * * *` (proposal only) | 07:05 daily | Intended VM execution; not configured | NOT APPLICABLE / not enabled | 65-minute nominal gap from AI News; overlap still possible if runs are long or delayed. |

There is no evidence establishing one authoritative active AI News scheduler. Recommend choosing one production owner and disabling or removing the other only in a separately approved scheduling phase.

## Concurrency, overlap, and resource implications

There is no `flock`, application mutex, Actions concurrency group, or deployment coordination. VM cron, a manually dispatched Actions run, manual SSH execution, repeated cron invocation, and deployment can overlap. Deployment resets files in place and installs packages into the same venv while a scheduled process may be running. No lock prevents mixed-version reads or package mutation during execution.

Available logs did not provide reliable start-to-finish duration measurements. The prior sanitized summary had nine start and nine finish markers in the sampled runner output, but line counts do not establish elapsed duration or concurrent executions. The proposed 07:05 IST Finance time has a nominal 65-minute separation; this cannot be called sufficient without duration evidence and duplicate scheduler ownership resolution.

The VM inventory showed two CPUs, about 952 MiB RAM, around 669 MiB available at inspection, no swap, and ample disk. The Finance workload is expected to be small, but this is an estimate. There are no measurements of peak AI News memory, Finance memory, pip installation memory, or concurrent processes. Concurrent LLM and deployment activity could pressure memory; do not infer safety from a single available-memory sample. Independent application locks and deployment coordination should be considered in Phase 1.16.6, not added here.

## Exit codes, failure visibility, and retries

Both shell scripts use `set -e`; direct command failures stop the script. `run.sh` therefore propagates Python's nonzero exit status to cron, and does not print its finish marker after failure. Cron output is appended to the application log, but no explicit alerting or structured exit-code record is configured. The daily Actions workflow's final Python command should make the job fail on a nonzero process status. The SSH deployment action should fail if the remote script exits nonzero. The deploy script can nevertheless have already reset the repository before a later pip failure. No automatic retry policy is present in the inspected scripts/workflows.

AI News currently does not reliably encode all delivery failures in its process exit status: its caller ignores the Telegram sender Boolean, as documented in the architecture. Thus a logged delivery failure may still leave a successful process status. No Finance script exists yet. A future Finance runner must preserve the application exit code, log the sanitized status, and make status observable to its scheduler. In particular, code `3` (degraded report accepted by Telegram) must not trigger an automatic rerun or second delivery. The complete Finance contract is 0 for SUCCESS/SKIPPED, 1 for delivery failure, 2 for configuration error, 3 for DEGRADED, and 4 for unexpected ordinary failure.

## Logging and rollback

VM scheduled output is appended to the sanitized path `logs/cron.log`. It includes start and finish markers from the wrapper and application output; stderr is redirected with stdout. The existing log metadata was reviewed in Phase 1.16.1 without revealing raw contents. No log rotation policy was identified in the inspected repository configuration. Scheduled versus manual executions may be inferred only weakly from wrapper markers; there is no structured run ID or explicit exit-code field. Deployment output is available through the Actions job when enabled, but actual run history is NOT VERIFIED. Recommend separate Finance operational logs with rotation, sanitized run status, and clear scheduler source, subject to a later approved design.

The deployed commit is identifiable and older history is locally available in the VM clone, so a prior revision may be recoverable. No tested rollback automation exists. The deploy script always resets to `origin/main`, so it is not itself a version-pinned rollback mechanism. Root dotenv is ignored and is not reset by the shown script; configuration can survive a code rollback, but this was not tested by performing one. Dependency rollback may require restoring the prior requirements and environment. Scheduler changes would require separate rollback. A future rollback proposal should record the known-good commit, stop or disable the affected schedule by approved procedure, restore code and compatible dependencies, verify configuration ownership/mode without exposing values, then perform a separately authorized controlled validation. This proposal is not tested.

## Checkpoint 4 deployment impact

If Checkpoint 4 is pushed to `main`, the repository definition triggers deployment independently of quality CI. If the deploy workflow is enabled and credentials work, it will fetch and hard-reset the VM checkout to `origin/main`, reuse the existing venv, and install the unchanged runtime requirements. It does not create a Finance schedule or run Finance directly. Existing AI News cron continues to call `app.main`; shared Telegram transport changes therefore affect its AI News delivery path after deployment. The root dotenv is preserved by the inspected script, but its permissions and Finance contents need separate correction/verification. Deployment can overlap AI News execution and is non-atomic. This is not evidence that pushing is safe or that deployment will succeed. Do not push until blockers and deployment controls are resolved.

## Deployment and scheduler compatibility matrix

| Area | Status | Evidence and action |
| --- | --- | --- |
| GitHub workflow triggers | ACTION REQUIRED | YAML defines main push deployment, main/develop quality, PR quality, scheduled AI News, and manual digest dispatch. GitHub-side enablement remains NOT VERIFIED. |
| Quality gating | ACTION REQUIRED | Deploy has no `needs` or quality condition; branch protection is NOT VERIFIED. Establish required checks before deployment. |
| Automatic deployment | ACTION REQUIRED | Push-to-main trigger is defined; GitHub enabled status and latest run history NOT VERIFIED. |
| Remote Git update strategy | ACTION REQUIRED | `fetch` + `reset --hard origin/main`; tracked local edits can be discarded and update is in-place. |
| Virtual environment reuse | PASS (inventory) | Existing venv reused; package inventory passed `pip check`. Finance Linux execution is not verified. |
| Dependency installation | ACTION REQUIRED | Runtime `pip install` occurs after reset and may leave updated code with failed dependency installation; no rollback. |
| Dotenv preservation | PASS (script behavior) | Deploy script does not touch ignored root `.env`; Finance configuration presence not verified. |
| Dotenv ownership | PASS (observed account alignment) | File and cron/deployment account ownership matched in inventory; no other legitimate reader was established. |
| Dotenv permissions | ACTION REQUIRED | Observed mode `0664`; use `0600` if only the application account needs access, via a separately approved change. |
| Proxy compatibility | NOT VERIFIED | Scripts/crontab did not configure proxy; dotenv was not inspected and direct egress not tested. Requests `trust_env=False` bypasses env proxy/netrc/CA settings. |
| VM AI News cron | PASS (configured) | Active cron service and configured daily `00:30 UTC / 06:00 IST` job; delivery success is not established by schedule alone. |
| Actions AI News schedule | NOT VERIFIED | YAML schedule at 00:30 UTC and manual dispatch exist; GitHub enabled state/run history unavailable in this read-only scope. |
| Scheduler ownership | ACTION REQUIRED | Both mechanisms can run AI News; choose one authoritative scheduler. |
| Duplicate execution risk | ACTION REQUIRED | Same scheduled minute plus manual dispatch; Actions activity unknown. |
| Application/deployment overlap | ACTION REQUIRED | No lock or deploy coordination; file reset and pip install can overlap a run. |
| Application locking | ACTION REQUIRED | None observed; evaluate app/deploy coordination in Phase 1.16.6. |
| Exit-code propagation | ACTION REQUIRED | Shell `set -e` propagates direct failures, but AI News ignores sender Boolean and cron has no explicit alert/status record. Preserve Finance exit codes and do not retry code 3. |
| Logging and rotation | ACTION REQUIRED | Append-only wrapper log; no rotation policy found in inspected files. Add bounded, sanitized observability in a later approved design. |
| Rollback readiness | ACTION REQUIRED | Commit is identifiable but no tested, version-pinned rollback procedure exists. |
| Future Finance schedule | NOT APPLICABLE | No job configured; proposal is 07:05 IST / 01:35 UTC only. Requires separate approval and scheduler ownership decision. |

## Confirmed blockers, unverified items, and actions

**Production activation blockers:** insecure `.env` mode `0664`; Checkpoint 4 is not deployed or runtime-tested on Linux; Finance values and thresholds are not verified; actual Finance destination and bot permissions are unknown; provider freshness and redistribution decisions remain open; scheduler ownership/overlap, proxy compatibility, Finance exit-code monitoring, deployment coordination, and rollback are unresolved.

**Not verified:** GitHub Actions workflow enablement/history and branch protection; configuration values/mechanism without reading them; dotenv permission consumers; proxy/direct egress; deployment or cron recent success beyond sanitized aggregate evidence; measured application durations/resources; Telegram acceptance; tested rollback.

Recommended future actions, each requiring its own approved scope: restrict dotenv to the intended account (usually mode `0600`); establish a single AI News scheduler; make deployment quality-gated and atomic or otherwise recoverable; coordinate deployment with running jobs; verify direct egress/proxy requirements; add controlled Finance exit-code and sanitized logging visibility; decide lock/overlap handling; define and rehearse rollback; validate Finance runtime on the VM before adding a schedule.

## Proposed future deployment architecture

For later review: require successful quality checks before a protected deployment job; deploy a pinned commit rather than an implicit latest branch ref; preserve a restrictive external dotenv file; prepare an isolated release and dependencies before switching the active version; coordinate or lock scheduler executions during cutover; run a safe health/validation check that does not send messages; record commit, status, and sanitized operational logs; and keep an explicit rollback target. Select one authoritative AI News scheduler and add Finance only after destination, threshold, freshness, proxy, and exit-code decisions are approved. This is a proposal, not an implemented or tested design.

**Phase 1.16.2 conclusion:** local and deployed shell scripts match, the VM cron is configured for AI News at 06:00 IST, and the Actions YAML defines a second capable 06:00 IST path whose enabled status is unknown. Push deployment is independent of quality checks and updates the live checkout in place. Production deployment and scheduling remain unapproved. Ready for **Phase 1.16.3 - Gold API Production Suitability and Freshness Assessment**.
