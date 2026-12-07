# Personal Finance MVP deployment runbook

This runbook is for a separately approved, manual deployment of an exact commit
that passed the consolidated hosted quality workflow. It uses the existing
Oracle VM checkout and `.venv`; it does not activate the custom release or
dependency installer. Do not run the Finance application until the live-run
step is separately approved.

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

After separate authorization, execute exactly one Finance run with an operator
present and verify the sanitized outcome and Telegram acceptance. Exit code 3
means a degraded report may already have been delivered; do not automatically
retry it. Keep cron disabled if delivery status is ambiguous.

Only after successful live delivery and separate schedule approval, add the
Personal Finance runner to the VM crontab at `35 1 * * *` (01:35 UTC / 07:05
IST). Preserve the AI News entry at `30 0 * * *`. Verify one scheduled
execution, its exit status and Finance log entry, and confirm no duplicate
Actions scheduler remains. Roll back scheduling by removing only the Finance
cron entry; leave AI News unchanged.

The VM audit previously recorded the AI News cron, Python 3.12.3, x86_64, an
existing venv, and matching runtime pins. The later configuration audit
recorded `.env` mode `0600`. These are historical observations and must be
rechecked during the approved deployment window. Gold API thresholds,
redistribution terms, actual message delivery, proxy/egress behavior, and
rollback rehearsal remain operational approval items.
