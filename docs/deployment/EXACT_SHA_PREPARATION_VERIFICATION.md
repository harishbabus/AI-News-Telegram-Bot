# Exact-SHA Candidate Preparation Verification

**Phase:** 1.16.6D.2-V.1
**Review result:** NOT ACCEPTED; one blocker must be corrected before a Linux validation checkpoint.
**Production deployment and activation:** not approved.

## 1. Review scope and baseline

This review inspected the exact-SHA preparation implementation, both test modules, the shared Bash runner lock, legacy deployment script, local quality workflow and network guard, dependency manifests, and the D.1/D.2 architecture and release-readiness documents. It is static review plus read-only Git tree inspection. No tests were run in this review, no remote state was accessed, and no production system was contacted.

The working branch remains `validation/linux-runner-infrastructure` at `972bed5d9e03daa2e42230dcebc977649610331d`; local `main` remains `91c229be4127d6b86f74581969bdddd9023b448a`. Existing uncommitted implementation and documentation changes were preserved. D.2 remains locally implemented but **not accepted**.

The prior accepted GitHub-hosted Linux run (Python 3.12.16 and 3.14.10, 493 passing tests each) predates D.2 and verifies the application runners only. It is not evidence that the new candidate preparation code works on Linux. The last Windows D.2 run collected 525 tests: 467 passed and 58 skipped, comprising 36 runner cases and 22 D.2 Linux publication cases skipped. The 10 portable candidate tests passed. No Linux candidate-preparation coverage percentage is established.

## 2. Implementation and source identity

`scripts/prepare_release.py` is a Linux-only Python CLI/function, separate from the unchanged legacy `scripts/deploy.sh`. It requires an existing absolute private deployment root, an absolute local non-bare worktree root, and a full 40-hex SHA-1 object ID. Uppercase hex is normalized to lowercase. It rejects a non-commit object and compares `rev-parse <sha>^{commit}` with the requested canonical SHA. It does not fetch, push, resolve `main`, or authorize the commit as CI-approved.

Git is invoked through argument arrays with no shell, using fixed subcommands and validated object IDs. The code removes inherited `GIT_*` variables, sets `GIT_NO_REPLACE_OBJECTS=1` and `GIT_OPTIONAL_LOCKS=0`, suppresses Git stderr, and bounds each command to 30 seconds. The source is read from Git tree/blob objects rather than the checkout, so branch position, dirty tracked files, and untracked files do not determine candidate contents. Existing tests assert dirty/untracked exclusion and source HEAD/status preservation.

The tree parser uses NUL-delimited `git ls-tree`, strict UTF-8 paths, rejects traversal components, backslashes, symlink mode `120000`, gitlink mode `160000`, unsupported entries, empty trees, and reserved root `.env`, `.venv`, and `.release.json` entries. Executable and regular blobs are materialized with corresponding owner-only modes. Raw blobs avoid archive export rules and do not execute clean/smudge filters. Git LFS pointer blobs would be copied as pointer text; no LFS hydration is performed.

Read-only inspection of the current `HEAD` found 125 tracked tree entries, 42 paths with at least two separators, no Git symlinks or submodules, no tracked `.gitattributes`, no detected LFS pointer blobs, no newline-containing names, and a largest blob of 69,632 bytes. The actual tree includes `.github/ci/sitecustomize.py`, which creates an implicit-parent case described below. The current repository's names are UTF-8; arbitrary non-UTF-8 Git path bytes are rejected. Large blobs are captured wholly in memory; current blobs are small, but there is no future size cap.

The component does not execute the application or Git hooks. Its read-only Git commands do not run checkout filters or commit hooks. Repository/system Git configuration is still read by Git; no remote commands or user-provided Git subcommands are invoked. The tests, however, create commits and currently inherit user/system Git configuration; see findings.

## 3. Candidate integrity

Before publication, the code compares the candidate file set with the commit tree, rejects unexpected directories/files and symlinks, re-reads each Git blob and compares bytes, checks owner-only file/directory modes, and checks the executable bit. Metadata stores both full commit and tree SHA, and the resolved commit must exactly match the input. Reuse of an existing release additionally checks required metadata fields, expected files/directories, file bytes, ownership, permissions, and executable mode. Active/previous pointers are only inspected; a target that is either pointer is rejected.

At D.2, reuse intentionally accepts only `source_prepared` with no dependency environment, shared dotenv link, Python cache, or other extra file. `.venv`, `.env`, caches, and validation artifacts are rejected as unexpected content; metadata is allowed and checked for selected fields. D.3/D.4 must explicitly extend the allowlist/integrity contract before those lifecycle artifacts are added. Unknown JSON keys are currently accepted if all required fields match; generated metadata itself has a fixed, secret-free field set.

Path components from Git are checked before being joined below the newly created candidate. Committed symlinks and gitlinks are rejected before writing, and new files use `O_EXCL`; this prevents a committed link from redirecting extraction outside the candidate. The protections cover accidental misuse and cooperating operations. The implementation is not a dirfd/openat sandbox against a malicious process running as the trusted deployment UID, a privileged actor, or an actor able to replace a writable ancestor during path-based checks. The deployment account and its parent directories must therefore be trusted and non-writable by untrusted accounts.

## 4. Filesystem and permissions

The explicit deployment root must already exist, be absolute and normalized, be a real directory, resolve without symlink components, be owned by the effective UID, and have no group/other mode bits. The source and deployment roots may not overlap. The component creates `releases`, `staging`, `shared`, and `shared/state` at mode `0700` and does not repair existing permissions. Lock files are opened with `O_NOFOLLOW` where available and checked as regular, owner-owned, owner-only files. Existing release files/directories are checked before reuse. The actual root is unapproved and these checks have not run on the Oracle VM.

### BLOCKER B1 — implicit nested directories can fail private-mode verification

- **Evidence:** `scripts/prepare_release.py:249-265` calls `target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)`. With `parents=True`, Python creates missing intermediate parents using default directory permissions subject to the process umask; the component does not set a restrictive umask. `scripts/prepare_release.py:383-410` then requires every candidate directory to have no group/other permissions. The tracked tree has `.github/ci/sitecustomize.py` but no directly tracked `.github` file, so `.github` is an implicit intermediate parent when that path is materialized. With a conventional `0022` umask, it can be created as `0755` and candidate verification rejects it.
- **Scenario and impact:** preparing the current repository on a Linux process with a conventional umask reaches source verification, reports a permission failure, and cleans the candidate instead of publishing a release. The release remains inactive and no existing release is overwritten, but the required happy path is unavailable under that common execution environment.
- **Recommendation:** create each missing directory component explicitly with `0700` (or use another narrowly scoped method that guarantees the mode for every created parent), then verify restoration/behavior under a deliberately permissive umask. Add a synthetic multi-level path whose intermediate parent has no tracked file, and exercise the actual current source tree in a temporary Linux fixture.
- **Required verification:** the above test must pass on Linux with umask `0022` or another permissive value; no permission broadening should occur in the candidate.

## 5. Atomic publication

The component invokes libc `renameat2(AT_FDCWD, source, AT_FDCWD, destination, RENAME_NOREPLACE)` via `ctypes` (`AT_FDCWD=-100`, `RENAME_NOREPLACE=1`). It first requires Linux, checks that `st_dev` is the same for staging and releases, and fails closed if libc lacks `renameat2` or the filesystem/kernel rejects the operation. There is no ordinary rename/copy fallback. An existing destination is first validated for safe idempotent reuse; a destination appearing in the check/rename race is protected by the kernel no-replace flag. Cross-filesystem publication fails rather than copying.

Ubuntu 24.04's Linux/glibc environment is expected to expose this API, and common local Linux filesystems support it; the actual VM filesystem is unverified. A filesystem that does not support `RENAME_NOREPLACE` returns a sanitized publication failure. A process interruption leaves either the complete directory under staging or the atomically renamed complete source-prepared directory; it cannot intentionally replace an existing release or activate one.

**Verification gap:** current tests cover existing inconsistent paths and cooperating same-SHA serialization, but do not deterministically create a destination in the narrow interval after the existence check and before `renameat2`. Add a Linux test that forces this race and asserts the destination contents are unchanged and publication fails. The primitive is correctly selected by inspection, but its no-replace race behavior has not been demonstrated by the current test set.

## 6. Metadata and crash behavior

The generated `.release.json` uses schema version 1, canonical commit SHA, source tree SHA, `source_prepared` state, method `git_tree_blob_objects`, UTC timestamp, `requirements.txt` SHA-256 fingerprint (or null), and explicit not-installed/not-run/inactive dependency, validation, and activation states. It contains no credential, dotenv, chat, repository URL, or infrastructure fields. The file is written to a unique `O_EXCL` temporary file, flushed and `fsync`ed, then atomically replaced inside the private candidate. Existing records are parsed and required identity/state fields are validated; malformed files fail closed. Extra keys and timestamp shape are not currently rejected/validated.

Atomic visibility and crash durability are distinct. File contents are fsynced, but the containing candidate directory and staging/releases parent directories are not fsynced after metadata rename or release rename. The code therefore does not establish persistence across sudden power loss/filesystem crash. Since this phase never activates the source and does not mutate an old release, this limits certainty about whether a successful candidate survives a crash; it does not imply rollback or activation protection. Before production orchestration relies on a success record after power loss, decide and implement the required directory synchronization/reconciliation behavior.

## 7. Locking and concurrency

Python opens `<deployment-root>/shared/state/operations.lock` and uses exclusive nonblocking `fcntl.flock`, polling to a 600-second default. It creates a new lock at `0600`, rejects symlink/non-regular/wrong-owner/broad-mode locks, never unlinks it, releases on normal exceptions, and the kernel releases it when the process exits. This is compatible with the Bash runners' `flock -x` on the same inode when they set `APP_STATE_DIR=<deployment-root>/shared/state`. The runtime path must be configured explicitly; the runners' default state path can differ by release. The source preparation code does not acquire nested locks.

Source tree enumeration, materialization, blob comparison, and metadata creation happen outside the shared lock. The lock covers pointer checks, existing-release integrity validation, and publication. Different SHAs can prepare separate staging trees concurrently and serialize only at publication. Same-SHA cooperating operations serialize; one publishes and the other should validate and reuse. The lock also blocks cooperating application runs during the existing-release scan, which invokes Git once per tracked blob. On the current 125-entry repository this appears bounded in work size but has not been measured on the VM; a slow local filesystem or a larger future tree could hold the lock long enough for a scheduled runner's 60-second wait to expire. The 600-second value bounds acquisition waiting, not total preparation duration.

The shared lock coordinates only cooperating callers. Direct Python execution, the legacy runner, other users, and processes that do not use the same lock can bypass it. Candidate source preparation mostly occurs outside the lock and does not change active pointers; activation/rollback locking remains D.5/D.6 work.

## 8. Failure isolation and recovery

Argument, repository, commit, tree, root, permission, lock, extraction, metadata, and publication failures are converted to sanitized categories; raw Git stderr and exception paths are not emitted. Only the current invocation's unique `.c-*` directory below the verified staging directory is eligible for recursive cleanup. Existing release paths, pointers, shared config/log/state, the lock file, and the source checkout are not intentionally deleted or overwritten. Failed candidates are not activated. Unknown and inconsistent release directories are preserved and rejected. No automatic retry is performed.

A SIGKILL or host interruption before publication can leave a `.c-*` staging directory requiring operator inspection. An interruption after the atomic rename can leave a complete `source_prepared` release even if the process never reports success. A lock-release error after rename can likewise produce an error result while the release exists. Re-run/recovery must first inspect the SHA path and metadata; no cleanup should infer ownership from a name alone. Cleanup of interrupted staging paths and reconciliation of success-versus-crash cases are operator responsibilities until later orchestration/recovery phases.

## 9. Test quality review

The 32 new cases are split into 10 portable input/object-materialization cases and 22 Linux-only publication cases. Coverage includes exact/older SHA, dirty and untracked exclusion, non-commit and missing objects, symlink/gitlink rejection, metadata state, idempotent reuse, tampered/unknown/active/previous release preservation, root type/symlink/overlap/permissions, injected write/metadata failures, candidate cleanup, source state preservation, same-SHA concurrency, lock contention, and sanitized CLI diagnostics.

Tests assert resulting files, metadata, return values/categories, source state, and preserved sentinels rather than only mocking implementation calls. Test processes use `subprocess.run`; the CLI uses a 5-second timeout. The concurrent test bounds `Future.result()` to 15 seconds, but its executor context waits for workers on exit if an assertion times out. Git fixture helper subprocesses have no timeout.

### MEDIUM M1 — synthetic Git tests inherit user configuration and hooks

- **Evidence:** both test modules call `git init`, `git add`, and `git commit` through `subprocess.run` without a sanitized Git environment, empty template directory, or explicit empty hooks path (`tests/test_release_preparation.py:24-58`, `tests/test_release_preparation_input_validation.py:49-65`).
- **Scenario and impact:** user/system `init.templateDir`, `core.hooksPath`, commit signing, or related Git settings can make tests execute local hooks, fail unexpectedly, or run external work. The Python DNS/socket guard does not constrain Git hook subprocesses. This is a test-isolation issue, not evidence that the production preparation function runs hooks.
- **Recommendation:** isolate Git config/template/hooks for every synthetic repository helper, disable signing, and bound all Git helper subprocesses. Assert the synthetic repo has no remotes. No such hardening was made in this review.

### MEDIUM M2 — atomic no-replace race lacks a direct assertion

- **Evidence:** the concurrent test launches two cooperating same-SHA preparations and the existing-release tests cover destinations present before invocation. No test injects a destination after `lexists(release_path)` but before `_rename_directory_noreplace`.
- **Scenario and impact:** a future regression from `renameat2(RENAME_NOREPLACE)` to a replacing primitive could evade the current assertions even though existing behavior is correct by inspection.
- **Recommendation:** add a narrow deterministic race-injection test before acceptance and assert that pre-existing destination data remains intact.

### LOW L1 — integrity scan work occurs under the application lock

- **Evidence:** `_validate_existing_release` runs under `_publication_lock` and `_verify_materialized_source` launches one `git cat-file` subprocess per tracked file. This current checkout has 125 tracked entries.
- **Impact:** a repeated preparation can delay cooperating AI News/Finance starts while it revalidates an existing release. The actual duration is not measured, and no production use is approved.
- **Recommendation:** measure in Linux temporary fixtures, then consider batching blob reads or moving immutable-source verification outside the lock with a narrow locked recheck if contention is material. Preserve the single-lock identity.

## 10. Linux CI readiness

The existing quality workflow runs the full `pytest --cov=.` suite on Python 3.12 and 3.14, so both D.2 modules are discovered. Quality jobs use synthetic settings, disable dotenv, and load a Python-level DNS/socket guard; no production credentials are referenced. This guard does not enforce OS-level network isolation for subprocesses. The D.2 Git commands use local-only fixed operations; the synthetic test hook/config inheritance noted above is the relevant subprocess caveat. Dependency installation occurs before tests and separately requires package-index network access.

The workflow checks Linux, Bash, and `flock`; it does not explicitly require `git` or probe `renameat2`. D.2 tests are marked to skip if Git is unavailable, so absence of Git could yield a green suite with skipped candidate tests unless skip totals are inspected. Missing `renameat2` should fail the exercised Linux publication tests rather than silently skip. Recommend a Git capability preflight and explicit confirmation of 525 collected / zero skipped in the run summary. The workflow has Python 3.12/3.14, `pip check`, static quality, the exact validation branch trigger, synthetic configuration, least-privilege read permission, and a literal-false, main-only deployment job. It references mutable `actions/checkout@v4` and `actions/setup-python@v5` tags; this is a known supply-chain limitation, not changed in V.1. No workflow was changed or triggered here. The local daily workflow remains in `daily.yml`; its prior hosted inactivity status is not changed by this review.

## 11. Findings by severity and required corrections

| ID | Severity | Finding | Status for next validation |
| --- | --- | --- | --- |
| B1 | BLOCKER | Implicit nested directories can be created with umask-derived broad permissions and rejected during candidate verification. | Correct and add multi-level/permissive-umask plus current-tree Linux tests before publication. |
| M1 | MEDIUM | Synthetic Git commits inherit host Git config/hooks; helper calls lack timeouts. | Isolate config/hooks and bound Git test calls before public CI publication. |
| M2 | MEDIUM | No direct test proves kernel no-replace behavior in the check/rename race. | Add deterministic Linux race test before D.2 acceptance. |
| M3 | MEDIUM | CI preflight does not require Git even though D.2 tests can skip without it. | Add Git capability assertion and verify the run reports zero skips before accepting. |
| M4 | MEDIUM | Directory fsync is absent, so atomic visibility does not establish power-loss durability. | Decide/document durability needed for source-prepared state before deployment orchestration; test recovery if durability is required. |
| M5 | MEDIUM | Path checks use path-based lstat/resolve then later operations; ancestor replacement by an untrusted writable actor is not prevented. | For production, select root beneath trusted non-writable ancestors or separately harden with dirfd-based operations. |
| L1 | LOW | Existing-release blob verification holds the shared lock and starts a Git process per file. | Measure on Linux before production use; optimize only if application wait impact is material. |
| L2 | LOW | Reuse checks required metadata fields but accepts unknown JSON fields and does not validate timestamp syntax. | Enforce the exact schema before metadata is extended in D.3/D.4. |
| L3 | LOW | Whole blob/tree outputs are buffered in memory; current repository's largest blob is only 69,632 bytes. | Reassess if large assets or a materially larger source tree are introduced. |
| DF1 | DEFERRED | CI authorization, remote acquisition, stale-SHA ordering, environments, shared config, activation, rollback, scheduler migration, and production root are not implemented in D.2. | Retain for later D.3–D.7/E and separate production approval. |

No production runner/deployment defect is asserted by this review. B1 is a candidate-preparation correctness blocker; other findings describe test coverage, durability, or deployment assumptions.

## 12. Proposed validation checkpoint files

Subject to B1 and the required test/workflow-readiness corrections, the exact current working-snapshot candidates are:

1. `docs/ARCHITECTURE.md`
2. `docs/DECISIONS.md`
3. `docs/PROJECT_STATUS.md`
4. `docs/ROADMAP.md`
5. `docs/deployment/APPLICATION_RUNNERS_AND_OPERATIONAL_LOCKING.md`
6. `docs/deployment/DEPLOYMENT_INFRASTRUCTURE_DESIGN.md`
7. `docs/deployment/LINUX_INFRASTRUCTURE_VERIFICATION_PLAN.md`
8. `docs/deployment/QUALITY_CI_AND_DEPLOYMENT_GATING.md`
9. `docs/modules/PERSONAL_FINANCE_RELEASE_READINESS.md`
10. `docs/deployment/EXACT_SHA_CANDIDATE_PREPARATION.md`
11. `docs/deployment/RELEASE_LAYOUT_AND_LIFECYCLE.md`
12. `docs/deployment/EXACT_SHA_PREPARATION_VERIFICATION.md`
13. `scripts/__init__.py`
14. `scripts/prepare_release.py`
15. `tests/test_release_preparation.py`
16. `tests/test_release_preparation_input_validation.py`

Exclude `.env` files, `.venv`, actual credentials, generated logs, temp trees, caches, downloaded files, administrator screenshots, `.coverage` changes, and unrelated files. The tracked `.coverage` blob is unchanged. The candidate scan is heuristic and cannot prove absence of every sensitive value; review confirms the listed additions use synthetic fixture values and no actual Telegram identifiers or infrastructure connection values are intentionally included. Do not stage this list as part of V.1.

## 13. Linux acceptance criteria and limitations

After approved corrections, each Python 3.12/3.14 Linux leg should collect and pass 525 tests with zero skips: 457 application regression cases, 36 runner cases, and 32 D.2 cases, including all 338 Finance cases and 85 original AI News regressions. Require successful static checks and `pip check`, Linux capability checks, zero skipped tests, and deployment skipped. Record actual overall, app, Finance, and preparation-module coverage; do not set a new threshold or infer shell coverage. Review the safety-critical test outcomes and verify the actual source-tree fixture succeeds under a conventional umask.

The existing accepted runner CI does not satisfy these D.2 criteria. No Linux D.2 execution, Python 3.12 D.2 runtime, Oracle VM filesystem test, production deployment, activation, rollback, or power-loss recovery test has been performed. Production root, parent trust, filesystem support, VM ownership/modes, and exact `renameat2` behavior on the Oracle filesystem remain unverified.

## 14. Recommended next action

D.2-V.1 is review-only and **does not accept D.2**. Obtain separate approval to correct B1, isolate synthetic Git fixture configuration/hooks, add a direct no-replace race assertion, and add/verify the Linux Git capability check. Then rerun local validation, review the exact file snapshot, and request separate approval before staging/committing/publishing or triggering the validation workflow. Do not begin D.3 or production deployment until the corrected D.2 Linux matrix passes and is reviewed.


## D.2-V.1A

### D.2-V.1A correction record

B1 now creates and checks each parent component at owner-only permissions without changing the process umask. The regression prepares a deep synthetic tree with the project's .github/ci layout under umask 022 and checks every directory. Separate cases reject broad permissions, links and files as parents and check that unrelated content remains untouched.

M1 now uses a shared synthetic Git helper with isolated system/global config, an empty init template, explicit identity, disabled hooks/signing/prompts/credential helpers, disabled protocols, deterministic line-ending settings and a 15-second subprocess timeout. The portable Git fixture passed on Windows. M2 now interposes immediately before the real Linux rename and checks preservation of destination contents and metadata, source state, pointers and shared files. M3 adds Git preflight and a JUnit XML skip gate. Local execution of the gate accepted zero skips and rejected a synthetic one-skip result. No separate renameat2 probe is needed because the publication tests exercise the actual primitive and fail if unavailable.

L2 now enforces the exact schema v1 field set, canonical UTC seconds timestamp, integer version, and exact expected commit, tree, lifecycle, verification method and dependency fingerprint. Regression cases check invalid timestamps, types, values and extra keys. Future versions or lifecycle states need explicitly defined validation rules. M4 directory fsync, M5 trusted filesystem assumptions, L1 lock duration, L3 large-blob buffering and DF1 later deployment duties remain deferred.

Windows Python 3.14.5 collected 542 cases, with 467 passing and 75 skipping. Candidate results were 10 passed and 39 Linux skips out of 49. All 338 Finance cases passed. Coverage was 80% overall, 96% for app, 100% for personal_finance and 26% for preparation. Ruff, Black, strict MyPy, pip check and Python 3.12 grammar passed. The 17 added cases require Linux. No cases were removed. Linux acceptance now requires 542 passes and zero skips per runtime, including 36 runner and 49 candidate cases. D.2 remains unaccepted pending that run.

The proposed checkpoint is the preceding 16-file list plus .github/workflows/quality.yml and tests/git_fixture.py. Keep coverage artifacts, local configuration and other excluded paths out of that checkpoint.


## D.2-V.1B

V.2 stopped before staging because local object reads in a promisor repository could start a lazy fetch. V.1B puts all rev-parse, ls-tree and cat-file calls behind one wrapper. It removes inherited GIT_* overrides and requires --no-lazy-fetch, GIT_NO_LAZY_FETCH=1, an empty transport allowlist and disabled prompting. Older Git without the option fails closed. See the [Git manual](https://git-scm.com/docs/git) for the option and environment controls.

On Git 2.55.0.windows.2, unprotected blob, tree and commit reads created a marker via the deliberately allowed local ext transport. The corresponding protected reads returned a sanitized failure without creating a marker, even with inherited overrides. Byte snapshots covered HEAD, refs, config, index, working files and the object database. The Linux publication case covers successful preparation of available promisor objects and preservation of existing releases, pointers, state and staging cleanup when another release's blob is missing. Linux runtime verification is pending.

Windows Python 3.14.5 collected 546 tests. 470 passed and 76 skipped. The 53 candidate cases include 13 passed and 40 Linux skips. The remaining 36 skips are Linux runner cases. All 338 Finance cases and 85 original AI News regressions passed. Statement coverage was 80% overall, 96% for app, 100% for personal_finance and 27% for preparation. Ruff, Black, MyPy, pip check and Python 3.12 grammar passed.

The exact proposed scope remains Section 12's 16 paths plus .github/workflows/quality.yml and tests/git_fixture.py. Each Linux matrix leg must pass all 546 cases with zero skips, including 89 infrastructure cases across candidate and runner tests. Require the Git no-lazy-fetch capability check, Linux preflight, static quality, dependency consistency, recorded coverage and skipped deployment. Oracle VM Git compatibility remains unverified.

## D.2-V.2 checkpoint review

Windows Git 2.55.0.windows.2 passed the no-lazy-fetch capability check and the transport sentinel regressions. GitHub-hosted Linux verification remains pending. Oracle VM Git capability verification is mandatory during Phase 1.16.7 before deployment adoption.

Local checkpoint validation collected 546 tests with 470 passing and 76 Linux cases skipped. The workflow's JUnit check accepted zero skips and rejected a skip, a missing report and malformed XML. Workflow review was static because actionlint was unavailable. V.3 publication requires separate approval. D.2 acceptance and D.3 remain pending.


## D.2-V.4A

Run 47621976360 (run 13, attempt 1) tested published checkpoint `68f16f4ec4153465610a7d9674be58784467961c`. Python 3.12.16 and 3.14.10 each collected 546 tests with 544 passing, 2 failing and zero skips. Runtime was 12.04 and 12.50 seconds respectively. Each passed 51 of 53 candidate cases, all 36 runner cases, all 338 Finance cases and all 85 original AI News regressions. Static quality, dependency installation, pip check, Linux and Git capability checks passed. Deployment was skipped. Pytest generated JUnit XML and exited 1. Bash stopped before the zero-skip command. Python 3.14 reported the existing Google GenAI deprecation warning.

F1, `test_existing_inconsistent_release_is_rejected_and_preserved`, expected `existing_release_metadata_invalid` and received `operational_directory_permissions`. Implicit mkdir created the releases parent with broad permissions. Preparation validates that parent before inspecting metadata. The fixture now explicitly creates private directories and sentinel files, retains missing metadata, and checks retained contents, unrelated release preservation and staging cleanup.

F2, `test_rejects_existing_broad_deployment_root_permissions`, expected `deployment_root_permissions` and received `operational_directory_permissions`. The root delegates to the same private-directory validator as other operational paths. No documented root-specific category was found. The assertion now checks the exact shared category and verifies the unsafe root remains empty and mode 0755.

### Coverage assessment for the published checkpoint

Both Linux runtimes reported 95% overall, 100% Personal Finance production, 100% shared Telegram transport and 79% candidate preparation statement coverage (446 statements, 95 missing). These are historical measurements. The following ranges refer to published source.

| Priority | Published ranges | Behavior and evidence |
| --- | --- | --- |
| HIGH | 313?314, 318, 321, 323, 331?334, 345?346 | Lock open, inode type/owner/mode, interrupted or failed acquisition and failed unlock. Contention and concurrent callers passed, but do not exercise invalid lock files or operational flock errors. |
| HIGH | 360, 364, 366?369, 371, 423, 430, 436, 438, 446, 456, 458, 464?465, 470, 473, 475 | Release path collisions, unreadable or malformed metadata, unsafe existing tree entries and layout/content/mode/ownership failures. Strict field validation and existing-release protection have passing examples. The missing-metadata fixture needs Linux revalidation. |
| HIGH | 484, 498, 508, 511?512, 518, 547, 586?587 | Missing rename primitive, non-collision rename failure, invalid pointers, cross-device layout and cleanup failure. The actual destination race and normal restricted cleanup passed; these error paths need separate evidence. |
| MEDIUM | 88?91, 106, 112, 116?117, 119, 122, 187?188, 197, 203, 207, 210, 227, 231?232, 243 | Git launch/timeout, repository validation, tree parsing and identity edge cases, and absent dependency manifest. Exact SHA and promised-object isolation have successful independent coverage. |
| MEDIUM | 133?134, 138, 149, 157, 166?167, 171, 276?277, 292?293, 299?300, 306, 308, 480, 532, 551?552 | Root, ownership and filesystem setup defenses, I/O error translation, metadata temporary-file cleanup, invalid lock settings and platform checks. Unsafe roots, ordinary source failure cleanup and injected metadata failure were exercised through other paths. |
| MEDIUM / LOW | 591?621, 625 | CLI argument parsing, reporting and exit status. The subprocess tests exercise success and sanitized failure even though the reported coverage did not credit those lines. CLI contention exit 75 remains a targeted follow-up. |
| DEFERRED | Outside this module | Crash durability, activation and rollback remain later deployment work. |

Request separate approval for focused Linux fault-injection tests before production adoption: reject a symlink or broad-mode lock without altering shared state, inject a non-collision rename failure and verify prior releases and pointers are preserved, and simulate owned staging cleanup or unlock failure to verify the reported state and subsequent lock acquisition. For release integrity, prioritize a tampered executable mode and an invalid pointer. These target failure semantics that the passing contention and destination collision tests cannot establish.

Only the two existing tests were corrected. The next Linux run must pass all 546 cases with zero skips on each runtime, reach the JUnit gate, record coverage and skip deployment. Oracle VM Git compatibility remains pending. D.2 remains unaccepted.


## D.2-V.4A.1

Added ten Linux cases through the public preparation interface. A symlink lock, directory lock and broad-mode lock exercise real filesystem validation. An injected flock EIO distinguishes an operational error from contention and checks that the descriptor closes. A renameat2 EIO exercises non-collision publication failure with no fallback. A regular, external or dangling previous pointer is preserved and rejected. Reuse rejects a broad-mode tracked file without repair. An injected staging cleanup EACCES verifies the reported category, that only the owned candidate was targeted, and that unrelated staging and prior releases survive. The test removes the retained candidate after restoring the actual cleanup function.

Each case checks preserved release and shared file contents, lock identity and mode, pointer targets, and the absence of an unexpected publication. Injected diagnostics stay out of the public error string. Ownership mismatch requiring another UID, failed unlock after successful publication, and later activation or rollback behavior remain outside this batch.

The next Linux target is 556 tests per runtime with zero skips, including 63 candidate and 36 runner cases. The ten new Linux cases require runtime evidence. No coverage threshold was added.

### Deferred verification

Ownership mismatch under another UID, power-loss durability, shared-lock scan duration and additional non-critical CLI coverage remain unverified. Revisit unlock failure after successful publication during D.6/D.7 and before production deployment. Verify the Oracle VM Git capability during Phase 1.16.7. Production deployment remains unauthorized, D.2 remains unaccepted, and D.3 remains blocked.


## D.2 final verification closure

D.2 is accepted within its implementation and GitHub-hosted Linux verification scope at corrective checkpoint `083e8b8c4ffc40407aac22e4655622c67801fef3`. The evidence came from owner-supplied logs and reported workflow metadata for [Quality and Deployment Gate run 47623140886](https://github.com/harishbabus/AI-News-Telegram-Bot/actions/runs/47623140886), run 14, attempt 1, push to `validation/linux-runner-infrastructure`.

| Metric | Python 3.12 | Python 3.14 |
| --- | ---: | ---: |
| Interpreter | 3.12.16 | 3.14.10 |
| Git | 2.56.1 | 2.56.1 |
| Collected / passed | 556 / 556 | 556 / 556 |
| Failures / skips | 0 / 0 | 0 / 0 |
| Overall statement coverage | 96% | 96% |
| Candidate statements / covered / uncovered | 446 / 368 / 78 | 446 / 368 / 78 |
| Candidate preparation coverage | 83% | 83% |
| Personal Finance production coverage | 100% | 100% |
| Shared Telegram transport coverage | 100% | 100% |
| Finance entry-point coverage | 100% | 100% |

Static quality, both dependency consistency checks, both Linux and Git capability checks, and both JUnit zero-skip gates passed. The deployment job was skipped. Legacy deployment and AI Daily Digest were not triggered by this push. Individual named output was unavailable. Both corrected cases and all ten safety cases are accepted by correlation with the complete passing test inventory, which included 63 candidate cases and 36 runner cases per runtime. Relative to failed run 47621976360, uncovered candidate statements fell from 95 to 78. Prior findings and evidence are preserved above.

The Google GenAI and GitHub Actions deprecation warnings are non-blocking technical debt. Deferred checks remain ownership mismatch under a different UID, post-publication unlock semantics, power-loss durability, shared-lock scan duration, additional non-critical CLI coverage, and Oracle VM Git capability during Phase 1.16.7. This closure does not establish independent VM verification or authorize deployment.
