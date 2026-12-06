# D.3.2-V.1 dependency preparation implementation review

## Scope and baseline

Read-only review of the implementation and test behavior, with changes limited to this review record, project status and roadmap. Expected clean index, branch `validation/linux-runner-infrastructure`, HEAD `083e8b8c4ffc40407aac22e4655622c67801fef3` and local main `91c229be4127d6b86f74581969bdddd9023b448a` were verified before review. No remote refs were refreshed.

Pre-review inventory comprised eleven modified documents (`docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/PROJECT_STATUS.md`, `docs/ROADMAP.md`, `docs/deployment/DEPLOYMENT_INFRASTRUCTURE_DESIGN.md`, `docs/deployment/EXACT_SHA_CANDIDATE_PREPARATION.md`, `docs/deployment/EXACT_SHA_PREPARATION_VERIFICATION.md`, `docs/deployment/LINUX_INFRASTRUCTURE_VERIFICATION_PLAN.md`, `docs/deployment/QUALITY_CI_AND_DEPLOYMENT_GATING.md`, `docs/deployment/RELEASE_LAYOUT_AND_LIFECYCLE.md`, `docs/modules/PERSONAL_FINANCE_RELEASE_READINESS.md`), modified `scripts/prepare_release.py`, and untracked `docs/deployment/DEPENDENCY_ENVIRONMENT_DESIGN_AND_CONTRACT.md`, `scripts/prepare_dependencies.py`, and `tests/test_prepare_dependencies.py`. This review adds this document to that inventory.

## Interface and ownership

```python
dependency_preparation(
    deployment_root: str | os.PathLike[str],
    source_repository: str | os.PathLike[str],
    commit_sha: str,
    base_python: str | os.PathLike[str],
    *,
    lock_wait_seconds: float = 600.0,
    venv_timeout_seconds: float = 120.0,
    allow_python314_for_tests: bool = False,
) -> Iterator[DependencyAttempt]
```

The annotation is that of the generator wrapped by `contextlib.contextmanager`. Callers receive a synchronous context manager yielding an immutable `DependencyAttempt`: `release`, `environment`, `python`, and `base_python` are Paths, `base_sha256` is str, and `version` is tuple[int, int, int]. The result's lifetime is the lexical with-block. The dataclass is publicly constructible and is not an authority token. Future installation must enter this context itself and immediately use the yielded paths and a shared, supervised runner under that lock. It must never infer provenance from an independently supplied path or a saved result. The context presently exposes no supervised execution method or commit/retain operation. Inline synchronous work can use the lock for D.3.3/D.3.4 after the gaps below are resolved. D.3.5 needs an internal verified success transition to retain the environment when publishing v2. Writing v2 from today's caller would leave inconsistent metadata when the context deletes the environment.

Expected failures use `PreparationError.category`. Direct D.3 categories cover Linux/timeout validation, candidate overlap and missing runtime manifest, existing or failed creation of environment, base path/identity/support/bootstrap, interpreter and environment layout/config/prefix/identity/pip failures, subprocess stage failed/timeout/interrupted/unexpected descendants, recovery required, filesystem and cleanup errors, and changed source metadata. Stages are base_python_probe, venv_creation, environment_python_probe and environment_pip; probe parsing can report a stage-invalid category. D.2 categories propagate for protected Git, source, lock, and pointer validation. Raw OSError crossing the outer context becomes dependency_filesystem_failed, including a caller-raised OSError. Other unrelated caller exceptions propagate on ordinary cleanup. No production CLI exists.

## Lifecycle and failure propagation

| Scenario | Observable result |
| --- | --- |
| Before lock | Linux, timeout, SHA, root or state validation rejects. No candidate artifacts. Lock acquisition can leave the persistent operational file when it had to create it, but the descriptor closes. |
| Under lock, before creation | Repository, paths, pointers, pristine metadata and source are checked in order. Existing .venv survives untouched. Base path checks occur before private scratch creation. |
| Base probe fails | No .venv. Scratch is removed except when termination is unconfirmed. Base errors propagate unless scratch cleanup or unlock fails. |
| Creation or post-validation fails | Attempt directory may exist. Confirmed failures run identity-checked removal, then scratch cleanup under lock. Unconfirmed termination retains both. Unexpected source changes are reported without rewriting source. |
| Verified yield | Original v1 remains. Shared lock, owned inode, and private scratch stay live until context exit. No dependency success or activation state is written. |
| Normal exit | Remove attempt-owned .venv then scratch, unlock and close. The yielded paths no longer authorize use. |
| Caller exception, KeyboardInterrupt or SystemExit after yield | Normal finally cleanup still runs, then exception propagates unless translated or masked. OSError is translated and a recovery-category PreparationError retains both directories. No supervision of independently spawned caller work. |
| Cleanup failure | Environment error becomes environment_cleanup_recovery_required; scratch cleanup still runs unless termination was unconfirmed. Scratch cleanup can replace that error. Partial remnants are possible and v1 remains. |
| Lock release failure | Shared lock helper raises operational_lock_release_failed and closes the descriptor. This can mask an earlier exception. D.3.2 does not write metadata. |
| Abrupt process exit | Kernel closes parent lock fd. Python cleanup may not run. Existing v1-plus-.venv is rejected for dependency reuse. A base-probe interruption can leave scratch alone. |

## Source, trust and filesystem review

Before mutation, D.3 verifies Linux, normalized absolute private deployment paths, exclusive shared lock, nonoverlapping trusted Git source, protected pointers, absent .venv, canonical exact commit/tree, non-null committed requirements fingerprint and strict v1 metadata. Git uses the accepted no-lazy-fetch and transport denial wrapper. Post-creation verification rechecks pointers, tracked file bytes and executable modes, exact tree membership, and original metadata bytes. The only additional allowance is the exact root-level real private .venv directory. Symlinks are checked before the exclusion. Additional source paths, nested lookalikes and config links remain rejected. D.2 public calls retain the default strict verifier and no metadata allowlist was broadened. D.2's accepted Linux checkpoint remains separate evidence.

Ownership starts with exclusive mkdir and captures the .venv device/inode. Post-create identity is checked before use. Cleanup independently revalidates deployment and release paths, pointer protection, inode, directory type, owner and availability of fd-safe rmtree. Replacement objects are rejected. Scratch is securely created with mkdtemp beneath verified state and removed using the generated path but lacks the explicit inode and revalidation checks applied to .venv. This design assumes a trusted deployment UID and protected parent directories. It does not defend against an adversarial same-UID process racing path-based operations.

The selected interpreter must be absolute and resolves legitimate system links. The resolved executable must be executable, regular, and owned by root or the deployment UID. Its ancestors must meet the same owner policy and lack group/other write access. SHA-256 identifies executable bytes. These checks do not attest provenance or protect linked libraries or the system Python installation. Host acceptance must independently approve the executable and OS. CPython 3.12 final is the default; 3.14 final requires explicit test mode. Base and venv probes compare implementation, version, release level, ABI and prefixes. pyvenv.cfg must specify the base home and disable system sites. Filesystem checks restrict venv aliases to permitted interpreter and lib64 targets, and pip and site-package paths must resolve beneath the venv. The subprocess uses explicit Python with -I -B, private home/temp/cwd, fixed PATH and allowlisted environment. Inherited PYTHONPATH, PYTHONHOME, PIP_* and proxy settings are dropped. Local bundled ensurepip is used with no index for pip. These controls are not OS network containment.

## Process and recovery review

Each child begins a session, stdin and stderr are discarded, bootstrap stdout is discarded and probe stdout goes to a private file. The read is capped at 16,385 bytes, but the disk write is not capped. Process.wait uses an elapsed timeout after spawn and reaps the direct child. After direct completion the group is probed with killpg(group, 0), and remaining group members receive TERM then KILL with approximately two seconds per phase. Polling the leader plus disappearance of its group is the evidence for normal completion. Detached descendants and process-group escape remain outside this guarantee. Uninterruptible processes can survive escalation. No lock fd is passed to Popen; it uses default close_fds and no pass_fds. The shared Python lock is explicitly unlocked and closed on unwind.

Default lock acquisition is 600 seconds, probe calls are 30 seconds, and venv creation defaults to 120 seconds with a validated maximum of 120. Pip availability adds a separate 30-second invocation. D.2 Git invocations retain their per-command 30-second bound. Spawn, escalation, tree traversal, cleanup and caller time are outside subprocess wait budgets. D.3.2 has no cumulative deadline. The proposed 960-second complete transaction watchdog belongs to later integration. Termination evidence must precede unsafe cleanup even if a nominal budget has expired.

In recovery-required state the context exits and the lock releases. An unresolved child does not inherit it. A partial .venv and scratch remain if already created; a probe-only failure preserves scratch. With .venv present, D.2 rejects reusing the same SHA and D.3 rejects bootstrap at that SHA. Probe-only scratch does not block either. There is no global quarantine check. Runners and preparations for other SHAs may proceed once the lock releases. These are candidate-local safeguards; they cannot establish a deployment-wide writer boundary. A future orchestrator must refuse transitions until an unresolved writer is contained or verified absent.

## Test traceability

Names below omit the common test_ prefix. All Linux rows were collected but skipped on Windows. Portable rows passed. Real fixture rows check repository or operational snapshots, but Windows gives no execution evidence for those rows.

| Test / case | Scenario and safety requirement | Platform / method | Expected outcome and evidence limit |
| --- | --- | --- | --- |
| production_version_policy_rejects_unsupported_versions[3.11] | Reject older CPython | Portable / synthetic probe | base_python_unsupported |
| production_version_policy_rejects_unsupported_versions[3.14] | Reject test-only version under production policy | Portable / synthetic probe | base_python_unsupported |
| production_version_policy_rejects_unsupported_versions[bool] | Reject bool as version integer | Portable / synthetic probe | base_python_unsupported |
| relative_interpreter_is_rejected_without_searching_path | Reject relative executable | Portable / direct function | base_python_path_invalid |
| real_scoped_venv_is_created_at_final_path_and_removed | Final path, interpreter alias, sanitized environment, locked yield and normal cleanup | Linux / real venv and filesystem | Yield, competing lock contends, restore snapshots |
| candidate_rejection_preserves_state[invalid-sha] | Reject non-exact identity | Linux / real fixture and mutated input or filesystem | invalid_full_commit_sha; state retained |
| candidate_rejection_preserves_state[metadata] | Reject malformed release metadata | Linux / real fixture and mutated input or filesystem | existing_release_metadata_invalid; state retained |
| candidate_rejection_preserves_state[fingerprint] | Compare committed manifest digest | Linux / real fixture and mutated input or filesystem | existing_release_metadata_mismatch; state retained |
| candidate_rejection_preserves_state[tracked] | Reject changed tracked bytes | Linux / real fixture and mutated input or filesystem | candidate_source_mismatch; state retained |
| candidate_rejection_preserves_state[extra] | Reject extra source file | Linux / real fixture and mutated input or filesystem | candidate_source_mismatch; state retained |
| candidate_rejection_preserves_state[current] | Protect active target | Linux / real fixture and mutated input or filesystem | existing_release_is_active_or_previous; state retained |
| candidate_rejection_preserves_state[previous] | Protect rollback target | Linux / real fixture and mutated input or filesystem | existing_release_is_active_or_previous; state retained |
| candidate_rejection_preserves_state[bad-pointer] | Reject invalid pointer object | Linux / real fixture and mutated input or filesystem | release_pointer_not_symlink; state retained |
| candidate_rejection_preserves_state[config-link] | Reject premature configuration link | Linux / real fixture and mutated input or filesystem | existing_release_symlink_unsupported; state retained |
| candidate_rejection_preserves_state[env-file] | Preserve ambiguous file | Linux / real fixture and mutated input or filesystem | environment_already_exists; state retained |
| candidate_rejection_preserves_state[env-link] | Preserve ambiguous symlink | Linux / real fixture and mutated input or filesystem | environment_already_exists; state retained |
| candidate_rejection_preserves_state[env-directory] | Preserve ambiguous directory | Linux / real fixture and mutated input or filesystem | environment_already_exists; state retained |
| candidate_rejection_preserves_state[missing-base] | Reject absent explicit interpreter | Linux / real fixture and mutated input or filesystem | base_python_unavailable; state retained |
| bootstrap_failures_cleanup_only_owned_environment[creation] | Bootstrap exits nonzero | Linux / Real child, substituted command | venv_creation_failed |
| bootstrap_failures_cleanup_only_owned_environment[probe-failure] | Base probe exits nonzero | Linux / Real child, substituted command | base_python_probe_failed |
| bootstrap_failures_cleanup_only_owned_environment[probe-timeout] | Bound base probe wait | Linux / Real sleeping child | base_python_probe_timeout |
| bootstrap_failures_cleanup_only_owned_environment[timeout] | Bound venv wait and clean owned artifacts | Linux / Real sleeping child | venv_creation_timeout |
| bootstrap_failures_cleanup_only_owned_environment[interrupt] | Clean child after interrupted wait | Linux / Real sleeping child, injected KeyboardInterrupt in wait | venv_creation_interrupted |
| bootstrap_failures_cleanup_only_owned_environment[missing-python] | Reject absent venv executable | Linux / Synthetic config, no executable | environment_python_missing |
| bootstrap_failures_cleanup_only_owned_environment[prefix] | Reject wrong environment identity | Linux / Real bootstrap, altered probe output | environment_prefix_invalid |
| bootstrap_failures_cleanup_only_owned_environment[pip] | Require environment-local pip | Linux / Real bootstrap, altered probe output | environment_pip_missing |
| bootstrap_failures_cleanup_only_owned_environment[post-source] | Recheck tracked bytes after bootstrap | Linux / Real bootstrap, injected source change | candidate_source_mismatch |
| bootstrap_failures_cleanup_only_owned_environment[cleanup] | Report failed owned removal and block reuse | Linux / Real bootstrap, injected rmtree error | environment_cleanup_recovery_required |
| bootstrap_failures_cleanup_only_owned_environment[unconfirmed-writers] | Preserve known attempt and scratch for inspection | Linux / Injected recovery error, no surviving process | dependency_recovery_required; retry refused |

No case exercises caller exception, KeyboardInterrupt or SystemExit **after** yield, inode replacement, lock release failure, an actual surviving descendant after leader exit, or failed escalation while an identifiable writer remains. The unconfirmed-writers row injects the final category and checks retention only. It cannot verify termination or lock ownership. Normal exit and contention during yield are tested, while explicit reacquisition after failure is missing. Candidate eligibility rows exercise active/previous protection and existing venv preservation. The post-source row exercises modified tracked bytes. Add focused fault tests for the identified safety issues before checkpointing, rather than coverage-only tests.

## Findings and recommendation

| Severity | Location and evidence | Trigger / impact | Coverage and recommended action |
| --- | --- | --- | --- |
| **BLOCKER** | `scripts/prepare_dependencies.py:63?77,128?146,409?417`; `scripts/prepare_release.py:340?348`. Control flow demonstrably unwinds and unlocks after exhausted escalation, including when poll still reports a live child. | Known writer can outlive lock ownership. Another cooperating operation can acquire the lock. The v1 artifact blocks only same-candidate reuse. This violates D.3.2's known-writer lock requirement. No claim that a surviving writer was reproduced on Windows. | Current recovery test injects the final error. Before the next Linux checkpoint, define scoped writer/lock ownership that survives return while a known writer remains, or keep the operation supervising it. Test unresolved direct child and surviving group cases with a competing lock. Add a deployment-wide recovery guard before D.3.5/D.7 for uncertain or escaped writers. |
| **HIGH** | `scripts/prepare_dependencies.py:80?92,114?146`. SIGTERM handling is installed only around wait, after spawn and restored before shutdown/group inspection. Non-main threads skip the handler. | A catchable signal during launch or teardown can bypass supervision and leave a session alive. The wait test does not send a real signal or exercise those windows. | In a corrective phase, cover process creation through reaping with a scoped interruption policy and explicit thread contract. Test TERM during launch/teardown in a disposable Linux process. |
| **HIGH** | `scripts/prepare_dependencies.py:409?419`. Yield exposes paths, while the context cannot observe independent caller processes. Only the exact recovery category opts out of cleanup. | A future installer with an active child that raises an unrelated exception can trigger removal under a live writer. A caller publishing v2 with the current interface would lose its environment on exit. | Before D.3.3, require context-owned supervised execution and explicit failure disposition. Before D.3.5, record a verified, lock-bound retain transition. Test caller exceptions, including KeyboardInterrupt and SystemExit, with and without registered child work. |
| **MEDIUM** | `scripts/prepare_dependencies.py:167?180,372?379,412?440`. Scratch path has no inode check. Environment identity capture is outside its cleanup finally. Cleanup and unlock can supersede primary errors. | Filesystem interruption may leave owned-but-unproven artifacts. A compound failure can lose the initiating category. Same-UID interference is outside the accepted boundary. | Existing injected cleanup test checks residue only. Improve recovery diagnostics and scratch identity evidence in D.3.5. Add a replacement test before relying on automated cleanup. |
| **MEDIUM** | `scripts/prepare_dependencies.py:114?125,151?152`. Probe file read is bounded, writes are not. | Unexpected trusted interpreter behavior can fill scratch storage before timeout. | Bound captured output and overall transaction resources during D.3.3/D.3.5. Verify interpreter provenance, bootstrap, and containment on the target in Phase 1.16.7. |
| **LOW** | `scripts/prepare_dependencies.py:418?419`. OSError translation spans yield. | Caller file errors lose their original type and details. | Define the intended caller exception contract in the D.3.3 handoff and test it. |

Recommendation: provisional Windows evidence only. Resolve the known-writer lock defect and signal/supervision concerns in a narrowly scoped corrective phase before Linux checkpoint or D.3.3. Defer cumulative budgets, durable success and recovery metadata, D.2's existing power-loss and lock-duration questions, and production VM checks to their documented phases. D.2 acceptance remains intact.

## Validation evidence

Windows Python 3.14.5, explicit project interpreter, synthetic settings, disabled dotenv and established socket guard. Focused candidate/dependency run collected 92: 17 passed, zero failed, 75 skipped. Finance collected 338: 338 passed, zero failed or skipped, 100% focused statement coverage. Full suite collected 585: 474 passed, zero failed, 111 skipped, one existing dependency deprecation warning.

| Statement coverage | Windows result |
| --- | --- |
| Overall | 73%, 4,184 covered / 5,721 statements |
| app aggregate | 96%, 180 / 188 |
| Personal Finance production | 100%, 408 / 408 |
| Shared Telegram transport | 100%, 56 / 56 |
| Exact-SHA preparation | 27%, 119 / 449 |
| Dependency preparation (full and focused) | 18%, 49 covered, 229 uncovered, 278 total |

Dependency preparation uncovered ranges: 54?60, 64?76, 81?92, 104?152, 156?163, 168?180, 187?201, 218?227, 238?311, 326?419, 425?440. Windows omits the Linux implementation paths. This percentage alone is not a defect or acceptance threshold. Temporary coverage files were used and tracked .coverage was unchanged. Ruff, Black, strict MyPy, pip check, Python 3.12 grammar and Git whitespace checks passed. Python 3.12 and 3.14 Linux runtime evidence for D.3.2 remains pending.


## D.3.2-V.1A correction record

**Local correction implemented. Linux runtime verification remains pending.** The earlier B1/H1/H2 findings above describe the pre-correction implementation. The accepted D.2 evidence applies to its original checkpoint. Reverify the new guard decision in D.2 and both runners on Linux.

### Writer and lock lifetime

B1 arose because attempt unwind explicitly unlocked and closed the parent fd even when bounded process-group escalation failed. Inheritance alone cannot help when an explicit LOCK_UN applies to the shared open file description. A child may also close its fd or escape tracing. Unbounded holding until a compromised process exits conflicts with the bounded recovery policy. A post-failure marker can fail to publish at the exact point protection is needed.

Keep one existing operations.lock. Python holds its own descriptor and explicitly unlocks and closes on exit. The Bash runners continue holding fd 7 as documented. The dependency subprocess uses a new session and close_fds without passing the operations descriptor. Instead, before any supervised child is allowed to spawn, the current locked attempt exclusively creates `shared/state/dependency-writer-inflight.json` with owner-only permissions, writes and fsyncs the record, then fsyncs the directory. Contents are exactly schema_version (integer 1), release_sha (canonical commit), attempt (generated private scratch basename), and reason (constant writer_termination_unconfirmed_if_abandoned). There are no credentials, raw command data, process diagnostics or sensitive paths. Readers require absence, so a symlink, wrong type, malformed, broad-mode, or partially written entry blocks without being followed or parsed.

The armed entry is transient only while the owner proves safe completion. The owner disarms its own verified inode under lock after confirming process termination. An abandoned entry is the persistent recovery guard. A spawn without a process handle or failed bounded escalation preserves the already-armed entry, v1 metadata, .venv if created, and scratch. A caught child error inside the caller cannot clear the supervisor's unresolved state. Ordinary entries acquire the same lock first. Both Python preparation operations reject with dependency_recovery_required from the lock boundary. D.2 may still create its isolated staging tree before its existing publication lock, then cleans that tree on rejection. It does not publish or reuse an existing release. Both Bash runners check for the name via bounded-scope directory enumeration under lock and exit through existing preflight status 78. Enumeration errors fail closed. Existing contention codes and application lock waits are unchanged. Future activation/rollback must use the same gate.

If exclusive creation or sync fails, no supervised writer starts and the attempt fails with dependency_guard_arm_failed. A partial entry, if created, stays blocking. There is no second write required after a writer survives. On parent death the kernel drops the parent lock, but the synchronized guard is still present on the trusted local filesystem. No code automatically removes a pre-existing or retained guard. Administrative recovery is deferred: verify affected writer identity and termination, inspect the release and scratch under controlled exclusion, then remove the guard only by an explicitly authorized procedure. Filesystem loss, malicious same-UID modifications, detached writers and host/process containment remain separate verification concerns.

### Signal handling and live interface

H1 came from installing SIGTERM handling only around wait. The main-thread attempt now latches SIGINT and SIGTERM before lock acquisition and retains the handlers through launch, registration, group inspection, escalation, reaping, cleanup and unlock. Signals request cancellation rather than raising asynchronously during these steps. The wait polls an elapsed deadline and cancellation. The original handlers are restored on exit. Programmatic KeyboardInterrupt/SystemExit still unwind and preserve guarded state if termination is uncertain. Non-main-thread attempts are rejected. SIGKILL and host loss can bypass Python handlers, which is why the disk guard precedes launch.

H2 is addressed with a private synchronous supervisor stored on the live attempt. Only the validated base and environment interpreter are admitted, main-thread and live status are required, concurrent subprocess runs are rejected, and stale results cannot start work. The supervisor owns the process handle, checks the remaining process group after leader exit, escalates TERM then KILL on bounded waits, and reaps the direct child. D.3.3 must use the live context's supervised operation, not start independent background work or reopen a saved environment path. No generic public executor, package install, v2 metadata or persistent success transition was added. Process groups do not provide complete containment for descendants that detach. Production supervisor/egress/admission checks, cumulative deadlines, dependency verification and v2 publishing, recovery CLI, activation and rollback remain later work.

### Verification

Added 27 cases: two portable signal/thread checks and 25 Linux cases. Linux cases exercise a competing real flock while a writer is active, descriptor closure followed by guard enforcement, live-writer retention after injected escalation failure, an actual TERM-resistant orphan requiring KILL, unsafe guard forms in the preparation paths and both runners, guard create and sync failures, caller exception cleanup, stale scope, and signal boundaries from launch through teardown. Test-created subprocesses are bounded and cleaned in finally blocks. Windows cannot establish those Linux behaviors.

Windows Python 3.14.5: focused candidate/dependency/runner suite 155 collected, 19 passed, 136 skipped. Finance 338 passed. Full suite 612 collected, 476 passed, 136 skipped, zero failures. The two added portable cases explain the increase in passes from 474. The 25 additional Linux cases explain the increase in skips from 111. Ruff, Black, MyPy, pip check, Python 3.12 grammar and Git whitespace checks passed.

Coverage measured with temporary files: 70% overall (4,245 / 6,067), 96% app, 100% Personal Finance and shared Telegram transport, 26% D.2 (120 / 457), 20% D.3.2 (72 / 369). The additional skipped code and tests explain the changed Windows denominators; they are not Linux execution evidence. Dependency preparation uncovered: 65?71, 82?111, 115?121, 125?137, 169?205, 218?287, 293?300, 305?317, 324?338, 355?364, 375?449, 464?570, 576?591. Exact-SHA preparation uncovered: 89?92, 105?124, 128?141, 145?152, 156?159, 163?172, 188?189, 198, 204, 206, 208, 211, 218?234, 238?251, 260?261, 274?278, 282?301, 306?359, 372?406, 412, 435?481, 485?498, 502?521, 525?543, 554?610, 614?644, 648. No coverage threshold is imposed.

Before publication approval, review the correction and require Linux evidence for real process and flock behavior, guard enforcement and the 612-test full inventory per runtime. D.3.3 and production remain unauthorized.


## D.3.2-V.2 checkpoint gate

**Blocked before staging.** At HEAD `083e8b8c4ffc40407aac22e4655622c67801fef3`, the 19-path baseline matched. The Python paths still check the guard under the shared lock, and the context-owned supervision and signal latch are present. The shared Bash runner's guard condition on line 231 contains a literal plus after the OR operator. When directory enumeration succeeds, Bash tries to execute a command named plus instead of testing the nonempty result. A synthetic Git Bash condition printed command not found and bypassed. Bash syntax validation passes because this is syntactically valid. Both application runners source this helper, so a present guard can permit execution. The Linux guard regressions cover this behavior but were skipped on Windows.

The smallest correction is to remove the stray token and restore the conditional, then verify the command behavior and run the existing runner guard cases on Linux. No executable or test changes were made during V.2. Linux runtime verification, D.3.3 and deployment remain blocked. After an approved correction and local checkpoint, D.3.2-V.3 must use the dedicated validation branch and verify both Linux runtimes with 612 passing tests per runtime, zero skips, both JUnit gates, static and dependency checks, Git capability and skipped deployment. Changed D.2 and runner behavior requires regression verification. Administrative recovery, production process containment, filesystem durability and host-failure behavior remain deferred. Historical D.2 acceptance is unchanged.


## D.3.2-V.2A narrow runner correction

The extracted original conditional passed Bash syntax checks but executed a literal plus command after the OR operator and permitted a real synthetic guard file. The correction removes the stray token and puts the existing nonempty-result test on the following line. No Python, tests, workflows or manifests were changed. The guard remains under the shared lock and keeps the same status 78 path.

The corrected actual conditional was checked in Git Bash on Windows with synthetic enumeration outcomes. Success with no output permitted execution. Success with a guard blocked. Failure blocked with and without output. Real temporary regular, empty, malformed and directory guards blocked, an absent guard permitted, and an absent state directory blocked on actual enumeration failure. Local symlink creation was unavailable, so both symlink types remain pending Linux evidence. Bash syntax still passes without the former command error.

The existing parameterized runner guard test asserts status 78, the expected category, preserved guard identity and no synthetic application start for both runners. It covers regular valid, malformed, broad-mode and dangling symlink entries. Existing normal runner and contention tests retain the absent-guard and lock baselines. Placement of the check after lock acquisition was reviewed directly. The original bypass would fail the guard assertions.

Windows validation retained 612 collected, 476 passed and 136 skipped, including 155 focused deployment cases with 19 passed and 136 skipped. All 338 Finance cases passed. Statement coverage remained 70% overall, 96% app, 100% Personal Finance and shared Telegram transport, 26% exact-SHA preparation and 20% dependency preparation. B1's shared-runner bypass is corrected locally. Linux verification and full D.3.2 acceptance remain pending. Resume V.2 checkpoint review only after separate approval.


## D.3.2-V.2 resumed checkpoint

V.2A is accepted locally. The resumed V.2 review repeated the corrected Git Bash truth table and syntax checks. A present guard or failed enumeration returned 78, and successful empty enumeration permitted execution. Symlink creation was unavailable. The B1, H1 and H2 controls and existing Linux tests remain in the checkpoint. Windows validation collected 612 cases with 476 passes, 136 Linux skips and zero failures. Focused deployment had 19 passes and 136 skips out of 155. Finance passed all 338. Coverage remained 70% overall, 96% app, 100% Finance and shared Telegram transport, 26% exact-SHA and 20% dependency preparation. Static checks, pip check and Python 3.12 grammar passed. Linux verification must include changed D.2 and runner behavior. D.3.3 remains blocked.


## D.3.2-V.3B

## D.3.2-V.3B interpreter fixture correction

Owner-supplied logs completed the review of run 47632607354, run 15, attempt 1, on checkpoint 03d0fdb18c632a09113cc2eab830bbfa7cc4c681. Ubuntu 26.04.1 LTS and Git 2.56.1 were reported on both legs. Python 3.12.16 completed in 22.84 seconds and Python 3.14.10 in 13.50 seconds. Each collected 612 with 587 passed, 25 failed, zero skipped and 89% overall coverage. JUnit XML was generated. Pytest failed before the JUnit gate ran. Python 3.14 reported the existing Google GenAI warning. Static quality, dependency consistency and Linux/Git capability checks passed. Deployment skipped.

On each runtime, all 338 Finance, 85 original AI News, 34 other existing, 63 exact-SHA and 44 runner cases passed. Dependency preparation passed 23 of 48. The corrected shared runner guard has Linux regression evidence, and the historical D.2 acceptance stands.

All 25 failures returned base_python_path_untrusted at the published _trusted_base ancestor validation. Hosted Python used the CI toolcache. The exact failing entry, UID and permission bits are unavailable. The attempt fixture resolves sys._base_executable, falling back to sys.executable, and its real-venv test creates a temporary alias of that interpreter. Other uses select the fixture's default interpreter. The affected cases were:

| Group | Blocked cases | Count |
| --- | --- | ---: |
| Real bootstrap | test_real_scoped_venv_is_created_at_final_path_and_removed | 1 |
| Bootstrap fault injection | test_bootstrap_failures_cleanup_only_owned_environment: creation, probe-failure, probe-timeout, timeout, interrupt, missing-python, prefix, pip, post-source, cleanup, unconfirmed-writers | 11 |
| Live writer | test_live_writer_recovery_guard_blocks_after_lock_unwinds | 1 |
| Guard publication | test_guard_publication_failure_does_not_spawn: create, fsync | 2 |
| Caller unwind | test_caller_unwind_revokes_scope_and_releases_lock: RuntimeError, KeyboardInterrupt, SystemExit | 3 |
| Signal boundaries | test_signals_are_deferred_until_supervised_cleanup: launch, registered, wait, inspection, termination, teardown | 6 |
| Surviving descendant | test_parent_exit_and_term_resistant_descendant_are_reaped | 1 |

A fully copied interpreter is impractical for this correction. A lone binary cannot establish matching shared libraries, prefix, stdlib and ensurepip. A full copy requires a trusted ancestor chain and validated relocatability on both runtimes, with added disk and cleanup cost. A symlink resolves back into the toolcache. No installation or permission changes were performed.

The test-only attempt fixture first calls the real validator. It adapts only the specific untrusted-path error for the actual selected base or its explicit temporary alias resolving to the same executable. It computes the digest from real executable bytes. Invalid paths, missing files and other trust errors still take the original route. This adaptation does not attest trust of the hosted toolcache. Version and prefix probes, real venv, actual guards, flock, process supervision, signals and cleanup retain their production paths. No production or workflow changes were made.

Nine security cases were added: portable rejection of parent traversal and missing interpreter, plus Linux cases for valid executable, valid alias, non-executable file, group- and world-writable executables, unsafe parent and wrong ownership. They invoke the real validator independently of the attempt fixture. For the Linux fixture, only ancestors outside the synthetic trust tree are normalized in test observations. The wrong-owner case also injects a UID for its one file. The executable is never run by these isolated validator tests.

Windows collected 621 tests: 478 passed, 143 Linux skips, zero failures. The focused deployment suite collected 164: 21 passed, 143 skipped. Finance passed all 338. Dependency preparation now has 57 cases. Coverage: 70% overall (4260 of 6122), 96% app (180 of 188), 100% Finance and shared Telegram transport, 26% exact-SHA (120 of 457), 21% dependency preparation (76 of 369). Ruff, Black, strict MyPy, pip check, Bash syntax and Python 3.12 grammar passed. The 25 blocked scenarios and seven Linux trust cases require hosted Linux execution. Next acceptance target is 621 passes and zero skips per runtime, with both JUnit gates and skipped deployment. D.3.2 stays unaccepted pending verification.


## D.3.2-V.3C

V.3C reviewed the actual diff. The fixture calls the unchanged validator first, handles only its exact untrusted-path category for the selected interpreter or explicit alias, verifies resolution and hashes the original executable. Its monkeypatch is test-scoped. Independent trust cases call the real validator with real fixture modes and narrowly controlled outside-ancestor and designated-owner observations. The 25 safety assertions remain intact. Windows rerun confirmed 478 passed and 143 skipped from 621, focused deployment 21 passed and 143 skipped from 164, and all 338 Finance cases passed. Ruff, Black, strict MyPy, pip check, Python 3.12 grammar, Bash syntax and whitespace checks passed. Coverage remains the measurements above. The local checkpoint is eligible for review. Linux and production verification remain pending.
