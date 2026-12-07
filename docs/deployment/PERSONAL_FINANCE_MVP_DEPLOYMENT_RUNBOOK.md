# Personal Finance MVP deployment runbook

## Quality-gated deployment from `main`

The `Quality and Deployment Gate` workflow deploys a `main` push only after
static quality and both Python regression matrix jobs succeed. Deployment
targets that workflow's full `github.sha`; the job checks that `main` still
points to that revision before connecting, and the VM fetches and rechecks the
same `main` SHA before invoking `bash scripts/deploy.sh <full-sha>`. A fixed
production concurrency group serializes deployments without cancelling an
active one. Obsolete queued targets are skipped. Validation-branch pushes,
development pushes, pull requests, and failed quality runs do not deploy.

The deployment job uses the existing `VM_HOST`, `VM_USER`, and `VM_SSH_KEY`
Actions secrets. It also requires `VM_KNOWN_HOSTS`, a multiline OpenSSH
`known_hosts` entry for `VM_HOST` whose host key was obtained and verified
through a trusted administrative channel. The runner uses strict host-key
checking and does not use `ssh-keyscan` as a trust source. Secret values must
never be printed. If `VM_KNOWN_HOSTS` is absent, deployment fails before SSH.

On the VM, the job fetches only `refs/heads/main`, requires the fetched commit
to equal the workflow SHA, and invokes the already-installed conventional
deployment script. That script acquires the shared operations lock, refuses
runtime manifest changes, validates the existing environment, and rolls back
the checkout if post-checkout validation fails. No packages are installed and
neither application pipeline is run as a smoke test. A nonzero SSH or deploy
exit makes the Actions job fail. The existing Finance and AI News cron entries,
configuration, virtual environment, and logs are preserved by the script.

This workflow change is prepared and tested on the validation branch. It does
not deploy there; production deployment begins only after this workflow is
integrated into `main`.

The procedures below document the existing Oracle VM checkout and `.venv`,
including controlled manual recovery and the original rollout record. Normal
future `main` pushes use the quality-gated workflow above. Both paths use the
same conventional deployment script and do not activate the custom release or
dependency installer. Do not run the Finance application as a smoke test.

## Before deployment

1. Confirm the exact full commit SHA has passed static quality and the complete
   Python 3.12 and 3.14 Linux regression jobs, with zero failures or skips.
2. Confirm VM cron is the only production scheduler. The repository no longer
   contains the GitHub Actions digest workflow; verify no stale external
   schedule remains through the approved operations process.
3. During the approved deployment window, verify the VM checkout path and
   current revision, Python 3.12 venv, `pip check`, available disk/memory,
   `.env` ownership/mode, and logs. The recorded VM audit is historical, not a
   substitute for this check.
4. Record the current full Git revision as the rollback target. Preserve the
   root `.env`, `.venv`, and `logs/`. Do not replace or print `.env`.
5. Securely merge the reviewed Finance settings into `.env`, reusing
   `BOT_TOKEN` and retaining existing AI News values. Do not add AI provider
   credentials for Finance. Keep the file owner-only (mode `0600` where the
   application account is the sole reader). Do not put real values in Git.

Proposed initial values, subject to owner approval:

```dotenv
PERSONAL_FINANCE_CHAT_ID=<verified finance destination>
FINANCE_GOLD_SILVER_RATIO_ENABLED=true
FINANCE_GOLD_API_TIMEOUT_SECONDS=10
FINANCE_GOLD_SILVER_MAX_QUOTE_AGE_SECONDS=90
FINANCE_GOLD_SILVER_MAX_TIMESTAMP_SKEW_SECONDS=45
FINANCE_GOLD_SILVER_MAX_FUTURE_TOLERANCE_SECONDS=5
```

The three freshness limits are provisional operational choices, not Gold API
guarantees. `updatedAt` describes provider source-fetch time, not a guaranteed
market observation. Stale quotes continue to produce the existing unavailable
report; do not describe them as market closes.

## Exact-revision deployment and no-send validation

Before either runner is used, `logs/` must be owned by the application account
and must not be group- or world-writable; mode `0700` is the preferred
single-account setting. Any existing runner log file must be a regular,
non-symlink file owned by that account and private from group/other access;
use mode `0600`. The runners create missing log files under `umask 077`.
Check only the runner's named log files, preserve their contents, and do not
recursively change log permissions. The AI News runner uses `cron.log` and
`runner-ai-news.log`; Personal Finance uses `personal_finance.log` and
`runner-personal-finance.log`.

Obtain the approved commit in the VM's local Git object store through the
approved Git access process. Confirm the checkout is clean, then run the
conventional deployment script from the repository root with that full SHA:

```bash
bash scripts/deploy.sh <full-tested-commit-sha>
```

The script verifies the target commit, rejects a dirty checkout or changed
runtime manifest, acquires the same `operations.lock` used by both application
runners, validates the existing Python 3.12 virtual environment and `pip
check`, checks out the requested commit detached, repeats validation, and
records the prior revision at the shared operational-state path. It does not
fetch `main`, install packages, run either application, or change cron. On a
post-checkout validation failure it checks out the previous revision; inspect
the reported rollback result before proceeding.

### One-time bootstrap when the current checkout has an older deploy script

If the current checkout does not contain this exact-SHA script, do not run its
legacy `scripts/deploy.sh`. Fetch the approved target through the normal Git
remote, verify `FETCH_HEAD` is the approved full SHA, and confirm the checkout
is clean and its runtime manifest is unchanged. Extract only the script blob
with `git cat-file blob <sha>:scripts/deploy.sh` into a mode-`0700` temporary
directory outside the repository. Verify the extracted file's `git hash-object`
matches `git rev-parse <sha>:scripts/deploy.sh`, and run `bash -n` on it.

This script resolves the application root as the parent of the directory
containing `BASH_SOURCE[0]`; it has no `APP_ROOT` override and sources no
project helper. To preserve that resolution while keeping the script contents
outside the checkout, create a temporary symlink with a unique name in the
existing repository `scripts/` directory pointing to the extracted file.
Temporarily append only that anchored symlink path to `.git/info/exclude`,
after saving the original exclude file outside the checkout. Verify Git reports
a clean worktree and `git check-ignore` recognizes the symlink. Invoke the
symlink from the repository root with the exact target SHA. Do not acquire the
operations lock in the wrapper: the candidate script acquires the shared lock
itself, and an outer exclusive lock would self-deadlock. The candidate checks
its computed repository root before checkout and performs its normal
configuration, venv, manifest, writer-guard, rollback, and lock checks.

After the candidate exits, remove the symlink, restore the original
`.git/info/exclude` byte-for-byte (or remove the temporary exclude file if none
existed), remove the extracted script and temporary directory, then verify the
deployed SHA and a clean worktree. Keep a separately secured `.env` backup
outside the repository before any configuration edit. If post-deployment
validation fails, use the deployed candidate script to restore the recorded
previous SHA, then restore `.env` from that backup. This bootstrap is a
one-time operator procedure; it does not add a permanent utility or change the
tracked deployment script.

For each no-send check, acquire the same shared lock used by the runners. From
the repository root, validate imports without invoking either entry point:

```bash
flock -x ../.ai-news-telegram-bot-state/operations.lock .venv/bin/python -B -c 'import app.main; import app.personal_finance_main'
```

Validate Finance configuration without sending a report:

```bash
flock -x ../.ai-news-telegram-bot-state/operations.lock .venv/bin/python -B -c 'from dotenv import load_dotenv; from pathlib import Path; load_dotenv(Path(".env"), override=False); from personal_finance.settings import load_personal_finance_settings; load_personal_finance_settings()'
```

These commands import or validate configuration only. Do not use
`python -m app.main` or `python -m app.personal_finance_main` as a health check;
both are live application commands.

## Rollback, live run, and scheduling

If deployment or no-send validation fails, keep Finance unscheduled and read the
recorded previous full SHA from
`../.ai-news-telegram-bot-state/previous-deployment.sha`. Verify it, then run
`bash scripts/deploy.sh <previous-full-sha>`; the script obtains the shared
lock and applies the same clean-checkout, environment, and rollback checks.
Code rollback does not revert `.env`. If Finance must also be disabled, remove
only the Finance-specific keys listed above through the approved configuration
process; preserve `BOT_TOKEN`, `CHAT_ID`, and all other AI News settings.
Retain logs for diagnosis.

The approved first live Finance run completed on 2026-12-07 10:11:58–10:12:02
UTC (15:41:58–15:42:02 IST), with runner exit 0, feature status `AVAILABLE`,
application status `SUCCESS`, and Telegram API acceptance. The operator
confirmed receipt in the Finance channel. The application log did not expose
quote ages or the ratio value. No automatic retry was performed.

After that confirmed delivery, one Finance cron entry was installed at
`35 1 * * *` (01:35 UTC / 07:05 IST), invoking the absolute production path
`/bin/bash /home/ubuntu/projects/AI-News-Telegram-Bot/scripts/run_personal_finance.sh`.
The existing AI News entry remains `30 0 * * *` (00:30 UTC / 06:00 IST).
The updated user crontab was backed up outside the repository in a private
owner-only directory and file before installation. For schedule rollback,
restore that saved crontab or remove only the Finance line; retain the AI News
entry. The runner handles its own logs, so the cron entry adds no redirection.

The next expected executions are 2026-12-08 00:30 UTC / 06:00 IST for AI News
and 2026-12-08 01:35 UTC / 07:05 IST for Finance. Cron activation is verified;
the first naturally scheduled executions and their logs are still pending
verification. Do not manually run either application as a schedule check.

Production checkout remains at the verified delivery revision. The one-time
bootstrap procedure and the required `logs/` mode `0700` and existing log mode
`0600` correction are recorded above. Finance thresholds were approved and
applied as documented earlier. Gold API redistribution permission has not
been established; the operator deferred clarification until after the first
private report, so it remains an outstanding consideration for ongoing
automated distribution. Advanced dependency and release infrastructure
remains deferred and inactive.
