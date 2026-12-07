# D.3.3.1 — Controlled dependency installation contract and inventory

**Status:** D.3.3.1 design completed. D.3.3.2 is **ACCEPTED / Linux verified** only as a fail-closed installer foundation; operational dependency installation remains disabled. This document does not authorize package-index access, artifact downloads, production installation, or deployment.

D.3.3.3.1 source-build exception findings and proposed architecture are recorded in [CONTROLLED_SOURCE_BUILD_EXCEPTION_DESIGN.md](CONTROLLED_SOURCE_BUILD_EXCEPTION_DESIGN.md). This design does not approve or activate an artifact source.

The labels below distinguish evidence: **VERIFIED** means observed in committed source, manifests, local installed metadata, or previously reviewed hosted logs; **NOT VERIFIED** means the available evidence cannot establish it; **PROPOSED** is a design choice for review; **DEFERRED** belongs to a later phase or production-readiness gate.

## 1. Existing implementation assessment

### Reusable interfaces

| Interface or guarantee | Assessment |
| --- | --- |
| `dependency_preparation(...)` | **VERIFIED.** Synchronous context manager in `scripts/prepare_dependencies.py`. It verifies exact-SHA source eligibility and pristine schema v1 state, takes the shared operations lock once, creates `.venv` at its final release path, validates it, then yields a frozen `DependencyAttempt`. The context owns the attempt lifetime. On exit, it cleans only the attempt-owned environment; D.3.5 must add the successful persistent-state transition before an environment can be retained. |
| `DependencyAttempt` | **VERIFIED.** Carries release/environment paths, validated environment Python, base Python identity/digest, selected Python version, and a private supervisor reference. It is not a cryptographic capability; callers must use it only inside the live context. |
| Eligibility, source and manifest checks | **VERIFIED.** Reuses `prepare_release` exact-SHA verification, metadata, ownership, active/previous pointer checks and `_manifest_fingerprint`. The runtime digest binds the name, NUL, committed `requirements.txt` bytes, NUL. The manifest is checked during candidate eligibility and source is rechecked around bootstrap. |
| Interpreter validation | **VERIFIED.** `_trusted_base`, `_base_version`, `_check_environment` and `_probe` validate the base and final environment interpreter. Environment pip is checked by invoking the validated venv interpreter with `-I -B -m pip --version`. |
| Process supervision | **VERIFIED.** `_WriterSupervisor.run` only accepts its selected base or validated environment Python, only while active, on the main thread, and with no other writer. `_run` passes an argv list with `shell=False` by default, closed inherited descriptors, `stdin=DEVNULL`, a neutral private working directory and a controlled environment. It starts a new session, waits to a monotonic timeout, checks the process group, escalates TERM/KILL, and reaps the child. |
| Signals, writer guard and lock | **VERIFIED.** `_attempt_signals` defers SIGINT/SIGTERM through cleanup; `_writer_guard` is published and fsynced before a writer starts and remains until the attempt unwinds. The shared `operations.lock` descriptor is owned by the preparation context and remains held through caller work. An unresolved writer retains the guard and causes recovery-required behavior. Do not acquire a second lock. |
| Cleanup and schema v1 | **VERIFIED.** Attempt-owned cleanup checks the release/pointer state and created environment identity. Schema v1 source-prepared metadata is snapshotted and compared; D.3.2 does not publish dependency-installed metadata. Active and previous releases are protected. |
| Timeouts | **VERIFIED.** Existing bounds: lock wait 600 seconds, venv creation 120 seconds, interpreter probe 30 seconds per invocation; process-group TERM/KILL escalation has bounded grace periods. There is not yet a cumulative 960-second attempt deadline or installer-specific timeout. |

No duplicated lock, process-group, signal, guard, or cleanup framework is proposed. A concrete limitation is that the current `_run` environment hard-codes `PIP_NO_INDEX=1`, so an online installation cannot be safely enabled by merely adding `--index-url`. D.3.3 needs a private install-only execution policy while retaining the same supervisor and fail-closed defaults. Current capture behavior is not a package-manager diagnostic interface; installer output must remain bounded and sanitized.

## 2. Runtime dependency inventory

### Committed manifests

**VERIFIED:** At accepted checkpoint `b0e7198ab9fbcae1049c2135522611b45de123e2`, `requirements.txt` contains six exact direct runtime pins:

| Direct runtime requirement | Direct manifest pin |
| --- | --- |
| requests | 2.34.2 |
| feedparser | 6.0.12 |
| python-dotenv | 1.2.2 |
| openai | 2.44.0 |
| google-genai | 2.10.0 |
| tzdata | 2026.3 |

`requirements-dev.txt` separately pins Ruff 0.15.22, Black 26.5.1, MyPy 2.3.0, pytest 9.1.1, and pytest-cov 7.1.0. Its inline comments are annotations; they are not pip options. D.3.3 must use only the committed runtime manifest, never the development manifest.

### Local installed metadata snapshot

**VERIFIED, local Windows Python 3.14.5 only:** read-only `importlib.metadata` inspection found the direct runtime versions above and this default-marker runtime transitive closure in the existing project venv: annotated-types 0.8.0, anyio 4.15.0, certifi 2026.7.22, cffi 2.1.1, charset-normalizer 3.5.1, colorama 0.4.6, cryptography 50.0.1, distro 1.9.0, google-auth 2.57.1, h11 0.16.0, httpcore 1.0.9, httpx 0.28.1, idna 3.19, jiter 0.16.0, pyasn1 0.6.4, pyasn1-modules 0.4.2, pycparser 3.0, pydantic 2.13.5, pydantic-core 2.46.5, sgmllib3k 1.0.0, sniffio 1.3.1, tenacity 9.1.4, tqdm 4.70.0, typing-extensions 4.16.0, typing-inspection 0.4.4, urllib3 2.7.0, and websockets 16.1.1. These are the installed Windows environment's versions, not a lock or a complete Linux resolution.

Development-only transitive packages observed locally include ast-serialize 0.13.1, click 8.5.1, coverage 7.18.0, iniconfig 2.3.1, librt 0.17.0, mypy-extensions 1.2.0, packaging 26.4, pathspec 1.1.1, platformdirs 4.14.9, pluggy 1.7.0, pygments 2.21.0, and pytokens 0.4.1. Shared runtime/development transitives are not repeated here. `pip check` passed in this local venv; that does not verify a D.3.2 candidate environment.

### Extras, markers, native code and source builds

- **VERIFIED:** Neither committed manifest contains extras, environment markers, platform selectors, nested requirements/constraints, index/find-links/trusted-host directives, direct URLs, local paths, editable installs, VCS references, or environment-variable interpolation. Runtime lines are exact `name==version` requirements. Development lines are also exact pins with comments.
- **VERIFIED:** Installed metadata advertises optional extras not selected by either manifest. Examples include google-genai `aiohttp`, local-tokenizer, and `pyopenssl`; OpenAI `aiohttp`, `bedrock`, `datalib`, `realtime`, and voice helpers; Requests `socks` and `use-chardet-on-py3`; and python-dotenv `cli`. These extras are not installed by the current direct pins absent a transitive request.
- **VERIFIED:** Runtime metadata for feedparser 6.0.12 declares an unconditional, unversioned `Requires-Dist: sgmllib3k`. Local metadata reports sgmllib3k 1.0.0, with no `Requires-Dist`, `Requires-Python`, or installed `direct_url.json`. Installed metadata cannot establish how that package's original artifact was obtained.
- **VERIFIED, Windows-only observation:** Native extension files exist in the local venv for packages including cffi, charset-normalizer, cryptography, jiter, pydantic-core, and websockets. Development tools also contain native files locally. This is not evidence of the Linux wheel/source selection or target ABI.
- **VERIFIED as prior reviewed evidence:** Prior Linux CI installation built a wheel from an sgmllib3k 1.0.0 source distribution in the feedparser chain. The exact source artifact, provenance, digest, build backend/requirements, and wheel digest were not independently established by this inventory review.
- **NOT VERIFIED:** Whether current official PyPI resolution for each supported Linux/Python target has a compatible wheel for every transitive; whether any native compilation is required; Linux-specific or Python-version-specific dependency closure; sdist/index availability now; artifact hashes; and production resolution.

The read-only local inventory is a point-in-time installed environment. Previously reviewed hosted CI dependency installation confirms that the requirements resolved and installed on those specific GitHub-hosted Ubuntu/Python runs, but it does not provide a durable transitive lock, artifact hashes, or production-VM compatibility.

## 3. Reproducibility and artifact provenance

| Reproducibility property | Current guarantee |
| --- | --- |
| Exact Git commit | **VERIFIED.** D.2 prepares a full exact SHA from local Git objects and verifies committed source. |
| Runtime manifest identity | **VERIFIED.** D.2 binds exact committed `requirements.txt` bytes into the release manifest digest. |
| Direct requirement versions | **VERIFIED.** All six direct runtime dependencies are exact pins. |
| Resolved transitive versions | **NOT PROVIDED.** No complete lock/constraints file fixes the graph; package metadata and index state can change. Direct pins alone are not repeatable resolution. |
| Artifact-level identity | **NOT PROVIDED.** No committed hashes or verified artifact manifest for all distributions. TLS authenticates the connection, not a previously approved artifact digest. |
| Installed environment integrity | **PARTIAL.** D.3.2 verifies environment layout and interpreter identity. D.3.4 must verify installed inventory, consistency, and canonical evidence; neither installed-file integrity nor package provenance is currently attested. |

**PROPOSED:** Future locking should resolve and review the complete runtime graph separately for supported Linux CPython 3.12 (production target) and CI Python 3.14, with environment markers and wheel tags recorded. Pin every transitive and include hashes for every permitted artifact; test `--require-hashes` against the exact bundled pip. Keep the source exception separate and bind both its sdist and prepared wheel digests. Do not call a version-only constraints file artifact-reproducible. A reviewed wheelhouse is the offline alternative if its storage, transfer, retention, and platform matrix are accepted. No lock tool or lock format is selected here, consistent with D.3.1's decision to defer that choice.

## 4. Proposed typed installer interface

**PROPOSED:** Add one private operation in `scripts/prepare_dependencies.py`, conceptually:

```python
def _install_runtime_dependencies(attempt: DependencyAttempt) -> None: ...
```

It accepts no caller-selected manifest path, pip arguments, index, environment variables, timeout, install target, extras, constraints profile, or shell command. Fixed policy constants and the already verified attempt supply those values. Success returns `None`; failure raises a sanitized `PreparationError` category. It does not publish metadata or make a release activation-ready.

Caller contract: invoke synchronously, on the main thread, immediately inside the live `with dependency_preparation(...) as attempt:` block. The helper verifies the supervisor is active, no writer is registered, `attempt.python` is the supervisor's validated environment interpreter, the attempt environment is still the same owned final-path directory, and the attempt's one-shot installation state has not already been consumed. Concurrent/repeated calls fail before spawning. A caller cannot pass arbitrary pip parameters. This is an internal API, not a CLI or package-management framework.

Inputs are the attempt capability plus a private runtime-only manifest snapshot obtained from the verified release. Reconfirm that `requirements.txt` remains the exact committed manifest using the D.2 digest/source verifier, parse only the narrow approved direct-pin grammar, and make a private snapshot under the attempt workspace so pip consumes the bytes that were checked. No development manifest. Revalidate source, metadata snapshot, pointers, environment identity and interpreter identity after installation. The live context retains the one shared lock and persistent writer guard through installation and cleanup.

The installer must use `attempt.python` explicitly as `<venv-python> -I -B -m pip`; never `pip`, `python`, shell activation, `PATH` lookup, developer `.venv`, active release or previous release. Work in the private attempt workspace, not a caller directory. Do not use `shell=True`. The existing supervisor performs actual launch, timeout, interruption, group termination, reaping and guard updates. The operation must be one-shot per attempt.

Before an installer operation returns success, require child/process-group termination confirmation and immediately re-run strict `_check_environment` using the same validated base identity. Recheck attempt/release and committed manifest integrity. A nonzero installer status, timeout, interrupted attempt, invalid resulting interpreter/layout, or changed source returns failure and prevents later verification or success handling. This immediate check is the minimum safety boundary; D.3.4 still owns `pip check`, full installed inventory, direct-pin consistency, inventory digest, and integrity evidence.

**DEFERRED:** The existing D.3.2 context cleans the environment on normal exit. D.3.3 may exercise installation only within that ephemeral attempt; D.3.5 must explicitly integrate the persistent schema transition before any successful environment is retained. Do not set schema v2 or dependencies-installed metadata in D.3.3.

## 5. Proposed pip command and environment

**PROPOSED wheel-only base invocation**, subject to verification against the bundled pip and source policy:

```text
<attempt.python> -I -B -m pip --isolated install
  --disable-pip-version-check
  --no-input
  --require-virtualenv
  --no-cache-dir
  --retries 0
  --timeout 30
  --index-url https://pypi.org/simple/
  --only-binary=:all:
  --requirement <private-verified-runtime-requirements-snapshot>
```

It has no `--extra-index-url`, `--trusted-host`, arbitrary `--find-links`, target/root/prefix options, upgrade flag, editable mode, URL argument, or caller-supplied option. `--only-binary=:all:` fails closed for any unexpected sdist. The candidate manifest parser rejects directives and non-pin requirement forms before pip runs. The resolver still processes dependency metadata; the implementation must prove how it rejects transitive direct references and unapproved URLs rather than assuming the command alone does so.

**PROPOSED child environment:** new allowlist, not a copy of `os.environ`: private attempt `HOME` and `TMPDIR`, fixed minimal `PATH`, `LC_ALL=C`, `PIP_CONFIG_FILE=os.devnull` (Linux `/dev/null`), and only variables needed by the approved TLS/network enforcement. Do not carry caller values for `PIP_*`, `PYTHONPATH`, `PYTHONHOME`, `PYTHONUSERBASE`, `PYTHONSTARTUP`, `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `NO_PROXY`, `NETRC`, keyring, or custom certificate-bundle variables. `-I`, `--isolated`, `--require-virtualenv`, and the private home are complementary controls, not substitutes for manifest validation or egress policy. Do not expose proxy values, credentials or private paths in argv, logs, metadata, or errors. If an approved proxy or CA is operationally required, define an explicit owner-approved, secret-safe integration rather than forwarding inherited values.

The existing `_run` env sets `PIP_NO_INDEX=1`; that is correct for current offline probes and must remain the default. Only the narrow installer stage may use the approved online profile, removing `PIP_NO_INDEX` while setting the explicit official index argument. There must be no global environment relaxation. Verify how the exact bundled pip combines `--isolated`, `PIP_CONFIG_FILE`, system/user configuration, environment variables, and CLI options. If a control cannot be proven, fail closed. Verify `--keyring-provider disabled` support if used; otherwise private HOME, no credentials, isolated config and no inherited keyring settings remain required. `--no-cache-dir` avoids reuse of uncontrolled cache artifacts; no TLS bypass or certificate override is allowed.

The configured source policy is official PyPI Simple index and its approved HTTPS artifact hosting infrastructure, normal TLS verification, no alternate indexes, no trusted-host override, no credentials in requirements, and zero retries. **PROPOSED/NOT YET PRODUCTION-VALIDATED:** exact egress host allowlist and resolver/redirect enforcement. Index URL flags do not restrict redirects or build-hook traffic.

## 6. sgmllib3k source-build exception

**VERIFIED:** feedparser 6.0.12 requires sgmllib3k without a version specifier; local installed metadata has sgmllib3k 1.0.0. The runtime manifest does not directly pin it. Prior reviewed CI evidence built a wheel from an sdist. Installed distribution metadata has no `direct_url.json` and does not prove the source artifact or hash.

**NOT VERIFIED:** exact sdist URL/name and SHA-256; provenance/signature; current wheel availability; build backend and build-system requirements; build-isolation dependency graph; compatible tags; whether builds always avoid native code; Linux 3.12 target wheel result; generated wheel digest; any source-build network requests. No package index was contacted and no artifact was downloaded in this phase.

**PROPOSED narrow exception:** do not allow general sdists in runtime installation. First independently identify and review exactly `sgmllib3k==1.0.0` source bytes and approve its sdist digest and source provenance. Prefer building a target-compatible wheel in a separately controlled builder with pinned, verified build requirements, restricted egress, no native compiler use, and complete process/resource controls. Verify wheel name/version/tags and wheel SHA-256, record source-to-wheel provenance, then make that approved wheel available in a private attempt-local wheelhouse. Install it with `--no-index --no-deps` only after digest verification and exact interpreter/pip checks; then perform the main runtime install wheel-only with a private exact `sgmllib3k==1.0.0` constraint and no arbitrary find-links. Confirm pip leaves the already satisfied package intact and cannot replace it with a different artifact. If pip resolution cannot enforce the exception without broadening source policy, fail closed and defer installation or use an approved, hash-locked wheelhouse for all dependencies.

Do not approve a hash by inferring it from installed files, a wheel created in a prior CI run, package version, or a filename. A local installation is not artifact provenance. No source build or wheel preparation is authorized now.

## 7. Timeout and resource integration

| Control | D.3.2 status | D.3.3 proposal / verification |
| --- | --- | --- |
| Lock acquisition 600 s | Implemented default | Reuse once; do not nest. |
| Total lock hold 960 s | Not implemented | Establish one monotonic attempt deadline immediately after lock acquisition. Clamp each child timeout to `min(stage_limit, remaining - cleanup_reserve)`. Reserve time for TERM/KILL/reap, source recheck and attempt cleanup. No stage gets an independent extension. |
| Venv creation 120 s | Implemented bound | Existing stage. |
| Install 600 s | Not implemented | Per-stage ceiling, also bounded by remaining total deadline. |
| Interpreter validation 30 s/invocation | Implemented for probes | Reuse; include in total deadline. |
| `pip check` 60 s | Not implemented | D.3.4 stage, not installer success. |
| Inventory 60 s | Not implemented | D.3.4 stage. |
| Socket timeout 30 s | Not implemented | Fixed pip network timeout; does not bound a complete install. |
| Retries zero | Not implemented for installer | Explicit pip option and no supervisor auto-retry. |
| RAM admission 512 MiB | Not implemented | Provisional available-memory floor; measure cgroup limit/usage and process peak. |
| Disk admission 2 GiB | Not implemented | Provisional floor; inspect bytes and inodes on environment, workspace/cache and target filesystems. |

All values are provisional, not Oracle VM validated. Existing `_run` has a per-process deadline, but no aggregate attempt deadline. Network socket timeout and child wall-clock limit are different. The 600-second lock acquisition is outside the proposed 960-second hold budget, for nominal maximum 1,560 seconds plus any cleanup overrun that must be reported rather than hidden. Resource admission and actual peak use remain production readiness work.

On preflight low disk/RAM, reject before installer launch. On ENOSPC, known cgroup OOM event, or resource-related termination, classify as a sanitized resource failure; if cause is not distinguishable, use generic installer failure rather than inventing one. No automatic retry. If child/group termination is confirmed, clean only the attempt-owned environment/workspace. If termination is uncertain, preserve candidate and workspace, retain persistent writer guard, block cooperating runners/deployment, and require administrative recovery. Kernel I/O and a detached/uninterruptible descendant cannot be bounded by a Python deadline alone.

## 8. Network-egress contract and blockers

These controls are distinct:

1. **Pip package-source selection:** fixed official PyPI index and no additional index/find-links; candidate input restricted to committed direct pins.
2. **TLS:** normal certificate and hostname validation against the approved trust store; no `trusted-host`, custom unreviewed CA, or TLS bypass.
3. **Application environment:** child env allowlist, private HOME/temp, no inherited pip/Python/proxy/credential configuration.
4. **Python-level test guard:** `.github/ci/sitecustomize.py` blocks DNS/socket from Python tests. It does not constrain the pip subprocess launched outside ordinary tests.
5. **OS-level network enforcement:** **NOT IMPLEMENTED/NOT VERIFIED.** Neither pip flags nor the D.3.2 process group restrict traffic. A child build backend can open sockets and descendants may escape the process group.

**PROPOSED production contract:** allow DNS needed to resolve only approved package service names, then permit TLS egress only to verified `pypi.org` and `files.pythonhosted.org` endpoints, including redirects and artifact downloads. Enforce the same policy for pip, PEP 517 build processes and all descendants. Deny other egress by default; fail before online install if enforcement cannot be activated and independently verified. Validate DNS rebinding/resolution behavior, destination IP/host association, redirects, TLS, timeouts, and process escape. A controlled egress proxy, host firewall/VM network ACL, or isolated network namespace with enforceable egress are possible architecture families; privileges, descendant inheritance and compatibility must be checked on the actual host. No Oracle VM mechanism is selected or approved. Process groups are supervision, not network containment. If enforcement is unavailable, do not install online; use a separately approved offline wheelhouse.

## 9. Failure and recovery matrix

Common rule: schema v1 remains unchanged; no partially prepared candidate is activated. If writer termination is confirmed, attempt-owned cleanup is allowed. A cleanup failure preserves the ambiguous `.venv`; later D.3 preparation must reject that v1-plus-environment state and administrative recovery is required. Under current D.3.2 guard semantics, a guard is retained for unresolved writer/process termination, not merely because confirmed-dead environment cleanup failed. A present guard blocks cooperating application runners and new preparation. Without a guard, the candidate is still ineligible under v1 and cannot be made active through this flow; this does not block arbitrary direct execution outside the managed runner contract. Never claim a global block on non-cooperating commands.

| Failure | Result | Cleanup / environment | Writer guard | Managed app / deployment | Admin recovery |
| --- | --- | --- | --- | --- | --- |
| Invalid install request or attempt no longer active | Reject before spawn | Clean attempt-owned venv if context can prove ownership | Remove only after safe unwind; retain if writer uncertain | Candidate stays ineligible | Only if cleanup/termination uncertain |
| Candidate manifest missing, unsupported directive, invalid source, or source identity changed | Reject before pip | Clean if termination confirmed; otherwise preserve | Retain only for unresolved writer | Candidate ineligible; no activation | If ambiguous environment remains |
| Interpreter identity changed or environment no longer attempt-owned | Reject before pip or fail post-check | Do not mutate an identity-mismatched tree; preserve for inspection | Retain if a writer may remain; otherwise D.3.2 behavior applies | No candidate activation | Yes, investigate mismatch |
| Disallowed package source/direct reference or unexpected sdist | Fail closed | Resolver may have staged metadata; clean only after child termination | Retain on uncertain termination | Candidate ineligible | If cleanup or termination uncertain |
| sgmllib3k artifact unverified / wheel hash mismatch | Refuse exception before installation | Clean owned temporary wheelhouse/environment when safe | Retain only if build writer uncertain | Candidate ineligible | Review artifact; no retry |
| Installer launch failure | `dependency_recovery_required` under current supervisor's conservative launch rule | Preserve environment/workspace | Retain | Cooperating runners and new preparation blocked by guard | Required |
| Installer nonzero / dependency resolution failure / package unavailable | Sanitized install failure; no automatic retry | Cleanup after confirmed termination; preserve if cleanup fails | Remove after confirmed writer and safe unwind; retain on uncertainty | Candidate remains v1/ineligible | If cleanup remains ambiguous |
| TLS/certificate failure or package-source failure | Sanitized source failure | Same confirmed cleanup rule | Same writer rule | No activation | Fix approved source/trust config; no automatic retry |
| Installer timeout or SIGINT/SIGTERM | Timeout/interrupted category after termination, or recovery-required if unconfirmed | Clean only after confirmed group termination | Retain if unresolved | Guard blocks cooperating use when retained; v1 blocks activation | Required if unresolved |
| Low disk/RAM preflight or known resource exhaustion | Sanitized resource failure | Clean after writer termination; preserve on uncertainty | Retain only if writer unresolved | Candidate not activated | Review capacity if remnants remain |
| Partial installation followed by ordinary failure | Install failure | Remove only attempt-owned env after confirmed process-group termination | Remove after safe cleanup; retain if writer uncertain | No activation; v1 unchanged | If cleanup fails |
| Cleanup failure after confirmed writer termination | Recovery-required category; preserve `.venv` | Do not retry or overwrite; v1 remains | Current writer guard may disarm because no writer is unresolved; do not represent it as retained | Managed activation remains barred by candidate eligibility/pointer state, not necessarily a global runner guard | Required explicit cleanup/reconciliation |
| Uncertain writer/descendant termination | Recovery-required | Preserve environment and workspace; no deletion | Retain persistent guard | Cooperating runner preflight and future preparation blocked | Required; establish no writer before cleanup |
| Writer guard publication failure | Fail before pip launch | No writer starts; attempt cleanup if owned and safe | No successfully published guard, but no writer permitted | Candidate remains ineligible | Diagnose state filesystem if cleanup uncertain |
| Writer guard removal failure | Fail attempt and reconcile actual guard | Environment follows attempt cleanup outcome | Treat actual path as ambiguous; if present it blocks cooperating runners | Candidate cannot be promoted; runner blocked if guard present | Required to inspect guard and candidate |

The current implementation's exact error-category additions must be finalized during D.3.3.4; the table gives semantic outcomes, not approved exception identifiers. No automatic installation retries, no activation, no pointer changes, and no schema v2 write.

## 10. Phase boundaries and immediate revalidation

- **D.3.3:** controlled runtime-only installation under the live attempt; schema v1 remains unchanged.
- **D.3.4:** strict post-install interpreter/environment checks, offline `pip check`, full installed dependency inventory, runtime direct/transitive consistency, canonical inventory digest and relevant integrity/provenance evidence. This is not reduced to an installer exit code.
- **D.3.5:** persistent dependency metadata transition, schema v2, metadata binding, atomic publication/readback, interrupted preparation and recovery.

Before installer helper returns success, the immediate guard is: pip child and process group are gone; revalidate the exact environment root and interpreter using D.3.2 strict checks; verify manifest/source and current/previous pointers remain unchanged; ensure the one-shot attempt remains active. This permits only the next in-context D.3.4 check. It does not attest dependency integrity or permit retention/activation.

## 11. Proposed implementation subdivisions

| Subphase | Objective and files | Reuse/dependencies | Security and verification gate |
| --- | --- | --- | --- |
| D.3.3.2 Controlled installer invocation | Add private typed helper and one-shot supervisor state in `scripts/prepare_dependencies.py`; add permanent offline tests in `tests/test_prepare_dependencies.py`. Runtime manifest only, fixed argv/env, wheel-only by default. | Reuse live `DependencyAttempt`, validated environment interpreter, `_WriterSupervisor`, existing lock/guard/signals/cleanup and D.2 manifest digest. Requires explicit resolution/direct-URL policy and exact pip option tests. | No arbitrary args; candidate source/manifest identity checked; fixed official index, no extras, TLS defaults, no sdist; cumulative deadline; post-install strict environment check; no metadata transition. Linux synthetic subprocess/lock/termination tests. |
| D.3.3.3 Approved source-build exception | Prefer artifact verification and preparation outside production runtime; only after exact sdist/source provenance, hash, build backend and build requirements are independently approved. Files may include a private artifact verifier/wheel preparation module only if a concrete need is established; avoid framework until evidence. | Depends on verified sgmllib3k exception and D.3.3.2 wheel-only installer. | Exact `sgmllib3k==1.0.0` only, verified source and wheel digests, compatible wheel tags, no native compile, build isolation/effectively restricted egress. Linux target verification required. Current open hash/provenance blocks this implementation. |
| D.3.3.4 Failure/recovery integration | Finalize sanitized error categories, total deadline/resource handling, partial install cleanup, guard-retention behavior; production code and tests remain within dependency module/test file unless source review proves otherwise. | Reuse supervisor and attempt context; do not duplicate cleanup or locking. Coordinate with D.3.5 retention transition. | Every failure tested for child/descendant termination and artifact state; preserve v1 and pointers; no retry; uncertain writer keeps guard. Linux fault injection required. |
| D.3.3.5 Offline regression verification | Permanent tests only; synthetic packages/wheels and synthetic child processes; no package-index contact. | After 3.3.2–3.3.4 implementation. | All prior 641 tests retained; exact argv/env/source policy, failure paths, lock/lifecycle, schema v1 and release pointers verified offline. Linux tests for real flock/process groups/filesystem cleanup. |
| D.3.3-V Linux verification and acceptance | Controlled, separately approved hosted Linux run and evidence review. No production deployment. | Requires implementation, approved test artifacts and egress contract appropriate to the run. | Python 3.12 production target and Python 3.14 CI; exact counts/no skips; no broad source builds; dependency consistency; capability/JUnit gates; production deploy skipped. Production VM remains separately gated. |

The proposed boundaries fit the existing dependency context and supervisor. A needed scoped installer mode in `_run` is a small extension, not a second process framework. The 960-second total budget and resource admission need explicit integration before production use; they must not be improvised as per-stage independent timeouts.

## 12. Permanent offline test strategy (proposed; no tests added)

Retain all 641 accepted tests. Add focused permanent tests only during authorized implementation:

- Exact argv ordering and immutable flags; no shell; candidate interpreter only; no PATH pip, developer venv, dev manifest, extras, arbitrary args, target/prefix/user installs.
- Runtime manifest grammar, committed-byte digest mismatch, private verified snapshot, replacement/mutation detection, directives/includes/constraints/env interpolation/markers/extras/URLs/local/VCS/editable rejection.
- Sanitized environment allowlist, `PIP_NO_INDEX` absent only in fixed install mode, no inherited `PIP_*`, `PYTHON*`, proxy, netrc, credential/keyring or CA overrides; private HOME/TMP; exact index, TLS defaults, cache disabled, zero retries and bounded socket timeout.
- Wheel-only rejects an unexpected sdist; package-source/report policy rejects unapproved direct references and destinations; explicit exact sgmllib exception is impossible until artifact identity is fixture-approved; hash/name/version/tag mismatch rejected.
- Success with synthetic offline wheels; installer nonzero/launch failure/timeout/interruption; partial install; environment post-check; no schema or pointer change.
- Confirmed child/descendant termination permits owned cleanup; uncertain termination retains guard/environment; cleanup and guard-removal failures reconcile actual filesystem state; no auto-retry.
- Live/stale attempt rejection, one-shot invocation, repeated and concurrent invocation rejection, main-thread enforcement, lock held during work, writer guard present before subprocess, exact attempt Python, source metadata v1 unchanged, active/previous release exclusion.
- D.3.4 contract tests separately cover pip check, installed inventory and canonical digest; they are not installer success tests.

All ordinary tests are offline. Use synthetic subprocesses and prebuilt local fixture wheels only. Linux-specific tests are required for flock, descriptor inheritance, process-group escalation, descendant containment, permission/ownership, install cleanup and guard states. Hosted package installation is a separately approved verification activity, not a fixture dependency.

## 13. Security assumptions, open decisions and blockers

**VERIFIED:** D.3.2 assumes a trusted cooperating filesystem, protected parent directories, same deployment UID and advisory-lock cooperation. A Python process group is not complete containment against detached descendants. D.3.2 does not install dependencies or transition metadata.

**NOT VERIFIED / BLOCKING production installation:** OS-level egress enforcement for pip/build descendants; VM Git/interpreter and pip option behavior; package source redirects and transitive direct-reference rejection; exact sgmllib3k source artifact/provenance/hash/build graph; full resolved dependency versions and artifact hashes; source-build no-native-compilation proof; 512 MiB RAM and 2 GiB disk/inode budgets; measured total lock/installation/resource behavior; production cleanup/crash durability and detached process containment.

Open review decisions before any online installer execution: exact method to prove all resolver sources/direct references are allowed; whether a prebuilt verified sgmllib3k wheelhouse is available; exact source and wheel digests; whether a pip report/locked resolution format will bind selection sufficiently; egress implementation and DNS/redirect controls on the VM; bundled pip flags and configuration precedence; cumulative deadline reserve; measured resource headroom; and behavior when proxies/custom CAs are operationally required. Do not resolve these by weakening TLS, allowing arbitrary sdists, trusting package names, or broadening caller inputs.

## 14. Acceptance criteria

D.3.3 implementation acceptance requires: runtime-only exact manifest; fixed candidate interpreter and no shell; live attempt/lock/guard ownership; manifest source identity checked before and after; fixed sanitized pip policy; only approved source and verified artifact types; bounded total deadline and supervised termination; cleanup/recovery outcomes proven; no schema v2 or pointer changes; full prior 641 suite retained; offline tests pass; Linux tests and exact evidence pass on approved runtimes; no production deployment. Production installation remains blocked until OS-level egress, actual VM compatibility/resources, artifact provenance and descendant containment are separately validated. D.3.3 acceptance is not D.3.2 acceptance and does not establish application or deployment readiness.

**Recommendation:** The invocation interface and wheel-only fail-closed contract are sufficiently defined for a separately authorized D.3.3.2 implementation and offline tests. That authorization must not permit online package execution or production installation until the source-policy enforcement and egress blockers above are resolved. D.3.3.3 should not be implemented against sgmllib3k until its exact artifact and provenance are verified. No implementation is authorized by this design phase.

## D.3.3.2 local implementation record

**Historical status at the local implementation checkpoint (superseded by the V.4 acceptance below):** The private offline installer interface and permanent offline tests were implemented locally; Linux behavior had not yet been verified. The interface does not install the runtime dependencies in this repository state: no approved offline wheel source has been provisioned, so the production resolver raises `dependency_offline_artifacts_unavailable` before spawning pip. The synthetic success tests replace only that resolver and the installer-stage process result; they do not install a package or establish artifact approval.

### Implemented state and attempt contract

`_install_runtime_dependencies(attempt: DependencyAttempt) -> None` accepts no command, package, manifest, index, environment, timeout, or interpreter overrides. It is callable only while the original context is yielding that attempt. The private supervisor records candidate source identity, release/environment identities, the base interpreter probe, the writer-guard identity, and one-shot state. The live operation also requires the existing context's active lock scope, a present unchanged writer guard, no writer or unresolved termination, no pending signal, the validated environment interpreter, and an unchanged inactive candidate path. Main-thread execution is required.

The state transitions are `not_started -> running -> succeeded` or `not_started -> running -> failed`. Preflight/manifest/artifact failures consume the attempt; a second call fails with `dependency_installation_already_attempted`. Concurrent or reentrant calls fail with `dependency_installation_in_progress`. An attempt retained by a failed or interrupted context cannot be resumed through this interface. The state is in-memory only; no dependency-installed metadata is written.

### Manifest verification and snapshot

Before the installer stage, the helper re-verifies the exact Git commit/tree, the recorded runtime-manifest fingerprint, committed `requirements.txt` blob bytes, source materialization, schema v1 metadata bytes, release identity, current/previous pointers, and environment identity. The manifest is opened relative to the inspected release directory with no-follow and nonblocking flags, then checked as an owned, private, single-link regular file by descriptor identity and metadata. Reads are limited to 64 KiB. The accepted grammar is nonempty ASCII lines containing only exact `name==version` pins; duplicate canonical names, directives, comments, markers, extras, direct URLs, local/VCS references, includes, constraints, and interpolation are rejected.

The verified bytes are written exclusively as `runtime-requirements.txt` in the mode-0700 attempt workspace. The snapshot is mode 0600, single-link, checked by descriptor and path identity, and removed with the existing workspace cleanup or retained only with the existing unresolved-writer recovery state. `requirements-dev.txt` is never selected. The attempt source and manifest are rechecked after the supervised installer returns.

### Fixed invocation and subprocess environment

The fixed argument vector constructed for a verified offline wheelhouse is:

```text
<validated-environment-python> -I -B -m pip --isolated install
  --disable-pip-version-check --no-input --require-virtualenv
  --no-cache-dir --retries 0 --timeout 30 --no-index
  --only-binary=:all: --find-links <attempt-local-wheelhouse>
  --requirement <attempt-local-runtime-requirements-snapshot>
```

The helper uses an argv tuple and the existing supervisor; it does not use a shell, resolve `pip` through `PATH`, or invoke an online index. `PIP_NO_INDEX=1` remains in the common supervisor environment and `--no-index` is also explicit. The environment continues to be a fixed allowlist: private attempt `HOME` and `TMPDIR`, `os.defpath`, `LC_ALL=C`, `PIP_CONFIG_FILE=os.devnull`, `PIP_NO_INDEX=1`, `PIP_NO_INPUT=1`, and `PIP_DISABLE_PIP_VERSION_CHECK=1`. In the Linux runtime, `os.devnull` is `/dev/null`. Inherited pip, Python, proxy, credential, certificate, and user-site variables are not copied. `-I` and pip `--isolated` supplement rather than replace the fixed environment and requirement parser.

Read-only inspection of the local Windows project environment found pip 26.1.1, and `ensurepip --version` reported the same local version. Its installed source documents that pip isolated mode ignores environment variables and user configuration, while `PIP_CONFIG_FILE=os.devnull` short-circuits configuration-file loading. This is local Windows evidence only; the exact pip bundled by each hosted/production interpreter and its Linux behavior remain to be verified. No index was contacted.

The production `_approved_offline_wheelhouse` currently fails closed unconditionally because no reviewed offline artifact source exists. The synthetic invocation tests monkeypatch this private boundary and the installer-stage execution to assert the command and lifecycle without invoking pip. No empty or unverified directory is accepted by the production resolver. The sgmllib3k source-build exception is not implemented. No source distribution is permitted; `--only-binary=:all:` is fixed.

Installer stdout is discarded by the supervisor and stderr is sent to `DEVNULL`; errors expose only stable `PreparationError` categories, never raw pip output. The 600-second installer wall-clock ceiling and 30-second pip network timeout are fixed. Installer retries are zero. The accepted 960-second aggregate lock-hold deadline is not implemented; the 600-second stage ceiling is not proof of a cumulative deadline and does not reserve cleanup time. This remains an implementation/readiness gap. Production RAM, disk, inode, egress, and descendant containment controls remain deferred.

### Result, revalidation, and metadata behavior

On a synthetic successful supervised result, the helper rechecks attempt scope, writer/guard state, candidate commit and source, manifest bytes, base interpreter digest, and the strict D.3.2 environment/interpreter validator before returning `None`. A successful return represents only successful installer-process completion plus immediate safety revalidation; it does not establish dependency integrity, resolution reproducibility, readiness, or activation eligibility. D.3.4 still owns `pip check`, installed inventory, direct/transitive consistency, and canonical digest. D.3.5 still owns persistent schema v2 and dependency metadata transition.

Installer nonzero exit, timeout, interruption, unsupported/mutated manifest, absent artifacts, and post-validation failure use sanitized categories and consume the attempt. The existing supervisor handles launch, process-group termination, reaping and signal state. Uncertain termination raises `dependency_recovery_required`, retains the environment/workspace and persistent writer guard, and requires administrative recovery. Confirmed termination follows existing attempt-owned cleanup. No retries, pointer changes, activation, rollback, or metadata transition were added. There is no aggregate attempt-deadline mechanism; Linux tests and cleanup/recovery verification remain pending.

### Initial D.3.3.2 local regression record

The initial implementation checkpoint collected 679 tests: 641 previously accepted plus 38 installer tests (21 portable and 17 Linux-only). On Windows Python 3.14.5, dependency preparation collected 115 (33 passed, 82 skipped) and the full suite collected 679 (503 passed, 176 skipped, zero failed). This record is retained as the pre-correction result; it is superseded for current inventory by the D.3.3.2-C record below.

## D.3.3.2-C corrective validation record

The additional 18 permanent cases comprise 15 portable committed-object/read tests and three Linux-only installer boundary tests (deterministic manifest replacement, hard-link rejection, and pending-signal rejection). The permanent inventory is now 697; dependency preparation collects 118. On Windows Python 3.14.5, dependency preparation collected 118 (33 passed, 85 Linux-only skipped), exact-SHA input validation passed all 28, the Linux-only release-preparation module collected 50 and skipped all 50, Personal Finance passed 338, and the complete suite collected 697 (518 passed, 179 skipped, zero failed, one existing Google GenAI `_UnionGenericAlias` deprecation warning). The three new installer-boundary cases are among the Linux-only skips and are not Linux verified.

Fresh Windows full-suite coverage: 7,097 statements, 4,592 covered, 2,505 missing (65%). `scripts/prepare_dependencies.py`: 680 total, 117 covered, 563 missing (17%). `scripts/prepare_release.py`: 486 total, 189 covered, 297 missing (39%). `tests/test_prepare_dependencies.py`: 963 total, 169 covered, 794 missing (18%). `tests/test_release_preparation_input_validation.py`: 211 total, 204 covered, seven missing (97%). App: 180/188 (96%); Personal Finance: 408/408 (100%); shared Telegram transport: 56/56 (100%). Exact-SHA implementation coverage is Windows-only and does not exercise the Linux publication path. The tracked `.coverage` file was preserved with temporary coverage paths. Ruff, Black, strict MyPy, `pip check`, Python 3.12 grammar checks, and `git diff --check` passed.

The shared 64 KiB bound applies to committed runtime manifest reads only; Git tree traversal/decompression, other source blobs, and total Git process memory are not bounded by it. No runtime or development manifest, workflow, runner, or application source was changed. I1 remains **OPEN — mandatory before artifact-source activation or real installation**. The artifact resolver remains unconditionally fail-closed. Linux verification, verified artifact provenance, sgmllib3k, egress enforcement, production resource validation, D.3.4 integrity verification, and D.3.5 metadata transition remain open. D.3.3.2 is not Linux accepted; D.3.3 is not complete.

## D.3.3.2-C corrective implementation record

**Historical status at the local implementation checkpoint (superseded by V.4 below):** Windows validation was complete and Linux verification was pending. The production artifact resolver remains unconditionally disabled. No package installation, artifact download, or source build occurred.

### I2 — bounded committed runtime-manifest reads

`scripts/prepare_release.py` now owns the single `_RUNTIME_MANIFEST_LIMIT` of 64 KiB and `_read_runtime_manifest_blob(repository, object_id)`. The helper requires a full SHA-1 object ID, obtains and validates the exact object's type as `blob`, obtains strictly formatted decimal size metadata, rejects objects above 64 KiB before requesting blob contents, reads by that same immutable object ID, and checks the retrieved byte count against the declared size. Git command failures are converted to a sanitized runtime-manifest category. Exact valid bytes and the existing fingerprint algorithm are preserved.

`_manifest_fingerprint`, `_write_tree`, and `_verify_materialized_source` use this helper only for `requirements.txt`; unrelated source blobs retain their existing behavior. Dependency preparation uses the same helper for committed-byte comparison. The materialized file continues to use descriptor-relative no-follow/nonblocking reads, ownership/type/mode/link-count/identity checks, and its own 64 KiB cap. The private attempt snapshot remains exclusive and mode 0600.

The bound prevents full retrieval of an oversized runtime-manifest blob after Git has reported its declared size. It does not bound tree listing, every Git object traversal or decompression operation, other source blobs, or total Git process memory. The implementation relies on the exact immutable object ID and the trusted local Git executable/object store; it does not claim protection against arbitrary malicious same-UID mutation or corrupted Git internals.

#### C-R1 replacement-regression correction

**Historical status at the C-R corrective checkpoint (superseded by V.4 below):** The deterministic regression `test_installer_rejects_materialized_manifest_replacement_before_launch` replaces the materialized manifest after its first safe descriptor read. The subsequent `_validate_existing_release` call reaches `_verify_materialized_source`, which compares the replacement bytes with the committed blob and reports `candidate_source_mismatch` before the later installer-level `runtime_manifest_changed` comparison. The test asserts that actual sanitized category. Production validation order and exception handling are unchanged; the installer-stage subprocess remains forbidden by the test. This establishes detection at the materialized-source boundary within the trusted cooperating-filesystem model, not resistance to every same-UID race. C-R1 is now CLOSED / Linux verified as recorded below.

### I3 — documentation status corrected

`PROJECT_STATUS.md` and `ROADMAP.md` now describe D.3.3.2 as locally implemented rather than “not started.” D.3.2 acceptance evidence remains intact. The exact-SHA preparation document records the bounded runtime-manifest contract. Linux behavior is not represented as verified.

### I4 — targeted permanent regressions

New cases verify exact-object byte and fingerprint compatibility, a blob exactly at the 64 KiB boundary, rejection of oversized objects and oversized size metadata before the blob-content command, invalid IDs, wrong object types, malformed size output, declared/actual byte-count mismatch, sanitized Git failures, and a real local Git object read/materialization path. The existing missing promised-object test also exercises the bounded helper without allowing a promisor fetch.

Eighteen permanent cases were added in total: 15 portable committed-object/read tests and three Linux-only installer boundary tests. The permanent inventory is now 697; dependency preparation collects 118. Three Linux-only cases exercise deterministic materialized-manifest inode replacement, an external hard link rejected by the existing `st_nlink == 1` check, and pending interruption before installer launch. Each checks no installer-stage execution, one-shot failure, and the relevant cleanup/guard or metadata behavior. They are not verified by Windows skips and do not prove resistance to every same-UID race.

### I1 — aggregate deadline remains open

**I1: OPEN — mandatory before artifact-source activation or real installation.** The existing 600-second stage timeout is not a monotonic 960-second preparation deadline and does not reserve termination/cleanup time. D.3.3.4 must propagate remaining budget through preflight, supervised execution, post-validation and cleanup while never abandoning safety-critical termination or recovery.

The Windows results, permanent inventory, coverage, and the distinction between locally verified and Linux-pending behavior are recorded in the implementation status below and in project status. The offline gate remains unconditional; no artifact source or caller-controlled bypass was added. D.3.3.2 is not Linux accepted. Source provenance, egress enforcement, production resource limits, the sgmllib3k exception, D.3.4 integrity verification, and D.3.5 metadata transition remain deferred.

### D.3.3.2-V.3C — F6 pending-signal regression correction

Run 47749666582 (run 20, attempt 1) tested checkpoint `4d2d6757b99f3c5b756ea864d9a23aadb078ed86`. Both Linux jobs failed the same node, `tests/test_prepare_dependencies.py::test_installer_rejects_pending_signal_before_launch_and_restores_handlers`: Python 3.12.16 job 146399380268 and Python 3.14.10 job 146399380248 each collected 697, passed 696, failed one, and skipped zero. Static quality passed, JUnit XML was generated, the zero-skip gate was not established, and production deployment was skipped.

**F6 — corrected locally; Linux verification pending.** The test now asserts both interruption boundaries: the installer preflight raises `dependency_attempt_interrupted` before a writer launch, and the enclosing attempt context propagates the still-latched interruption after cleanup. A body-completion assertion ensures the outer expectation cannot mask a failure before the one-shot, no-launch, and guard assertions execute. After context exit, the test verifies original SIGINT/SIGTERM handler restoration, guard/environment/workspace cleanup, and exact source-prepared metadata preservation with schema version 1. Production signal, cleanup, guard, and lock behavior is unchanged. The permanent inventory remains 697; no test was added. The corrected Linux-only node has not run locally on Windows and must pass on both hosted runtimes before F6 can be closed.

Historical status at this phase was pending Linux revalidation; it is superseded by the final V.4 result below.

**I1 remains OPEN — mandatory before artifact-source activation or real installation.** The aggregate 960-second preparation deadline remains unimplemented. The offline artifact resolver remains hard-disabled. D.3.3.2 is not Linux accepted; D.3.3 is not complete.

Local V.3C validation on Windows Python 3.14.5: the corrected node collected and was skipped by its Linux-only marker; dependency preparation collected 118 (33 passed, 85 skipped), release preparation 50 (all skipped), exact-SHA input validation 28 passed, Personal Finance 338 passed, and the full suite collected 697 (518 passed, 179 skipped, zero failed). Ruff, Black, strict MyPy, pip check, Python 3.12 grammar parsing, and diff check passed. Overall statement coverage was 7,110 statements (4,592 covered, 2,518 missing; 65%); Personal Finance was 408/408 (100%). The existing Google GenAI `_UnionGenericAlias` Python 3.17 deprecation warning appeared. The corrected Linux-only test remains unexecuted locally; hosted Linux revalidation is required.

## D.3.3.2-V.4 — Formal scoped Linux acceptance

**Status: ACCEPTED / Linux verified**, limited to the implemented fail-closed installer foundation and exact checkpoint `1189fe283ff8025120044238a4a3605aa1048359`. Quality and Deployment Gate run 47759134317 (run 21, attempt 1; push to `validation/linux-runner-infrastructure`) completed successfully. Static-quality job 146429255322, Python 3.12 job 146429255571, and Python 3.14 job 146429255606 succeeded; production deployment job 146430341455 was skipped.

Both regression jobs used Ubuntu 26.04.1 LTS (`ubuntu-26.04`), Git 2.56.1, and Pytest 9.1.1:

| Runtime | Collected | Passed | Failed | Skipped | Deselected | Warnings | Duration | Statements | Covered | Missing | Coverage |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CPython 3.12.16 | 697 | 697 | 0 | 0 | 0 | 0 | 91.02 s | 7,153 | 6,796 | 357 | 95% |
| CPython 3.14.10 | 697 | 697 | 0 | 0 | 0 | 1 | 145.00 s | 7,110 | 6,753 | 357 | 95% |

The one Python 3.14 warning is the existing Google GenAI SDK `_UnionGenericAlias` deprecation; it is unrelated to this implementation. Component statement coverage:

| Component | Statements | Covered | Missing | Coverage |
| --- | ---: | ---: | ---: | ---: |
| `scripts/prepare_dependencies.py` | 680 | 586 | 94 | 86% |
| `scripts/prepare_release.py` | 486 | 410 | 76 | 84% |
| `tests/test_prepare_dependencies.py` | 976 | 949 | 27 | 97% |
| `app/personal_finance_main.py` | 78 | 78 | 0 | 100% |
| `telegram/transport.py` | 56 | 56 | 0 | 100% |
| `app/main.py` | 71 | 69 | 2 | 97% |

These are statement-coverage measurements, not branch coverage or Bash-source coverage. The logs provide module-level pytest progress, not a printed individual PASSED line for every testcase. F6 closure is supported by the complete passing 697-case suites and the reviewed committed test, not a claimed individually printed F6 result. JUnit zero-skip validation succeeded through the configured regression step; raw JUnit XML was not independently inspected.

The accepted scope includes live-attempt and one-shot installer controls; existing lock, writer-guard, supervision, interruption and cleanup contracts; exact committed runtime manifest binding, bounded reads, parsing and attempt-owned snapshot; replacement and hard-link rejection; fixed offline wheel-only invocation with `PIP_NO_INDEX=1`; immediate strict environment/source revalidation; schema v1 preservation; and protection of active and previous releases. `_approved_offline_wheelhouse(...)` unconditionally raises `dependency_offline_artifacts_unavailable`: no artifact source, online mode, caller/environment bypass, source-build exception, or automatic installation retry exists. No schema v2 metadata was published and no release was activated. The CI workflow's dependency installation prepares its test environment; it is not operational candidate dependency installation and provides no evidence of candidate-install readiness.

Finding closure at this gate: I2, I4A, I4B, I4C, I4D, C-R1 and F6 are **CLOSED / Linux verified**; I3 is **CLOSED**. The earlier failure remains part of the record: run 47749666582 on checkpoint `4d2d6757b99f3c5b756ea864d9a23aadb078ed86` had 696 passed and one F6 teardown-expectation failure on each runtime; the test-only correction is included in the accepted checkpoint. V.3E, V.3F and V.4 are complete.

### I1 and operational readiness remain open

**I1 — OPEN / mandatory before artifact-source activation or real installation.** The aggregate 960-second preparation deadline remains unimplemented. Existing stage timeouts do not provide aggregate accounting, remaining-budget propagation, lock-acquisition accounting, termination/cleanup reserves, or safe deadline-exhaustion recovery.

Operational installation remains disabled. The approved offline artifact source, complete Linux runtime/transitive resolution, artifact identity and provenance, artifact hashes and compatibility evidence, the exact `sgmllib3k` source-build exception, OS-level installer and descendant egress enforcement, production resource validation, and Oracle VM compatibility remain unresolved. D.3.4 dependency integrity, D.3.5 schema v2 metadata, shared configuration validation, activation, rollback/recovery, orchestration, and production readiness remain deferred. Retain the trusted cooperating-filesystem and same-UID assumptions, detached-descendant limits, host-crash durability requirements, and administrative recovery requirements for persistent writer guards. No Oracle VM validation, operational package installation, production application execution, Telegram delivery, or Gold API execution occurred.

The Actions workflow catalog retained an active entry for the removed temporary diagnostic workflow, but its workflow file was absent from `main` and the verified validation checkpoint; no diagnostic run was reported for the exact corrective SHA. Production deployment skip is workflow-metadata evidence, not direct production-system verification. Repository administration settings and external systems were not independently verified. **D.3.3 remains incomplete; the current installer is not production-ready.**

Next proposed gate: a separately authorized D.3.3.3 design and provenance review for the `sgmllib3k` source-build exception. That review must not approve or activate an artifact source.

### D.3.3.3.1A - dependency strategy investigation

A read-only metadata review identified Feedparser 6.0.14 with `feedparser-sgmllib` 2.1.0 as a leading compatibility-test candidate that may avoid the current `sgmllib3k` source-build issue. This is not a dependency decision, artifact approval, resolver result, or operational installation authorization. Preserve the controlled source-build exception design as fallback until a separately authorized strategy decision. No requirements were changed; `_approved_offline_wheelhouse(...)` remains hard-disabled, and I1 remains **OPEN - mandatory before artifact-source activation or real candidate installation**. Investigation evidence and limitations are recorded in [Feedparser Dependency Upgrade Feasibility](FEEDPARSER_DEPENDENCY_UPGRADE_FEASIBILITY.md).
