# Exact-SHA Candidate Preparation

**Phase:** 1.16.6D.2
**Status:** Local implementation; Linux runtime integration verification pending.
**Production deployment and activation:** not approved.

## 1. Component responsibilities

`scripts/prepare_release.py` prepares tracked source from one explicitly named commit in an explicitly supplied local, non-bare Git worktree. It validates the SHA and repository, extracts committed blobs into an isolated temporary directory, verifies the resulting files against those Git objects, writes source-only metadata, and atomically publishes the directory as `releases/<full-sha>` without replacing an existing entry.

The component does not fetch, push, install dependencies, create a virtual environment, validate application configuration, run either application, modify current/previous pointers, activate a release, roll back, or establish that the SHA passed CI or has deployment authorization. A local commit's existence is not approval to deploy it.

## 2. Public command and function contract

Linux command form:

```text
python -m scripts.prepare_release \
  --deployment-root <existing-private-absolute-directory> \
  --source-repository <absolute-local-worktree-root> \
  --commit-sha <full-40-character-sha>
```

The same operation is available to offline tests as:

```python
prepare_release(deployment_root, source_repository, commit_sha)
```

The root, repository, and SHA are required inputs; there is no implicit repository, root, branch, or latest-main fallback. Argument values are passed as separate process arguments. No `eval`, shell construction, remote URL, or application execution is used. CLI success prints only the normalized SHA, `source_prepared` state, reuse flag, and success result. Errors print a sanitized category only. Exit status is 0 on success, 75 on bounded lock contention, and 78 on input, Git, path, filesystem, or other preparation failure.

The function and CLI are Linux-only. Linux publication requires `flock` and libc `renameat2(RENAME_NOREPLACE)`. Python 3.12 syntax is targeted; the local development runtime is Python 3.14.5, so Python 3.12 runtime verification of this new component remains pending.

## 3. Source preparation strategy

The component reads the commit tree with `git ls-tree`, reads each blob with `git cat-file`, and writes those bytes and tracked executable modes into the temporary candidate. It does not use `git archive`, detached checkout, or `git worktree`.

- **Exact source:** SHA is normalized to lowercase, required to be exactly 40 hexadecimal characters, verified as a commit object, and checked against `rev-parse <sha>^{commit}`. The repository must use SHA-1 object format. Git replacement objects are disabled for inspection.
- **Runtime dependency manifest bound:** the committed `requirements.txt` object is looked up only by its exact tree object ID. Before its bytes are read for source fingerprinting, materialization, or materialized-source verification, the implementation checks that the ID is a valid full object ID, asks local Git for the object type and declared size, requires a blob no larger than 64 KiB, then reads that same immutable object ID and verifies the returned byte count. The bound applies only to this runtime manifest; it does not bound Git tree traversal, object decompression internals, other source blobs, or total Git process memory.
- **Older and detached targets:** content is read by the requested object ID; the checked-out branch or `HEAD` does not select the candidate.
- **Tracked/untracked boundary:** all ordinary tracked blobs are materialized from the commit tree. Uncommitted and untracked working-tree content is not read into the candidate.
- **Attributes:** raw committed blobs are copied. This avoids `export-ignore` omissions and does not execute configured clean/smudge filters or export-subst. The candidate therefore represents committed object bytes, not a filtered checkout. This repository has no tracked `.gitattributes` at the D.2 baseline; future filter/LFS behavior must be reviewed before adoption.
- **Symbolic links and submodules:** Git tree entries with modes `120000` and `160000` are rejected. The baseline commit contains neither. Supporting them requires a separately reviewed safe materialization contract.
- **Source repository:** it must be the root of a local non-bare worktree. Git is invoked with argument arrays, optional Git locks are disabled, replacement objects are disabled, and diagnostics are suppressed. The component does not change HEAD, the worktree, index, config, remotes, or local Git refs. No fetch/push occurs.

These controls protect the source checkout from preparation writes. They do not establish that a commit is trusted. The source repository and its Git object store must remain locally accessible and readable during preparation.

## 4. Path and permission validation

- The deployment root must be explicitly supplied, absolute, already exist, be a real directory rather than a symlink, contain no `..` component, and resolve to the same path supplied.
- The source repository and deployment root may not overlap; all candidate and operational artifacts remain outside the Git source worktree.
- On Linux, the root and existing operational directories must be owned by the effective execution UID and have no group/other permission bits. Newly created `releases`, `staging`, `shared`, and `shared/state` directories use mode `0700`. No existing permissions are repaired.
- The component fails for non-directory paths, symlinked operational directories, unsafe owner/mode, unknown file types, source/deployment overlap, or staging/release filesystem mismatch. It never creates the deployment root itself.
- Candidate files are owner-only (`0600`); files committed executable are owner-only executable (`0700`). Metadata is `0600`. Existing release files and directories are checked for regular types, current ownership, and owner-only modes before idempotent reuse.
- Candidate staging and final releases must share a filesystem. Publication uses Linux `renameat2` with `RENAME_NOREPLACE`; if unavailable, it fails closed. No check-then-overwrite fallback is used.
- The trusted execution account must own the deployment root and must be the only account able to mutate it. This is an explicit operational assumption, not verified against the Oracle VM.

## 5. Candidate lifecycle and lock

Successful output is a **source-prepared** candidate at:

```text
<deployment-root>/releases/<lowercase-full-sha>/
```

Its metadata distinguishes this from dependency installation (`not_installed`), validation (`not_run`), and activation (`inactive`). Source preparation alone is not a candidate-ready or active state and cannot be used as a deployment health check.

The operation requires the explicitly configured stable lock identity at `<deployment-root>/shared/state/operations.lock`, the same lock used by application runners when their `APP_STATE_DIR` is set to the corresponding shared state directory. Source reading and temporary materialization happen before locking. The component takes the shared exclusive advisory lock only for pointer safety checks and final publication/idempotency inspection, waits at most 600 seconds by default, returns 75 on contention, and never nests lock acquisition. It does not take a lock for activation or rollback because those operations are not implemented here.

The lock is a stable regular file and is never deleted. Lock-file existence is not treated as lock ownership. The lock coordinates only cooperating processes. A process termination during materialization may leave an isolated `.c-*` staging directory; it cannot activate the candidate. No automatic stale-candidate cleanup is performed. A later reviewed cleanup can remove only a specifically verified preparation directory.

## 6. Metadata schema

Each published release gets an atomically written `.release.json` with schema version 1. A synthetic shape is:

```json
{
  "schema_version": 1,
  "commit_sha": "1111111111111111111111111111111111111111",
  "source_tree_sha": "2222222222222222222222222222222222222222",
  "source_status": "source_prepared",
  "lifecycle_state": "source_prepared",
  "source_verification_method": "git_tree_blob_objects",
  "prepared_at": "2026-01-02T03:04:05+00:00",
  "dependency_manifest_sha256": "<synthetic-sha256-fingerprint>",
  "dependency_status": "not_installed",
  "validation_status": "not_run",
  "activation_status": "inactive"
}
```

The full commit SHA, tree SHA, UTC preparation timestamp, and SHA-256 runtime `requirements.txt` fingerprint identify the source snapshot. If the runtime manifest is absent in another input repository, the fingerprint is null. The metadata contains no credentials, dotenv values, destination identifiers, repository URLs, raw exceptions, or infrastructure paths.

Metadata is serialized to a unique temporary file inside the candidate, flushed, fsynced, and atomically renamed to `.release.json`. A failed or interrupted temporary write remains confined to the current preparation directory, which cleanup removes when safely possible. Malformed, mismatched, or unsupported metadata prevents reuse.

## 7. Idempotency and existing releases

- If the full-SHA release path does not exist, publish the verified candidate atomically with no-replace semantics.
- If it exists, reuse only a source-prepared release with matching schema, SHA, Git tree identity, manifest fingerprint, source method, and not-installed/not-run/inactive statuses. The implementation rechecks every tracked blob, expected file/dir set, owner, permissions, and executable bit. It does not alter the release.
- An existing release with inconsistent or unknown metadata, modified source files, extra files, or an unsupported lifecycle state is rejected and preserved.
- Current and previous pointers, when present, must be symlinks to direct, existing, full-SHA release directories. A target that is active or previous is rejected for preparation. The pointers are read only and never updated.
- An existing virtual environment, configuration link, or future-phase lifecycle state is not replaced or reset. Such additional files/states are currently rejected as not reusable; later phases must extend and test the integrity contract before D.2 is used against them.
- Unknown release directories and files are never deleted. Duplicate cooperating preparations serialize at publication; one publishes, and the other revalidates and reuses the resulting source-prepared release.

## 8. Failure handling and cleanup

Failures use sanitized categories such as invalid SHA, missing/non-commit object, invalid source repository, unsafe root, unsupported tree entry, lock contention, metadata write failure, collision, and publication failure. Raw Git stderr, filesystem exception details, paths, and environment values are not printed.

Only the unique temporary candidate directory created by the current invocation under the verified staging directory is eligible for cleanup. Cleanup checks its parent and symlink status, then removes that exact temporary tree. No arbitrary argument, existing release, current/previous pointer, shared directory, lock file, or unknown staging entry is recursively deleted. If cleanup itself fails, the operation reports a sanitized cleanup failure; a leftover candidate remains inactive and requires review.

Atomic publication occurs only after source extraction, source-byte verification, and metadata writing succeed. A collision or publication error does not overwrite an existing path. Process interruption before publication can leave a candidate in staging; interruption after the atomic rename leaves a complete source-prepared release. Neither case activates a release.

## 9. Offline test coverage

`tests/test_release_preparation.py` uses temporary synthetic Git repositories and isolated temporary deployment roots. Linux integration cases cover exact and older commits, different `HEAD`, dirty/untracked exclusion, source state preservation, invalid/non-commit objects, SHA canonicalization, metadata correctness, idempotency, inconsistent/tampered/active/previous release preservation, unsafe roots, tree symlink/submodule rejection, metadata/write failures, temporary cleanup, lock contention, same-SHA concurrent preparation, and sanitized CLI diagnostics. `tests/test_release_preparation_input_validation.py` verifies SHA syntax and object-tree materialization without deployment publication.

Tests do not use the real project repository as a mutable fixture, execute either application, load dotenv, install dependencies, fetch, access external services, or modify production paths. Linux-only publication tests are explicitly skipped on Windows rather than simulating `flock`/`renameat2` behavior. On this Windows/Python 3.14.5 host, the portable input/materialization tests passed 10/10; all 22 Linux publication tests were skipped for unavailable Linux primitives. The full expanded suite collected 525 tests (467 passed, 58 skipped); those skips comprise the pre-existing 36 Linux runner tests and these 22 D.2 Linux tests. D.2 runtime verification on Linux remains pending a later authorized CI execution.

## 10. Known limitations and D.3 prerequisites

- The production root and execution-account ownership have not been approved or checked on the VM.
- This component only handles local Git object preparation; it does not authorize the SHA, prove CI success, fetch unavailable commits, reject stale deployment ordering, or coordinate the workflow.
- Symlinks and gitlinks/submodules are rejected. Raw objects bypass filters and export rules by design.
- Source preparation adds no venv. D.3 must create release-specific environments at their final absolute paths and preserve the active/previous environment boundary.
- The current implementation only reuses source-prepared metadata. It intentionally rejects a release whose lifecycle has advanced; D.3/D.4 must define compatibility before repeat deployment against later states.
- Linux concurrency, filesystem mode/ownership, `flock`, and atomic no-replace publication have not been runtime-verified locally. The accepted 493-test Linux CI baseline predates this D.2 component and verifies the application runners, not source preparation.
- Preparation takes the shared lock only during publication, but existing-release integrity checking occurs under that lock. Measure this only with synthetic/local data and assess impact before deployment use.

## 11. D.2 implementation validation

Local validation on Windows / Python 3.14.5: Ruff, Black, strict MyPy, and `pip check` passed. The new focused tests reported 10 passed and 22 skipped because Linux-only publication facilities are unavailable. The full suite reported 467 passed and 58 skipped out of 525 (36 existing runner tests and 22 D.2 publication tests skipped); the 338 Personal Finance tests passed. Overall Python statement coverage was 81% when test modules were included; `app` source coverage was 96%, Personal Finance production coverage was 100%, combined `app` and Finance production coverage was 99%, and `scripts/prepare_release.py` measured 26% because Linux-only paths did not execute. These are Python coverage results, not shell coverage. Python 3.12 grammar parsing passed for the implementation and both new test modules; no local Python 3.12 runtime was available. No production files or tracked `.coverage` data were changed.

Before D.3, run the focused integration tests on Linux and review failures; agree how D.3 will update metadata without causing D.2 to replace a venv or later lifecycle state. No application delivery or production configuration is required.


## D.2-V.1A

Candidate materialization creates and checks each parent directory individually. Reuse validates the complete schema v1 field set, including the canonical UTC timestamp, and rejects inconsistent metadata without rewriting it. Future lifecycle states require explicit validation rules. Linux tests for the corrected paths remain pending.


## D.2-V.1B

All Git commands require --no-lazy-fetch and a subprocess environment that disables lazy fetching, transport access and interactive prompting. Prepare from complete local objects, including locally available objects in a partial clone. Missing objects and Git without the required option fail locally. No numeric version floor is assumed beyond the required capabilities.


## D.2 acceptance and D.3 boundary

D.2 is accepted in its [Linux verification scope](EXACT_SHA_PREPARATION_VERIFICATION.md#d2-final-verification-closure). Its strict v1 reuse contract remains in force. The [D.3.1 design](DEPENDENCY_ENVIRONMENT_DESIGN_AND_CONTRACT.md) proposes separate verification for approved operational artifacts.
