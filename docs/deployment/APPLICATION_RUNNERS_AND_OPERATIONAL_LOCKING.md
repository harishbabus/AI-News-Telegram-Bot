# Application runners and operational locking

**Phase:** 1.16.6C
**Status:** runner implementation and GitHub-hosted Linux runtime tests passed; Oracle VM runtime verification remains pending.
**Production deployment and activation:** not approved.

## Execution architecture

`scripts/run.sh` remains the AI News entry point and invokes `python -m app.main`. `scripts/run_personal_finance.sh` invokes `python -m app.personal_finance_main`. Both source the small `scripts/runner_common.sh` helper, which owns shared path validation, `flock`, logging, signal forwarding, and exit handling. The runners do not source dotenv files, load application settings, or supply application configuration.

The scripts are invoked explicitly through Bash, preserving the existing cron form (`/bin/bash .../scripts/run.sh`). The current checkout layout remains supported. By default, the application root is derived from the runner file location, not the caller's working directory. `APP_ROOT` may point to another valid checkout or a future stable `current` symlink. Relative `APP_ROOT` values are resolved from the caller's current directory; relative interpreter and operational directory overrides are resolved from `APP_ROOT`.

## Operational paths

| Purpose | Default | Optional override |
| --- | --- | --- |
| Application root | Parent of `scripts/` | `APP_ROOT` |
| Python interpreter | `$APP_ROOT/.venv/bin/python` | `APP_PYTHON` |
| Shared state directory | Sibling `.ai-news-telegram-bot-state` beside the logical application root | `APP_STATE_DIR` |
| Shared lock | `$APP_STATE_DIR/operations.lock` | No per-app lock override |
| Application logs | `$APP_ROOT/logs` | `APP_LOG_DIR` |
| AI News output | `cron.log` | Not independently overridden |
| Finance output | `personal_finance.log` | Not independently overridden |
| Runner event logs | `runner-ai-news.log` and `runner-personal-finance.log` in the log directory | No per-app lock override |

Both runners use the same `operations.lock` in the resolved state directory. With a future `current` symlink root, the default state path derives from the logical parent of that stable path, so it does not follow the symlink into a replaceable release. The deployment configuration must keep that root spelling stable, or set the same explicit `APP_STATE_DIR` for both runners and deployment. There is no `cwd`, application-name, or release-SHA component in the lock identity.

`APP_PYTHON` must identify an executable file. The runner never falls back to `python`, `python3`, or another global interpreter. The default works with the existing checkout's `.venv`; future release-matched virtual environments can be selected through `APP_PYTHON` by stable runner configuration. No release directories are introduced in this phase.

## Shared lock behavior and file descriptors

The runner requires Linux and util-linux `flock`, opens the stable lock file once, and requests an exclusive advisory lock for at most 60 seconds by default. `RUNNER_LOCK_WAIT_SECONDS` is a validated operational override, useful for short deterministic tests; it is not set by the runner. A lock conflict returns 75. Missing `flock`, invalid paths, unsafe ownership/modes, or non-contention lock errors return 78. An unlocked existing lock file is normal and does not block execution.

The runner's lock descriptor remains open while the application process runs. The application child inherits it, so killing only the runner cannot release the lock while that child still holds the descriptor. On normal application exit, the runner logs the outcome and exits, closing its descriptor. On SIGINT, SIGTERM, or SIGHUP, the runner forwards the signal to its direct child, waits for it, logs the interruption, and exits 130, 143, or 129 respectively. Kernel process cleanup releases descriptors after abrupt process death. There is no stale-file deletion or lock-file replacement.

The lock is advisory and only coordinates callers using these runners or a future deployment implementation that uses the same file and convention. Direct `python -m ...` invocation bypasses it. A runner must not invoke another runner while holding the lock; deployment must acquire the descriptor once and must not nest a runner lock acquisition. Independently daemonized descendants are outside the direct-child signal guarantee; any descendant retaining the descriptor also retains the lock until it exits.

## Permissions and preflight

The runner sets `umask 077` before creating operational directories/files. New state and log directories are private to the execution account; new lock and log files are owner-only. The state directory, lock, and existing log files must be owned by the effective execution UID and have no group/other permission bits. Existing paths are never chmoded, chowned, truncated, unlinked, or replaced. An existing unsafe path causes a sanitized exit-78 preflight failure and requires a separately authorized permission correction. The log directory must be writable/searchable; application log files remain separate and append-only.

Preflight verifies Linux/Bash tools, the selected application root and module file, executable interpreter, state/log locations, lock file type and access, and log destinations before Python starts. It does not validate Finance secrets or AI News settings; the Python application owns those errors. Diagnostics contain only a category and application identifier, never path values, environment data, credentials, destinations, or reports.

## Logs and exit codes

Application stdout and stderr are appended to separate application files. AI News continues to append to `logs/cron.log`, preserving the existing output history. Finance appends to `logs/personal_finance.log`. Runner lifecycle events are separate UTC records in the two `runner-*.log` files and include application, module, start/finish, elapsed seconds, lock contention, preflight category, and final status. No command tracing is enabled. The application output itself is preserved; this is not a general log-redaction layer.

Preflight or lock infrastructure errors map to runner-only statuses 78 and 75. Once launched, the Python status is returned unchanged, including Finance 0–4 and other nonzero statuses. No status triggers an automatic retry. In particular, Finance status 3 can mean its unavailable-data report was accepted already. AI News exit 0 does not prove Telegram or email delivery succeeded because the existing AI News entry point has separate delivery-result limitations.

Failure to prepare or open the operational log before application launch returns 78 without starting the app. A start-record failure also prevents launch. If the final runner record cannot be appended after the application completes, the runner emits a sanitized stderr diagnostic but preserves the known application exit status. Application log redirection is opened before launch; a preflight failure prevents execution if that open fails.

## Scheduler and manual execution

The existing VM cron entry continues to call `run.sh` through `/bin/bash` at `30 0 * * *` (06:00 IST on the audited UTC host). This phase does not alter `scripts/cron.txt` or production cron. Once separately approved, the Finance runner can be added at the proposed `35 1 * * *` (07:05 IST) through a controlled scheduler migration. The GitHub Actions AI News schedule/manual route remains unchanged pending that migration. Manual executions must use the same runners; invoking Python directly bypasses locking and runner logs.

## Future deployment contract

The Phase 1.16.6D deployment process must use the same `APP_STATE_DIR/operations.lock` identity, exclusive flock convention, and one descriptor held through candidate activation/rollback finalization. It waits at most 600 seconds and returns 75 on contention; infrastructure setup errors return 78. Applications wait 60 seconds by default. The lock must be external to replaceable release directories, must not be removed during deploy or rollback, and must not be reacquired by nested scripts. Release switching, stale-SHA rejection, candidate environments, and rollback are not implemented here.

## Offline tests and platform verification

`tests/test_application_runners.py` uses temporary paths containing spaces, synthetic executable interpreters, and dummy module files. It does not import or execute either real application and makes no network requests. The Linux-only tests cover both entry points, separate append logs, status preservation, preflight categories, one shared lock, same-app and cross-app overlap, contention with a deployment-style lock holder, acquisition after release, lock-file identity, failure cleanup, signal forwarding, child descriptor inheritance, file modes, and secret-marker absence.

At implementation time the development host was Windows and WSL was not installed; no Bash/flock or ShellCheck binary was available locally. Therefore Linux tests are capability-skipped here and must run in the existing Ubuntu Actions runtime matrix. This is not Linux concurrency verification. Shell syntax was reviewed but not executed by Bash locally. The scripts retain non-executable Git mode and are intended to be called explicitly with `/bin/bash`, as the existing cron entry does.

Local Python 3.14 validation passed: Ruff, Black, strict MyPy, `pip check`, all 457 existing tests, and all 338 Personal Finance tests. The focused runner test module collects 36 Linux-only cases; all are skipped on Windows for the missing Linux Bash/flock capability. The full run reported 91% overall statement coverage because the skipped Python test module itself is included in the repository-wide coverage total; application source coverage is 93% and Personal Finance coverage is 100%. These are Python coverage figures only and do not measure shell coverage. The tracked `.coverage` file was preserved by writing coverage data to a separate file. The pre-existing Gemini SDK deprecation warning remains.

## Remaining operational risks and acceptance

- Production paths, directory ownership/modes, interpreter location, and existing log-file modes must be checked before cron adopts the runners. The runner will refuse unsafe existing operational files rather than silently changing permissions.
- The existing AI News log's current production mode was not inspected in this phase; an unsafe existing mode may require a separately approved correction before the new preflight will run.
- Advisory locks do not protect direct Python execution or non-cooperating deployment/manual commands.
- Lock contention can miss a scheduled report; there is no retry or queue.
- Existing application output may contain content not controlled by runner logging; log retention/rotation remains deployment work.
- Linux tests, signal behavior, and flock descriptor inheritance remain pending Ubuntu CI execution.
- Production cron, hosted Actions, deployment, Finance settings, and external services were not touched.

## Phase 1.16.6C-V test cleanup update

The runner infrastructure tests now use dedicated subprocess sessions and tracked teardown so failures and timeouts terminate only test-owned process groups, escalate when needed, reap leaders, and close captured pipes. The signal-forwarding and child-descriptor tests clean up descendants even if assertions fail. The test count remains 36. Local Windows execution reports all 36 skipped because Linux Bash and `flock` are unavailable; Ubuntu execution is still required.

No production runner behavior changed. This update does not resolve production adoption checks for log ownership/modes, shared-state path ownership, VM `flock`, cron compatibility, or versioned-release lock stability.

## Linux CI verification status

The validation run failed. Python 3.12.16 and Python 3.14.10 each executed all 36 runner tests with zero skips; 34 passed and two failed due to test fixture setup assumptions (an already-existing temporary parent directory and an absent synthetic `AI_PROVIDER` key). Each full suite reported 491 passed, two failed, zero skipped, and 96% overall coverage. Strict MyPy reported four unused type-ignore comments in that test module. The test failures do not by themselves establish runner behavior defects. Linux runner verification is not accepted until failures are diagnosed, approved corrections are made, and a qualifying run passes.

## Phase 1.16.6C-V.5 test corrections

No production runner changed. The Linux test suite now tolerates the already-created `tmp_path` parent and removes `AI_PROVIDER` with a default so absence is established without a `KeyError`. The four stale ignores on process-group APIs were removed; a narrowly scoped test helper uses dynamic attribute lookup for Linux-only `killpg` and signal constants and raises a clear infrastructure error if unavailable. Strict MyPy passes locally. The Linux runtime cases remain skipped on Windows; their corrected behavior still needs Ubuntu CI verification.

## Follow-up Linux run status

The follow-up commit was run by GitHub Actions as run `47421701973`; the run page reports overall Success, lists two completed runtime matrix jobs, and shows deployment skipped. The detailed job logs require sign-in, and the public API request was rate-limited. Therefore exact runner-test counts, zero capability skips, Python versions, and coverage remain unverified. Do not mark Linux process-lock, signal, or runner behavior accepted until the owner supplies the two pytest summaries showing all 36 infrastructure tests passed per runtime.

## Phase 1.16.6C-V.6 Linux verification closure

The owner supplied detailed evidence for [Quality and Deployment Gate run 47421701973](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/47421701973), commit 972bed5d9e03daa2e42230dcebc977649610331d. On GitHub-hosted Linux, Python 3.12.16 and 3.14.10 each collected and passed all 493 tests, with zero failures or skips; each executed all 36 Linux runner infrastructure cases. Both capability checks, dependency installation, and pip check passed. Static quality succeeded and deployment was skipped. Overall Python statement coverage was 97% on each matrix leg; this is not shell coverage. The detailed evidence was owner-supplied and reviewed, not independently retrieved from authenticated logs.

Linux runner verification is **PASS** and Phase 1.16.6C is complete. This verifies the runners on GitHub-hosted Ubuntu only; it does not verify Oracle VM behavior, production deployment, scheduler migration, release switching, or rollback. The reported Google GenAI _UnionGenericAlias and Node.js punycode deprecation warnings are non-blocking technical debt. Production adoption checks listed above remain open.


## D.3.2-V.1A writer supervision

Both runners check for `dependency-writer-inflight.json` under the existing lock. Any object at that name or a directory inspection failure returns existing preflight status 78 without starting an application. The runner does not read, follow, or remove the entry. Lock wait and fd ownership remain unchanged.
