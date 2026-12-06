# D.3.1 / D.3.1A dependency environment design and contract

**Status:** Design finalized for owner review. D.3.2 requires explicit implementation approval. Production deployment requires separate authorization.

## Boundary and current implementation

D.2 publishes verified committed source at `releases/<sha>` and records strict schema v1 in `.release.json` with source prepared, dependencies not installed, validation not run and activation inactive. It reads local Git objects through the restricted wrapper. Its reuse check compares the exact metadata shape, tracked bytes, file set and modes. The runtime digest is SHA-256 over `requirements.txt`, a NUL, its exact committed bytes and a final NUL. Null is valid for D.2 but ineligible for D.3. The Bash runners already default to `<app_root>/.venv/bin/python` if no explicit interpreter override is supplied. D.3 prepares the environment and records evidence. D.4 owns application imports and configuration validation. Activation and rollback are later steps.

This design follows the approved release-specific environment boundary in ADR-035 and the release layout. It supersedes the earlier infrastructure design suggestion to reuse the old environment for an unchanged manifest. Keep the active and previous environment with their own releases. Environment retention makes rollback independent of package index availability, subject to availability and compatibility of the base interpreter.

## Eligibility, ownership and coordination

1. Require an exact full SHA, a trusted local object database with the commit and tree, and a canonical release path directly under the authorized releases directory. Reuse D.2's path, ownership and private-mode checks. Reject symlinked or ambiguous release paths, malformed pointers and missing or mismatched metadata.
2. Acquire the same `shared/state/operations.lock` used by D.2 and both runners before any release mutation. Under the lock, reject a target named by current or previous even for a reuse request. Reverify metadata, full source, and the on-disk manifest fingerprint against committed objects. Reject an unexpected environment before opening or executing anything within it.
3. Initially hold the lock through preparation and metadata publication. This is a deliberate maintenance-window tradeoff: it prevents cooperating activation and application work during a bounded install on the small VM. Lock acquisition can use the existing 600-second deployment bound. It is distinct from execution deadlines. Do not nest lock acquisition. Future shorter lock scopes require a separate concurrency design. The lock is advisory and assumes a trusted deployment UID and protected parent directories.
4. Accept pristine schema v1 with an absent `.venv` for creation. Accept schema v2 with the exact D.3 state only for read-only revalidation and idempotent success. Reject contradictory or later lifecycle states. Recheck source, paths and pointers immediately before recording success while still holding the lock.

### Minimum verifier extension

Keep pristine D.2 behavior unchanged. Extract or reuse its committed-source checks in D.3 with an explicit state-specific allowance for exactly one root-level `.venv` directory and the canonical `.release.json`. Validate the environment separately and prune only that verified directory from the source walk. Store inventory inside metadata. No source file, generic path prefix, cache, or other operational artifact becomes exempt. D.2 continues rejecting a release advanced beyond its schema v1 reuse contract and never overwrites it.

D.4 may later allow one exact configuration symlink leaf only in an appropriate lifecycle state, after checking its target against deliberately approved shared configuration. D.3 rejects that link. Venv symlinks remain confined to the operational subtree policy and do not change source symlink rejection. Tests must show that extra files, lookalike operational names, changed tracked files and unexpected links fail in both pristine and advanced states.

## Interpreter and final path

Require an operator-specified absolute path to a trusted, approved base CPython executable. The VM audit observed Python 3.12.3 and an existing working venv, which does not establish fresh bootstrap capability. Production requires approved CPython 3.12. Development and CI validate deployment tooling on 3.12 and 3.14; this does not require installing 3.14 on the VM. In Phase 1.16.7 verify OS-provided venv and ensurepip capability, base identity and Git capability using separately approved checks.

Validate the base executable's real target, ownership and trust boundary, version, ABI, platform and that it is a base interpreter. Probe from a neutral working directory with a controlled environment and isolated Python invocation. Create standard venv with bundled pip at the final absolute `releases/<sha>/.venv` path using an approved restrictive child umask. Never create elsewhere and move into place. Generated script shebangs and environment configuration can reference the absolute location. Use `.venv/bin/python` on Linux and `.venv/Scripts/python.exe` only for portable tooling tests. Do not activate a shell environment or resolve python or pip from PATH. [Python venv documentation](https://docs.python.org/3.12/library/venv.html)

Exclusively create the absent environment root beneath the verified release, with deployment-account ownership and private access. Refuse a pre-existing directory, file or link unless it belongs to a valid verified v2 environment on the reuse path. Validate `pyvenv.cfg` and permitted interpreter links before invoking the environment executable. Permit standard interpreter aliases resolving to the approved base executable and expected internal venv links, such as Linux `lib64` when applicable. Reject dangling links and external targets other than the explicitly allowed base executable. No write should follow an unexpected link. Verify `sys.prefix` is the intended environment, `sys.base_prefix` matches the approved base and differs from the prefix, and system site packages are disabled in `pyvenv.cfg`. Verify exact interpreter identity, environment-local pip, and site-package paths within the environment. Recheck identity before reuse or later activation if the OS interpreter has changed.

## Runtime install policy

Install the verified `requirements.txt` with the explicit release interpreter and bundled pip. Accept today's exact name/version pins and comments. Reject requirements directives, recursive inputs, substitutions, extras or markers outside the approved grammar, editable installs, local paths, VCS and direct URLs. Recheck the manifest immediately before installation and before metadata publication. The deployment tool may impose the fixed transitive exception below through a separately controlled constraint. The candidate manifest cannot supply that constraint or select another profile.

| Installation model | Assessment |
| --- | --- |
| Standard pip with source builds | Maximizes compatibility. It lets the resolver select unreviewed source artifacts, run build backends and potentially compile native code. Broad source builds are unsuitable as an automatic fallback on the small VM. |
| Strict wheels from approved index | Useful default. Prior Linux CI built a wheel from the `sgmllib3k==1.0.0` sdist in the feedparser dependency chain. A compatible prebuilt wheel was not established. Strict wheel-only may therefore fail even with the current runtime pins. |
| Controlled wheelhouse | Eventual offline option. Build and approve the exception wheel in an isolated build job, collect target-compatible wheels and an artifact digest manifest, then install using `--no-index` and a trusted local wheel source. Verify all hashes before installation and keep inventories by platform and ABI. No wheelhouse implementation in D.3.1A. |
| Narrow source exception | Recommended initial compatibility path, subject to explicit approval. Permit only the reviewed pure-Python `sgmllib3k==1.0.0` source artifact. Keep regular runtime dependencies and build requirements wheel-only. Fail if another sdist or native build is required. |

Keep feedparser and the transitive package unchanged. Earlier CI evidence demonstrates a source-to-wheel build in those jobs. It does not establish index inventory, compatibility on either future target, or VM resource costs. A pure-Python build still executes backend code and can resolve build requirements. Retain pip build isolation, keep the build process under the same egress and deadline policy, and require reviewed artifact identity (including an approved SHA-256 for the exception), wheel output tags and no native compilation. Use the strict wheels profile until the exception is approved. A candidate implementation may evaluate pip's per-package format controls plus an exact constraint and independent artifact verification. A name-only format exception is insufficient to enforce the approved version or digest. If the bundled pip cannot reliably enforce these conditions, fail closed and defer the online exception rather than widening policy. [pip install format controls](https://pip.pypa.io/en/stable/cli/pip_install/) and [pip build isolation](https://pip.pypa.io/en/stable/reference/build-system/)

Before approving a real production installation, verify the runtime-only resolution, dependency and build artifact types, exact exception identity, and successful isolation and `pip check` for Linux CPython 3.12 at the target ABI and architecture. Exercise Linux 3.12 and 3.14 compatibility in verification with separately approved inputs. Verify bundled pip flag behavior, build requirements, process and egress containment, and measured resource headroom.

### Package source and egress boundary

- Proposed online profile uses only the official PyPI Simple index at `https://pypi.org/simple/` with approved HTTPS artifact downloads from `files.pythonhosted.org`. No extra indexes, candidate-supplied find-links, trusted-host bypass, index credentials, automatic pip upgrades, or automatic deployment retries.
- Use an explicit index argument, verified HTTPS, no input, disabled version checks and keyring, and zero network retries. Construct an allowlisted environment, neutral working directory and private home/temp/cache. Suppress inherited pip and Python overrides and dotenv, and disable config loading with `PIP_CONFIG_FILE=os.devnull`. Verify effective defaults on the bundled pip. Never forward raw proxy, certificate, or authentication settings from the caller. Use a fresh controlled cache or disable it to prevent unreviewed cached artifacts. [pip configuration](https://pip.pypa.io/en/stable/topics/configuration/)
- Requirements filtering and pip flags describe the resolution policy. Redirects, package metadata and build hooks may initiate other requests. Before production online use, require actual egress enforcement for the installer and descendants, limited to the approved HTTPS hosts through verified network controls. Reject unapproved redirect destinations and transitive direct references. Configuration checks cannot substitute for network enforcement. If this boundary cannot be enforced on the VM, block online installation and use a separately approved offline wheelhouse design.
- Phase 1.16.7 must verify DNS, TLS, approved host reachability through the actual service environment, proxy requirements, trusted CA behavior and egress enforcement for subprocesses. Any proxy or custom CA requires explicit operator approval. Keep credentials out of arguments, metadata and diagnostics.

## Resource, timeout and maintenance policy

All new values are provisional ceilings or admission floors, pending measurement and owner approval. Existing application acquisition stays at 60 seconds. Deployment acquisition remains bounded at 600 seconds. Neither value caps how long a holder owns the lock.

| Operation | Proposed limit | Treatment |
| --- | --- | --- |
| Venv creation | 120 s | Per process group, configurable within an approved ceiling |
| Install | 600 s | Per process group, including resolution, downloads and builds |
| Interpreter validation | 30 s per probe | Base and environment probes each bounded |
| Dependency consistency | 60 s | Offline pip check |
| Inventory | 60 s | Offline inventory collection |
| Network socket timeout | 30 s | Per network operation, not a wall-clock install deadline |
| Network retries | 0 | Fixed initial safety policy |
| Concurrent installations | 1 | Fixed, across releases, using the shared lock |
| Available memory | 512 MiB minimum | Configurable admission floor, use host/cgroup headroom where available |
| Available disk | 2 GiB minimum | Configurable admission floor, check staging/temp and final filesystem separately when distinct, plus inodes |

Propose a separate **960-second total lock holding budget** from acquisition through final validation, with a reserved termination and cleanup margin inside that budget. Clamp each subprocess deadline to the remaining budget minus the reserve. Acquisition time is additional, so the nominal full attempt can reach 1,560 seconds. If containment or cleanup cannot be confirmed at deadline, retain the incomplete state and report it for review. A ceiling is an operational watchdog target, not a guarantee that kernel I/O or process teardown always completes on time.

Start installer and build subprocesses within a supervised process group. On timeout or interruption, stop launching work, send TERM to the group, wait a bounded grace period, send KILL to surviving members, and reap children before deletion or validation. A child may outlive its parent or escape a process group. Require a suitable supervisor or process containment in production, including verification for descendants before releasing operation ownership. If a writer cannot be ruled out, do not promote, delete or resume the environment. Record a recovery requirement. Advisory locks alone do not prove a detached build has stopped.

The prior VM audit recorded 952 MiB total memory, approximately 669 MiB available at inspection, and no swap. The proposed floors do not predict peak build or install use. Measure baseline and peak available memory, cgroup limits and peak installer memory, free bytes and inodes, environment/temp/cache sizes, cold and warm durations, lock hold time, and termination behavior during Phase 1.16.7. Do not set retention or take on native builds using the audit snapshot as a benchmark.

Recommend **10:00?22:00 IST (04:30?16:30 UTC)** for owner-approved runs. It avoids the stated 06:00 IST AI News and proposed 07:05 IST Finance starts on paper. Actual completion times, catch-up jobs and manual runs are unverified. Confirm the effective automatic reboot configuration, timezone and pending reboot state before choosing a slot. The repository audits reviewed here do not specify an independently verifiable reboot time. Factor in update activity and the full acquisition, execution and cleanup budget. Start only when there is sufficient remaining time and no expected conflict. An application waiting on the shared lock may hit its existing 60-second limit. The proposed window is operational guidance. Enforced orchestration and any scheduler changes require separate owner approval.

## Reproducibility and rollback

Runtime pins are requests 2.34.2, feedparser 6.0.12, python-dotenv 1.2.2, openai 2.44.0, google-genai 2.10.0 and tzdata 2026.3. Development separately pins Ruff, Black, MyPy, pytest and pytest-cov. Neither manifest fully pins transitives or records artifact hashes. Neither declares platform-specific entries or environment markers. Transitive resolution and wheel compatibility can still vary by Python, ABI, platform, index contents and time. The D.2 digest identifies the manifest only.

| Approach | Benefit | Limits and operating cost |
| --- | --- | --- |
| A. Direct pins plus inventory | Fits the existing manifests and both CI versions with little maintenance. An intact retained environment supports rollback. | Captures what was installed. Rebuilds may resolve different transitives or artifacts. |
| B. Resolved constraints or lock | Narrows versions and improves repeatability. Generate and validate for each supported Python/platform combination or use reviewed markers. | Requires refresh and CI validation across Linux and Windows. Version locks alone do not authenticate artifact bytes. |
| C. Hash-verified installation | Validates approved artifacts and exposes unpinned requirements. | Requires resolved transitives and reviewed hashes for supported wheels across targets. Adds update and CI work. |
| D. Controlled wheelhouse | Supports offline installs and avoids native builds on the VM. Can pair with locks and hashes. | Requires trusted artifact generation, transport, storage and retention. Multi-platform wheels increase disk use. |

Start with A and the controlled wheel profile plus only the separately approved source exception described above. Collect evidence for installed versions and retain the release/environment pair. Consider B and C next if rebuild equivalence or artifact verification becomes required. Adopt D when offline or strict egress requirements justify the added storage and operational work. No new lock format or dependency tool is selected.

## Exact proposed metadata schema v2

All fields below are mandatory and all other keys are rejected at every level. Reject duplicate JSON keys and invalid types. D.2's exact schema v1 parser remains unchanged. D.3 dispatches by exact integer `schema_version` and rejects unknown versions. The v2 proposal is for `.release.json` only.

| Top-level field | Type and validation |
| --- | --- |
| `schema_version` | Integer exactly `2` (boolean invalid) |
| `commit_sha`, `source_tree_sha` | Strings, lowercase 40 hex, independently verified against directory and committed Git objects |
| `source_status` | String exactly `source_prepared` |
| `source_verification_method` | String exactly `git_tree_blob_objects` |
| `prepared_at` | Original v1 canonical UTC seconds string, preserved |
| `dependency_manifest_sha256` | Non-null string of 64 lowercase hex, matching D.2's fingerprint over the name, NUL, committed contents, NUL |
| `dependency_status` | String exactly `installed` |
| `lifecycle_state` | String exactly `dependencies_installed` |
| `validation_status` | String exactly `not_run` |
| `activation_status` | String exactly `inactive` |
| `dependency_environment` | Object with exactly the fields in the following table |

| Dependency environment field | Type and validation |
| --- | --- |
| `relative_path` | String exactly `.venv`; resolve and validate independently before use |
| `prepared_at` | Canonical UTC seconds string, at or after original `prepared_at` |
| `python` | Exact object with string fields `implementation` (`cpython`), `version` (approved final major.minor.patch), `platform` (verified platform identifier), `architecture` (verified machine identifier), `abi` (verified interpreter ABI), and `base_executable_sha256` (64 lowercase hex of trusted resolved base executable bytes). Compare against the approved interpreter and observed runtime. |
| `pip_version` | String, canonical valid distribution version, matching the environment-local pip |
| `installation_policy` | Exact object with strings `profile` (`wheels_only_v1` or `sgmllib3k_source_exception_v1`) and `source_id` (initial online profile uses `pypi_official`), plus `source_exception_sha256` (null for wheels only, otherwise approved lowercase 64-hex sdist digest). Future offline policy needs a reviewed profile and source identifier. No URLs or credentials. |
| `inventory` | Nonempty array of exact objects with string `name` and `version` fields. Normalize names by lowercasing and replacing each run of hyphens, underscores or dots with one hyphen. Reject duplicates after normalization and invalid names or versions. Sort by canonical name, record environment-local pip and all installed distributions, and validate pinned direct requirements independently. |
| `inventory_sha256` | String of 64 lowercase hex, SHA-256 of compact sorted-key canonical UTF-8 JSON for the inventory array, without trailing newline |
| `pip_check` | String exactly `passed`, recorded only on an actual successful check |

Bindings to the release and requirements come from the top-level SHA and digest. Avoid competing copies in the nested object. Canonical timestamps use `YYYY-MM-DDTHH:MM:SS+00:00`, parsed and round-tripped. Publish compact sorted-key canonical UTF-8 JSON with one final newline using an exclusive private temporary file, flush and fsync, atomic replacement and readback under the lock. Reject inconsistent v2 state on read. Directory fsync and power-loss recovery remain deferred. The inventory digest verifies consistency of names and versions, not package provenance, wheel bytes, or every installed file. The interpreter digest is evidence of the base executable, not a fingerprint of its entire OS or standard library.

### State transition and interrupted environments

1. **Eligible:** schema v1, `source_prepared`, `not_installed`, no `.venv`. Verify source and runtime manifest under the shared lock. Publish no new metadata during interpreter probing.
2. **In progress:** exclusively create `.venv` at its final path. Keep the schema v1 record unchanged during bootstrap, install, interpreter/dependency checks and inventory creation. Ownership of the created directory stays in the locked attempt, not inferred from a path or old metadata after interruption.
3. **Success:** after all checks, atomically replace v1 with matching schema v2, `dependencies_installed`, `installed`, `not_run`, `inactive`. This state means dependency-ready for D.4, with application validation still required. A later read-only reuse must corroborate all evidence. Neither pointer changes.
4. **Failure/interruption:** ordinary failure can return to pristine v1 only if all descendants are gone and attempt-owned artifacts were safely removed. Existing `.venv` plus schema v1 is incomplete or ambiguous, never reusable or automatically promoted. Refuse deletion, repair, or overwrite. Explicit recovery must establish absence of writers, verify pointers and ownership, and authorize cleanup before retry. If publication may have occurred, reconcile the on-disk v2 record and environment under the lock. Do not replace v2 with v1 on uncertainty.

Verification uses the release interpreter in the controlled environment to check identity, isolation, local pip, direct pins and offline `pip check`. Validate site-package and executable boundaries independently of package reports. `pip check` verifies declared compatibility, while application import, binary ABI behavior, configuration, smoke testing and live API use require separate evidence. [pip check documentation](https://pip.pypa.io/en/stable/cli/pip_check/)

## Failure, retry and artifact ownership

| Failure or state | Result and retry policy |
| --- | --- |
| Missing or unsupported interpreter, no venv capability, invalid source or unsafe paths | Fail preflight with no environment creation. Retry only after correcting the prerequisite and rerunning eligibility checks. |
| Exclusive creation, venv bootstrap or missing pip failure | Leave source state unchanged. Clean only artifacts proven created by this operation after children exit. Retry only after clean inspection. |
| Pip install, download timeout, unavailable wheel, build rejection, disk or memory exhaustion | Abort the operation, terminate and reap children, then clean proven owned artifacts. Preserve ambiguous remnants. Retry requires an operator decision after fixing the cause. |
| Dependency check or inventory failure | Leave v1 metadata intact. Remove only confirmed attempt-owned files, or preserve for inspection if ownership or cleanup is uncertain. |
| Metadata replace or post-write validation failure | Inspect the canonical metadata and environment under lock before retry. Old v1 plus partial environment is not reusable. An exact validated v2 may be returned as already prepared. Never guess the outcome of a failed write. |
| Process interruption or incomplete environment found on entry | Reject automatic reuse or deletion. Inspect safely under the same lock, confirm no writer survives, then explicitly quarantine or clean through a later approved recovery procedure. |
| Existing valid environment | Revalidate source, matching base interpreter, pip health and inventory. Return idempotent success without reinstalling or changing metadata. |
| Mismatched fingerprint, inventory, executable or unexpected environment path | Reject and preserve for inspection. Do not repair, chmod, delete or overwrite. |

The attempt may retain sanitized stage/status and private remnants for inspection. No automatic retry or cleanup of existing artifacts. Lock release failure after a completed metadata replace must be reconciled against the actual v2 state in D.6/D.7. Never modify current, previous or their environments. Failed candidates are ineligible for D.4 or activation.

## Implementation sequence and gate

| Phase | Scope |
| --- | --- |
| D.3.2 | Implement eligibility and the exact state-aware source verifier boundary before any venv creation. Add a locked, bounded creation primitive at the final path. |
| D.3.3 | Add controlled runtime-only installation, explicit package policy, and supervised process handling. |
| D.3.4 | Add interpreter/prefix and dependency verification, inventory validation and offline pip check. |
| D.3.5 | Integrate the single locked transaction, strict schema v2 publication/readback, idempotent reuse, failure isolation and recovery reporting. |
| D.3-V | Run focused local and Linux verification with both supported interpreters and approved offline fixtures. Verify policy enforcement independently of application execution. |

### D.3.2 implementation handoff

- Proposed files: `scripts/prepare_dependencies.py` and `tests/test_prepare_dependencies.py`. A narrowly scoped refactor in `scripts/prepare_release.py` may expose shared strict source/pointer validation and a caller-specified exact operational allowance. Existing D.2 entry points, schema v1 behavior and tests remain intact. Do not add another deployment framework.
- Proposed Python interface: `dependency_preparation(deployment_root, source_repository, commit_sha, base_python, *, lock_wait_seconds, venv_timeout_seconds)` as a context-managed preparation attempt, yielding validated paths and identity for a later installation step. Inputs are explicit absolute paths and exact SHA. Production requires approved 3.12; any 3.14 allowance is limited to an explicit testing policy. No production CLI that leaves a bootstrap-only candidate behind in this phase.
- Take the shared operational lock once before checking pointers and mutating the release. Under lock require verified v1 metadata, exact source and manifest, private ownership and absent `.venv`. Validate the selected base before execution. Create only the final venv root and expected standard files using the approved absolute executable with argument vector `<base-python> -I -m venv <absolute-release-venv>`, private child umask, neutral working directory, bundled pip and bounded supervised execution. No shell activation or path relocation.
- Check the expected root, config, and interpreter-link policy before yielding. The context retains the lock and lifetime ownership across its caller's work. Its D.3.2 exit cleans only proven attempt-owned artifacts after definitive child termination. Incomplete or ambiguous remnants require recovery. A successful bootstrap in a scoped test proves creation only. D.3.5 will add the success transition before allowing a persistent environment.
- Regression and acceptance: use synthetic exact-SHA releases to verify pristine eligibility, manifest/source tampering, unexpected artifacts, unsafe parent/link paths, protected active/previous pointers, contention, unsupported interpreter, bootstrap failure and timeout/cleanup. Exercise actual final-path venv creation in an authorized temp fixture on Linux, verify invocation arguments and permitted symlinks, and check v1 metadata and unrelated state remain intact. All existing D.2 regressions must remain passing.
- Exclusions: package downloads and runtime installation, dependency inventory and schema v2 writes, reuse of existing venvs, application imports and settings, shared config links, workflow changes, activation, rollback, and VM access.

### Accepted directions and decisions awaiting approval

Accepted: stdlib venv, one non-relocatable environment per release, production Python 3.12 and CI Python 3.12/3.14, explicit interpreter invocation, runtime-only installation, unchanged direct pins, required installed inventory, deferred transitive locking, no mutation of active/previous releases, and no activation during dependency preparation.

Ready for design acceptance: the exact v2 schema and lifecycle transition, strict operational allowance, scoped D.3.2 interface, and staged implementation sequence. Owner approval remains necessary for the proposed PyPI/egress policy, the exact reviewed sgmllib3k source artifact exception, budgets and maintenance window, and implementation. Confirm target interpreter/bootstrap and Git capability, wheels/source exception, egress and TLS, reboot schedule, resource use and timeout containment in Phase 1.16.7. No production defaults have been verified.

## D.3.2 implementation record

The Python-only `scripts.prepare_dependencies.dependency_preparation` context verifies pristine v1 eligibility and holds the shared operations lock through creation, verification, caller use and attempt-owned cleanup. It yields an immutable view of the release, environment, executable and selected base identity only while that context is live. D.3.3 should run its controlled installer inside this context using the same process supervision and provenance. An independent caller cannot resume an existing v1-plus-venv state. D.3.5 must explicitly integrate the success transition before the context can retain a completed environment.

The only D.2 verifier change is an internal default-off allowance for the exact root-level .venv directory, used after the owned environment has been validated. D.2 remains strict. Source content and metadata are verified before and after creation. Config links and extra source files are rejected. The interpreter is selected by absolute path, resolved through legitimate aliases and checked against Linux ownership, mode and CPython version policy. The environment is created at its final path with local bundled pip. Probes check prefixes, isolated site packages, executable bytes and local pip. The temporary home and working directory are private under shared operational state.

The base and environment probes use 30-second subprocess timeouts. Creation defaults to 120 seconds and lock acquisition to the existing 600-second deployment budget. Linux process groups receive bounded TERM and KILL escalation and the direct child is reaped. If termination cannot be confirmed, the environment and private scratch are preserved and a recovery-required error is raised. A bounded attempt cannot guarantee that a detached or uninterruptible process has stopped. The advisory lock is released as the failed context unwinds, and preserved v1 artifacts block reuse. The caller must arrange signal handling when invoking from a worker thread. Hard process termination, process escape and production supervision remain Phase 1.16.7 concerns. No install budgets, schema v2 writes, package downloads, activation or persistent success are introduced here.

Local Windows verification collected 585 cases. Four new portable cases passed and 25 new Linux cases were skipped. Linux verification of the actual temporary venv, shared lock, path and fault cases remains pending. The accepted D.2 Linux result remains historical evidence for its exact checkpoint.


## D.3.2-V.1A writer supervision

Each bootstrap attempt now durably arms a writer guard under the shared lock before launching subprocesses. Only confirmed writer termination allows the owned transient entry to be removed. The live private supervisor is required for future installation. A stale result does not authorize subprocess work. See the [correction and recovery contract](DEPENDENCY_PREPARATION_IMPLEMENTATION_REVIEW.md#d32-v1a-correction-record).
