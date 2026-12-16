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


## V1.2 Checkpoint 4 readiness

The accepted candidate is `2da85afafbe066762ac08a5b948bd5c4d4ba9214`. [Run 36](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/49796477381) passed static quality and both Linux regression jobs with zero failures and skips. At assessment, local and remote `main` and the VM's clean detached HEAD all resolved to `8bed684c9e66898b05331d20403141ed17af828f`. The release manifest delta is one direct pin, `matplotlib==3.11.2`.

The Ubuntu 24.04.5 LTS VM reported x86_64, glibc 2.39, two CPUs, 952 MiB RAM with 692 MiB available, no swap, and 40 GiB free on the filesystem carrying the checkout and `/tmp`. System and virtual environment both use Python 3.12.3. The approximately 88 MiB venv resolves at the expected prefix and passed `pip check`. All six deployed runtime pins match the installed versions. The project parent, checkout and venv are owned by `ubuntu:ubuntu` with mode 0775. Logs and sibling operations state are 0700, with the owner-only `.env`, operations lock and previous-deployment record at 0600. No lock holder was observed in the snapshot and the dependency writer recovery guard was absent. Cron is active on UTC. The deployment user's AI News and Finance runners are scheduled for 00:30 UTC and 01:35 UTC (06:00 and 07:05 IST).

The Finance cron command and root dotenv both lack a history-path override. The intended default is `/home/ubuntu/projects/.personal-finance-data/market_history.db`, outside the checkout. Its directory and file were both absent. At activation, recheck the effective environment, any cron settings, and the resolved path. Require an external absolute path and a regular, owner-only database with a private parent. Preserve any existing external database and backup before changing releases. Do not initialize the real store as part of smoke testing.

### Operator decision and production preflight

The operator authorized production activation of `f8d35664b24a084339c21e2b10f249cc2407d231` and deferred the outstanding Gold API and Frankfurter clarifications as an operational follow-up. This decision supersedes the earlier project-level requirement to obtain clarification before activating this release. It establishes no provider permission and does not authorize activity prohibited by applicable provider terms. The approved scope covers normal daily retrieval and private Finance reporting, daily SQLite persistence, analytics on accumulated observations, and derived calculations. Historical backfill remains disabled. Normal request frequency and the existing providers and destinations stay in place.

[Run 38](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/49803286586) passed static quality and both Linux regression jobs for the approved SHA on the validation branch. Preflight confirmed a healthy Python 3.12.3 production venv at `8bed684c9e66898b05331d20403141ed17af828f`, a clean checkout, active cron, a free operations lock, no recovery guard or production history database, and verified offline wheel hashes. The current remote main is an ancestor of the candidate.

The operator approved run 38 as exact-SHA quality evidence and waived a separate main-branch quality run for this transition only. The temporary hold applied to the whole Quality and Deployment Gate workflow. No runs were queued or active before promotion. With the workflow verified as `disabled_manually`, main was fast-forwarded to the exact approved SHA. GitHub scheduled no run for that held push. The workflow was restored to `active` after offline verification. No unexpected runs were queued. The workflow and conventional manifest guard were preserved.

### Production activation result

On 16 December 2026 UTC, the VM activated `f8d35664b24a084339c21e2b10f249cc2407d231` under the shared operations lock. The previous venv was copied, compared, and validated with its own interpreter and pip check. The owner-only backup remains at `/home/ubuntu/projects/.ai-news-telegram-bot-state/v12-rollback.bvhgqnRY` and records `8bed684c9e66898b05331d20403141ed17af828f` as the rollback revision. Production history was absent before activation.

The offline installation added only the ten hash-pinned wheels in 23.723 seconds. All original package versions were preserved and production pip check passed before and after activation. The network-blocked smoke passed both application imports, Matplotlib 3.11.2 Agg rendering, bundled font and rupee glyph checks, all three dashboard PNGs, insufficient-history behavior, and the isolated database checks. Rendering took 3.292 seconds, used a peak of 168,476 KiB RSS, and produced commodities, ratio and currency PNGs of 230,211, 162,894 and 145,450 bytes. System available memory was 679,732 KiB before and 695,828 KiB after the transition.

The production history database was initialized with zero observations, schema version 1, a 0700 parent and 0600 database file. SQLite integrity and foreign-key checks passed. The production working tree was clean at the approved SHA. The operations lock was released after verification and scratch cleanup. The .env, runner paths and logs were preserved during activation, and cron remained at 00:30 and 01:35 UTC. The recovery guard was absent.

The single approved live execution used the existing Finance runner. It exited 0 and reported SUCCESS. Commodity retrieval, both currency pairs and history storage were available. Telegram's API accepted the text report; actual operator receipt remains pending confirmation. Graphical delivery was not attempted because first-day history was insufficient. Natural scheduled execution and actual production graphical delivery remain pending operational acceptance. The database contains five scheduled observations (gold and silver USD, gold and silver INR, and the Gold-Silver Ratio) and two published currency references (USD/INR and EUR/INR), one row per instrument, all dated 2026-12-16. Three derived rows passed exact provenance checks with six source links. No synthetic or backfilled observations were added to production. Production SHA, clean status, database integrity and modes, cron, configuration and recovery-guard absence were rechecked after the run. AI News was not executed manually.

### Proposed dependency transition

**Apply the operator decision above to this exact release.** Existing current-price reporting is a separate use from durable daily collection, historical endpoint backfill, and distribution of derived history in Telegram text or images. Confirm with Gold API whether live snapshots and historical records may be retained, for how long, whether they may be used in derived INR/ratio and performance data, and whether raw values or derivatives may be redistributed to the existing Telegram audience. Confirm the contributing institutions for Frankfurter USD/INR and EUR/INR and their equivalent retention, derivative-use and redistribution terms. Any later backfill also needs access permission, attribution, eligible coverage, and publication timing suitable for point-in-time FX associations. Confirm the ongoing redistribution scope of existing current-price reports separately. This candidate's existing Finance cron entry would start persistent collection and, when eligible history exists, historical reporting automatically after activation. The operator has deferred these clarifications for the approved activation scope above. Known applicable restrictions still control the corresponding uses. Leave both existing cron jobs and their configurations in place.

1. Recheck the VM snapshot and record the exact old SHA, owner/modes, `pip list --format=freeze`, and available space. Stage an owner-only wheelhouse outside the checkout for CPython 3.12, Linux x86_64. The ten additions below were found as binary wheels with compatible tags and verified against the PyPI release SHA-256 digests. They total about 39.8 MiB compressed and 129 MiB unpacked before cache and bytecode overhead. The already installed `tzdata==2026.3` satisfies python-dateutil's dependency, so exclude it from the install list. Use no source builds and no upgrades. Allow at least 1 GiB free for staging, environment backup and install overhead. Recheck available memory in the maintenance window since the VM has no swap. As an initial smoke-test budget, allow at least 400 MiB available before the run and investigate a peak above 256 MiB or an elapsed time above 30 seconds before activation.
2. Use existing [offline deployment guard coverage](../../tests/test_deploy_script.py) as evidence that a manifest change is refused. During a separately authorized maintenance window, have the repository operator temporarily pause the workflow and confirm that no deployment jobs are queued or running. Freeze other main pushes and deployment retries. Promote only the identical full SHA that already passed static quality and both Linux jobs by an authorized fast-forward, then recheck remote main before the locked manual transition. If the exact SHA cannot be promoted, obtain quality evidence for the new exact SHA before attempting activation. Resume the ordinary workflow after successful verification or after restoring a coordinated main and VM state. This proposal requires authorization for the workflow hold and promotion. The guard and workflow definitions remain intact.
3. In the authorized window, use the existing owner-only `/home/ubuntu/projects/.ai-news-telegram-bot-state/operations.lock` and take an exclusive lock on the existing inode, for example with Bash `exec 9<>"$state/operations.lock"; flock -x -w 60 9`. Keep it held for backup, installation, validation, exact checkout and any rollback. Verify the state directory and lock types, owners and permissions before opening the lock, then recheck the clean old HEAD and recovery guard under lock. Stop if the guard exists. Do not invoke `deploy.sh` inside the held lock. It would try to take the lock again and still reject the changed manifest.
4. Stage an export of the exact verified target outside the live checkout, using the already verified Git object. Under lock, preserve `.env`, logs, external state and any SQLite history. Take an owner-only copy of the whole `.venv` outside the checkout with `cp -a`, for restoration at its original path. Record the old SHA and capture a backup of any existing external history using SQLite's backup API while the runners are excluded. Install only the reviewed additions into the existing `.venv`. Use the list below as `additions.txt` in the staged directory and the verified files as its wheelhouse.

   ```bash
   .venv/bin/python -B -m pip --isolated --disable-pip-version-check install \
     --no-index --find-links "$wheelhouse" --only-binary=:all: \
     --no-deps --require-hashes --no-cache-dir -r "$staging/additions.txt"
   .venv/bin/python -B -m pip --disable-pip-version-check check
   ```

5. Compare the new package inventory to the preflight inventory and require only the ten additions. Run the offline smoke procedure below against the staged exact target with the conventional interpreter. Before changing live HEAD, recheck authorization, the operator's provider decision and any known restrictions, exact remote `main`, quality results, the guard, and clean state. Perform a one-time operator-controlled detached checkout of that exact SHA under the same lock. Confirm HEAD, clean status, application files, and unchanged configuration/log/state identities. Repeat the offline smoke against the live code before unlocking. Write the old SHA to the existing owner-only rollback record atomically. Normal same-manifest deployments continue through the ordinary workflow. An optional retry after this transition is a same-SHA verification only.
6. Keep the lock if installation, validation or activation fails. Verify or restore the old detached HEAD, move the failed venv aside privately, and restore the backup at the same absolute `.venv` path before running the old interpreter's `pip check` and offline import check. Verify inventories, permissions and the two runner paths before releasing the lock. Never restore production SQLite over a newer valid database just to roll back application code. If the connection drops, re-acquire the lock and inspect the exact HEAD and venv against the recorded old/new states before continuing. Prior to the detached checkout only new packages are installed, so the old revision keeps its original dependencies. Preserve the backup until the approved post-activation checks complete.

Stage the verified set on a connected operator machine with `python -m pip download --require-hashes --only-binary=:all: --no-deps --platform manylinux_2_28_x86_64 --platform manylinux2014_x86_64 --implementation cp --python-version 312 --abi cp312 --dest wheelhouse -r additions.txt`. Transfer only the hash-checked wheelhouse and pin list to the private staging directory during the authorized window.

CPython 3.12 Linux x86_64 additions verified for this assessment:

```text
contourpy==1.4.0 --hash=sha256:875f42444c9cf48d56f724f2637e60d0f73b3b12c9041e1484580a233edf9591
cycler==0.12.1 --hash=sha256:85cef7cff222d8644161529808465972e51340599459b8ac3ccbac5a854e0d30
fonttools==4.69.1 --hash=sha256:b5d90b9fac1989a85661c3e4b2a9d482f98b62b7fdc817178f117a26e7329118
kiwisolver==1.5.1 --hash=sha256:34633ecf50d16187ab8e5528b7a2530f2feb4e23f300db4672538b51cfc5cd38
matplotlib==3.11.2 --hash=sha256:df4f7784aca81a94f254c0a2767d592ee25f407e488f5fa7203e51093fb6ca27
numpy==2.5.5 --hash=sha256:704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507
packaging==26.4 --hash=sha256:81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2
pillow==13.0.0 --hash=sha256:42d63be3af4f9b951b199b0a9d23365d37ab14687e6d77b74940432c8515c4ca
pyparsing==3.3.4 --hash=sha256:908d480b884e4c8418067f47abf4c4a90ac920b2b4e9436d6ca18080337b2dac
python-dateutil==4.0.0 --hash=sha256:a5e246f79eb80475e691bf93862cead98decd8a498cf53ba0516fcdc0f50dc1c
```

### Separately authorized isolated Oracle VM rehearsal

The observed disk and memory allow a short single-process rehearsal during a quiet window. The completed rehearsal is recorded below. Any repeat requires approval covering transferring an archive of accepted implementation `2da85afafbe066762ac08a5b948bd5c4d4ba9214`, the wheelhouse, hash manifest and smoke script into one freshly created owner-only directory under `/tmp`, temporarily installing into a scratch venv there, measuring the run, and deleting that exact scratch directory. It does not authorize production dependency installation or activation. Recheck free disk and available memory before starting because the VM has no swap.

1. Use `umask 077` and `mktemp -d /tmp/finance-v12-stage.XXXXXXXX`. Verify and record its physical path, owner and mode. Transfer the local bundle to that directory over trusted SSH, verify its `SHA256SUMS`, then extract `candidate.tar` into an empty scratch `code` subdirectory as the normal deployment user. Keep caches and output inside the scratch root. Never copy `.env`, logs or any SQLite history from production.
2. Establish a fresh scratch venv with `/usr/bin/python3 -m venv --without-pip "$scratch/venv"`. To reproduce the current dependency baseline without network or development packages, copy only the current CPython 3.12 `site-packages` contents into the scratch venv, including pip. Before running it, reject symlinks or special files in the copied tree, editable installs, and unreviewed `.pth` files that could redirect imports to production. Use the scratch interpreter explicitly, disable user packages, clear inherited Python path settings, and verify `sys.prefix`, pip's import location, and `sys.path` exclude the production venv. Require the preflight package inventory and `pip check` to match the production baseline. Schedule this read-only copy away from cron and production maintenance. Take the shared lock for the copy if needed to rule out a concurrent production deployment. Release it before running the isolated check.
3. Install only the verified wheels into the scratch venv:

   ```bash
   "$scratch/venv/bin/python" -I -B -m pip --isolated --disable-pip-version-check install      --no-index --find-links "$scratch/wheelhouse" --only-binary=:all:      --no-deps --require-hashes --no-cache-dir -r "$scratch/additions.txt"
   "$scratch/venv/bin/python" -I -B -m pip --disable-pip-version-check check
   ```

   Require that the ten additions are the only inventory change. From `"$scratch/code"`, record `MemAvailable` and `du -sk "$scratch"` before and after a single bounded smoke run. Run `timeout 30s env PYTHONPATH="$scratch/code" PYTHONNOUSERSITE=1 FINANCE_SMOKE_TMP="$scratch" "$scratch/venv/bin/python" -B "$scratch/smoke.py"`. Clear inherited Python settings first and use the synthetic settings and Python socket audit inside the script. Confirm the candidate and scratch path before execution. The script prints per-image size and timing, total render time, peak RSS on Linux, and transient cache and database bytes before cleanup. Record the exit status and investigate any nonzero result or exceeded resource budget. Never run either daily entry point.
4. Verify the production SHA, package inventory, schedule and history path are unchanged. Delete only the verified physical scratch directory. No production rollback should be needed because the rehearsal installs nothing into the live venv and never checks out candidate code in the live repository.

### Oracle VM rehearsal results

On 16 December 2026 UTC, the isolated rehearsal passed for the accepted release candidate `b4ed2a9f95b75981a16e248638337eacc851c823`. The SHA256-verified archive contained implementation `2da85afafbe066762ac08a5b948bd5c4d4ba9214`. Their tree differences were documentation only. [Run 37](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/49801491082) passed static quality and Linux Python 3.12 and 3.14 with zero failures and skips.

The private scratch CPython 3.12.3 venv copied the regular production site-packages files without linking to the original. Its interpreter prefix, pip import and search path were verified as isolated. The ten wheel hashes matched and pip installed exactly those additions from the bundle in 23.879 s. Scratch `pip check` passed before and after installation. The smoke denied IPv4 and IPv6 socket creation before application imports in addition to the prepared network audit. It passed the offline imports, Matplotlib 3.11.2 Agg initialization, bundled DejaVu Sans rupee glyph, sequential PNG rendering, empty and first-day handling, partial-history rendering, private SQLite schema initialization, Decimal storage, idempotence, derived input provenance, historical analytics, and backup/restore checks.

| Synthetic dashboard | Dimensions | PNG bytes | Render seconds |
| --- | ---: | ---: | ---: |
| Commodities | 1080 x 1440 | 230,211 | 1.531 |
| Gold-Silver Ratio | 1080 x 1440 | 162,894 | 0.793 |
| Currency | 1080 x 1440 | 145,450 | 0.903 |
| Partial currency | 1080 x 1440 | 118,238 | 0.699 |

The full set of three dashboards took 3.226 s, and all four took about 3.925 s. The overall smoke process took 15.878 s with 175,020 KiB peak RSS. Available memory was 692,372 KiB before rehearsal, 689,636 KiB before smoke, 694,368 KiB after smoke, and 703,904 KiB after cleanup. The scratch venv occupied 260,672 KiB and the workspace occupied 305,464 KiB before and after smoke. The temporary cache and SQLite files accounted for 434,806 bytes during smoke before their context-managed cleanup. The first font-cache build was informational. No unexpected resource pressure, render warnings, missing glyphs, or dependency conflicts were observed.

The exact `/tmp/finance-v12-stage.a2H1nj4n` workspace was removed after verifying that no scratch processes remained. The exclusive operations lock was released. Before and after fingerprints matched for the production venv and protected configuration/state metadata, cron, and logs, with a passing production `pip check` at both points. The working tree stayed clean at detached `8bed684c9e66898b05331d20403141ed17af828f`. Cron stayed active at 00:30 and 01:35 UTC. The recovery guard and production history store remained absent. Production activation still requires provider data-rights clearance and separate deployment authorization.

### Offline rendering and isolated database smoke test

From the staged-readiness export or activated checkout, run the block below with the absolute conventional interpreter. Disable inherited configuration by using only synthetic settings and a scratch font cache. Never invoke the production entry points. Compare `MemAvailable` immediately before and after, and record the printed times, peak RSS and image sizes. The assertions cover the regression-sensitive repository and chart behaviour without retaining generated PNGs.

```bash
umask 077
export PYTHONDONTWRITEBYTECODE=1
grep '^MemAvailable:' /proc/meminfo
smoke_status=0
timeout 30s /home/ubuntu/projects/AI-News-Telegram-Bot/.venv/bin/python -B - <<'PY' || smoke_status=$?
import os, sys, sqlite3, stat
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

def block_network(event, args):
    if event in {"socket.connect", "socket.connect_ex", "socket.getaddrinfo", "socket.sendto"}:
        raise RuntimeError("Network disabled for deployment smoke test")

sys.addaudithook(block_network)
os.environ.update(
    PYTHON_DOTENV_DISABLED="1", BOT_TOKEN="synthetic-token",
    CHAT_ID="-1000000001", PERSONAL_FINANCE_CHAT_ID="-1000000002",
    AI_PROVIDER="gemini", GEMINI_API_KEY="synthetic-key", EMAIL_ENABLED="false",
    MPLBACKEND="Agg",
)

from app import main, personal_finance_main
from personal_finance.application import _read_history
from personal_finance.commodities.feature import AcceptedGoldSilverRatio
from personal_finance.commodities.freshness import QuoteFreshnessAssessment
from personal_finance.commodities.models import CommodityPrice, CommoditySymbol, GoldSilverRatio
from personal_finance.currency.models import CurrencyRate
from personal_finance.dashboards import DashboardData, DashboardKind, DashboardRenderer
from personal_finance.history.observation_factory import GOLD_INR, GOLD_USD, create_daily_observations
from personal_finance.history.provenance import has_valid_provenance
from personal_finance.history.repository import SQLiteMarketObservationRepository
from PIL import Image

checkout = Path.cwd().resolve()
temp_root = os.environ.get("FINANCE_SMOKE_TMP") or ("/tmp" if sys.platform == "linux" else None)
with TemporaryDirectory(prefix="finance-v12-smoke-", dir=temp_root) as temp:
    scratch = Path(temp)
    os.environ["MPLCONFIGDIR"] = str(scratch / "mpl")
    import matplotlib
    from matplotlib.ft2font import FT2Font
    from matplotlib import pyplot

    assert matplotlib.__version__ == "3.11.2"
    assert str(matplotlib.get_backend()).lower() == "agg"
    font = Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"
    assert FT2Font(str(font)).get_char_index(0x20B9)
    database = scratch / "private" / "market_history.db"
    repository = SQLiteMarketObservationRepository(database, repository_root=checkout)
    assert repository.count() == 0 and not database.exists()
    zero = timedelta()
    for index in range(35):
        now = datetime(2026, 10, 1, 1, 35, tzinfo=UTC) + timedelta(days=index)
        day = now.date()
        def quote(symbol, value):
            return CommodityPrice(symbol, value, "USD", "troy ounce", now, "Synthetic metals")

        gold_value = Decimal("3800.0123") + 2 * index
        ratio = GoldSilverRatio(
            quote(CommoditySymbol.GOLD, gold_value),
            quote(CommoditySymbol.SILVER, Decimal("45.0123") - Decimal(index) / 20),
            now,
        )
        accepted = AcceptedGoldSilverRatio(ratio, QuoteFreshnessAssessment(zero, zero, zero, ()))
        batch = create_daily_observations(
            day, now, accepted,
            CurrencyRate("USD", "INR", Decimal("89.01") + Decimal(index) / 50, day, "Synthetic FX"),
            CurrencyRate("EUR", "INR", Decimal("104.25") - Decimal(index) / 50, day, "Synthetic FX"),
        )
        assert repository.save(batch) == 7
        assert repository.save(batch) == 0
        if index == 0:
            first_day = _read_history(repository, batch, report_date=day, collected_at=now)
            assert all(DashboardRenderer().render(kind, first_day) is None for kind in DashboardKind)

    if os.name == "posix":
        assert stat.S_IMODE(database.parent.stat().st_mode) == 0o700
        assert stat.S_IMODE(database.stat().st_mode) == 0o600
    assert repository.count() == 245
    latest = repository.list_observations(GOLD_USD)[-1]
    assert latest.value == gold_value
    inputs = {
        row.selection_key: row
        for kind in DashboardKind
        for instrument in kind.instruments
        for row in repository.list_observations(instrument, include_source_inputs=True)
    }
    derived = repository.list_observations(GOLD_INR)[-1]
    assert derived.source_observations and has_valid_provenance(derived, inputs)
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as source:
        assert source.execute("PRAGMA user_version").fetchone() == (1,)
        assert source.execute(
            "SELECT value_decimal, typeof(value_decimal) FROM market_observations WHERE selection_key=?",
            (latest.selection_key,),
        ).fetchone() == (str(gold_value), "text")
        backup_path = scratch / "backup.db"
        with closing(sqlite3.connect(backup_path)) as backup:
            source.backup(backup)
    restored_path = scratch / "restored.db"
    with closing(sqlite3.connect(backup_path.as_uri() + "?mode=ro", uri=True)) as backup:
        with closing(sqlite3.connect(restored_path)) as restored:
            backup.backup(restored)
            assert restored.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    restored_repo = SQLiteMarketObservationRepository(restored_path, repository_root=checkout)
    assert restored_repo.count() == repository.count()
    assert restored_repo.list_observations(GOLD_INR) == repository.list_observations(GOLD_INR)
    data = replace(_read_history(restored_repo, batch, report_date=day, collected_at=now), synthetic=True)
    renderer = DashboardRenderer()
    start = perf_counter()
    for kind in DashboardKind:
        assert renderer.render(kind, DashboardData(day, {}, {})) is None
        before = perf_counter()
        png = renderer.render(kind, data)
        assert png is not None and len(png) < 2_000_000
        with Image.open(BytesIO(png)) as image:
            assert image.format == "PNG" and image.size == (1080, 1440)
            image.verify()
        print(kind.value, len(png), "bytes", round(perf_counter() - before, 3), "seconds")
        del png
        assert not pyplot.get_fignums()
    print("All renders, seconds:", round(perf_counter() - start, 3))
    print("Transient cache and database bytes:",
          sum(path.stat().st_size for path in scratch.rglob("*") if path.is_file()))
    if sys.platform == "linux":
        import resource
        print("Peak RSS, KiB:", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
PY
grep '^MemAvailable:' /proc/meminfo
test "$smoke_status" -eq 0
```

For an authorized production backup, hold the same lock and use a private backup directory outside the checkout. Open the source with SQLite URI `mode=ro` so an absent source cannot be created, use `Connection.backup`, and verify the copy with `PRAGMA integrity_check`. Check mode 0600. To restore, validate into a temporary sibling file under the private history directory, stop access with the same lock, and replace the database only with explicit restore approval. Preserve the pre-restore database and any sidecars as a set for recovery. Keep deployment and smoke artifacts out of the database directory.
