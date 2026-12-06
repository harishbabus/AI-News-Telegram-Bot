# Release Layout and Lifecycle Contracts

**Phase:** 1.16.6D.1
**Status:** D.1 design accepted as the basis for local implementation; production adoption is not approved.
**Production deployment and Personal Finance activation:** not approved.

## 1. Executive summary

This document proposes a lightweight, filesystem-based release model for the existing Oracle VM. A release is identified by a full Git commit object ID, prepared and validated beside the active release, then made active by replacing one stable symlink. Configuration, logs, and the operational lock remain outside release directories. Each release retains its own Python 3.12 virtual environment so the active and rollback releases do not share mutable packages.

The design extends the approved high-level target in ADR-035. D.1's directory names and lifecycle details are accepted as the basis for local implementation. They are not production paths or deployed contracts. The stable deployment root has not been selected. No production paths or directories were inspected or created.

## 2. Current installation constraints

The current VM installation is an in-place Git checkout. The hosted legacy deployment workflow is restricted to pushes to `main`; its deployment script fetches and hard-resets that checkout to `origin/main`, then installs dependencies into the existing `.venv`. This is neither an atomic release switch nor a rollback-capable operation. The existing cron invocation uses the checkout runner. Keep this layout and its virtual environment intact until a replacement has been prepared and its recovery path demonstrated.

The VM was previously audited as Ubuntu 24.04.5 LTS with Python 3.12.3, two CPUs, approximately 952 MiB RAM, no swap, and substantial free disk at that audit time. These are prior observations, not current measurements. Linux runner and lock behavior passed GitHub-hosted Ubuntu CI, but Oracle VM filesystem, lock, release-switching, dependency-installation, and rollback behavior remain unverified.

## 3. Proposed directory tree

`${DEPLOY_ROOT}` is a placeholder. The owner must approve a concrete absolute path in a later phase after checking the VM filesystem, ownership, existing layout, available space, and access model.

```text
${DEPLOY_ROOT}/
  current -> releases/<full-commit-sha>
  previous -> releases/<full-commit-sha>
  releases/
    <full-commit-sha>/
      .release.json
      .env -> ${DEPLOY_ROOT}/shared/config/production.env
      .venv/
      app/ ...
      personal_finance/ ...
      scripts/ ...
  staging/
    <full-commit-sha>/             # candidate source/materialization only
  shared/
    config/
      production.env               # one authoritative dotenv file
    logs/
      cron.log                     # preserve AI News log continuity as verified
      personal_finance.log
      runner-ai-news.log
      runner-personal-finance.log
      deployment.log
    state/
      operations.lock             # stable; never replace or unlink during normal use
      deployment-journal.json
```

The proposed current and previous links target direct children of `releases`. Candidate source materialization may happen under `staging`, but the final release and its virtual environment must be assembled at their final paths. Do not move an installed virtual environment: generated scripts can contain absolute interpreter paths.

### Path, ownership, and permission contract

- Resolve configured roots to absolute canonical paths before use. Do not infer a production path from a developer home directory or embed an SSH, username, or infrastructure-specific value in repository documentation.
- A later implementation must accept only the approved deployment root and expected direct-child layout. Reject empty paths, relative paths, traversal components, unexpected symlinks, and targets that resolve outside the root.
- The deployment root, releases, staging, shared, config, logs, and state directories should be owned by the dedicated existing execution account selected by the owner. A proposed starting mode is `0700` for directories. The authoritative dotenv, lock, metadata, and runner/deployment logs should be owner-readable/writable only (`0600`); release code and the virtual environment must be accessible to that account. Apply restrictive `umask 077` when creating new objects.
- These are proposed modes, subject to inspection of the real VM and runner requirements. Never silently chmod, chown, or recursively repair an existing path. Fail closed and report an unsafe owner, mode, file type, or symlink.
- `operations.lock` is a regular file with stable identity. Do not delete it as “stale”; an unlocked file is expected. Locking is enforced by the kernel advisory lock, not by file existence.
- Keep `current` and `previous` as the only intentionally managed release-pointer symlinks. Resolve and validate each target as an existing direct release child with matching metadata before use.
- Create no directory automatically until the final root and ownership have explicit approval. Unknown existing directories are preserved.
- Atomic pointer replacement requires temporary links and target links on the same filesystem, with a same-filesystem rename. If the filesystem cannot provide the required rename semantics, stop rather than silently use a copy/delete switch.

The release identifier is the complete lowercase hexadecimal Git object ID for the repository's object format (40 characters for the current SHA-1 repository). Validate exact length and character set, verify the object exists and is a commit, and never accept a branch name, abbreviated SHA, path fragment, or shell expression as a release name.

## 4. Release lifecycle

Filesystem state and validated metadata are sufficient for the initial implementation; a database or general orchestration layer is not proposed.

| State | Meaning | Allowed next state |
| --- | --- | --- |
| `preparing` | Exact commit source is being materialized in a candidate area. | `source_prepared`, `failed` |
| `source_prepared` | Exact tracked source for the full SHA is published under `releases/<sha>`; no dependencies or validations have run. | `dependencies_ready`, `failed` |
| `dependencies_ready` | Release is at its final path and its release-specific environment was installed and checked. | `validated`, `failed` |
| `validated` | Offline candidate checks passed for the exact source, interpreter, manifest, and expected files. | `ready`, `failed` |
| `ready` | Candidate is eligible for activation; all required metadata is complete. | `active`, `failed` |
| `active` | The stable `current` pointer resolves to this release and metadata agrees. | `previous` |
| `previous` | The former active release is retained as the verified rollback target. | `active`, `retired` |
| `failed` | A preparation/validation/activation stage failed; candidate is not eligible to run. | `preparing` only through explicit verified recovery, or `retired` after review |
| `retired` | Not active or previous and eligible for later cleanup review. | terminal |

Do not promote a candidate after failed or skipped validation. A repeated request for the already-active full SHA should be an idempotent no-op only after pointer and metadata validation. If a directory for the requested SHA already exists, verify all metadata and contents against the exact target; do not overwrite or reuse an incomplete directory blindly. A failed candidate stays isolated and is not eligible for activation.

An interruption may leave a staging tree, a partially built final release, a temporary metadata file, or a journal entry. On the next operation, reconcile these against the active pointer and validated release metadata. Never infer that an interrupted candidate is ready. Invalid transitions, mismatched SHA values, malformed metadata, or ambiguous pointer state require a sanitized failure and operator review.

## 5. Shared configuration contract

The target is one authoritative dotenv file under external shared configuration. Do not copy secrets into every release and do not source dotenv from shell. Keep the existing file and its owner-only permission intact through migration.

The smallest approach compatible with the current code is a controlled `.env` symlink at each release root pointing to the single external file. AI News calls `load_dotenv()` while importing its settings and currently relies on dotenv discovery. Finance explicitly resolves the repository-root `.env` relative to `Path(__file__).resolve()` and loads it with `override=False`. A root-level link allows both discovery paths to reach the same file while preserving process-environment precedence. The runner does not load or source it.

This behavior must be verified from a candidate release in an isolated synthetic fixture before adoption. In particular, validate AI News dotenv discovery through the active release path and Finance's resolved path through a symlinked release. If these semantics do not match the proposed layout, stop and design explicit configuration-path support as a separately reviewed application change. Do not silently alter import-time loading, precedence, required settings, or feature defaults.

Finance remains disabled/unconfigured during candidate validation unless separately approved. No deployment health check may invoke the real application, require Finance credentials, or send a message. Release metadata must not contain dotenv values, bot tokens, API keys, or destination identifiers.

## 6. Shared logging contract

Application and deployment logs live under the external shared log directory, not in replaceable releases. Preserve the existing AI News log file and its contents during migration; its actual owner and permissions must be rechecked before adoption. Finance gets a distinct append-only application log. Runner operational records remain separate from application output; deployment records include the exact release SHA, stage, sanitized result, and UTC timestamps.

Create new logs with restrictive permissions. Do not change existing file modes automatically. Define rotation and retention before production activation; avoid unbounded growth. Never log complete environment values, credentials, credential-bearing URLs, raw provider/Telegram response bodies, or unfiltered exception text. The earlier Python coverage figures do not measure shell or log safety.

## 7. Stable locking contract

All runners and deployment operations resolve the same `APP_STATE_DIR/operations.lock`. The path is explicitly configured outside `releases`, `staging`, and the `current` symlink target. Future release-based runner invocations must set `APP_STATE_DIR` to this stable shared location; relying on the current default path could change lock identity when release roots change.

Use the Linux-verified exclusive `flock` convention. Application runners retain the approved 60-second wait and statuses 75 (contention) / 78 (preflight failure), preserving application statuses 0–4. Deployment uses the approved candidate 600-second bound and the same contention/preflight distinctions. These values are approved operational policy, but deployment locking is not implemented or Oracle-verified.

The process that acquires the lock owns one descriptor for the full protected operation. Application child processes inherit it under the current runner implementation. Deployment must acquire once and hold through pointer activation or rollback finalization; nested scripts must accept the existing descriptor/lock ownership instead of attempting a second acquisition. A nested acquisition can deadlock or time out.

Candidate source preparation can occur outside the lock because it does not mutate the active release. Activation, rollback, and cleanup require the shared lock. Whether dependency installation can safely overlap scheduled applications remains unresolved on the 952 MiB/no-swap VM; do not assume it can. Locking only coordinates cooperating callers; direct Python execution, old deployed runners, and unrelated processes can bypass it. Migration must eliminate that mixed-runner window.

## 8. Dependency environment strategy

**Recommendation for the initial implementation:** one Python 3.12 virtual environment per release, created at its final absolute release path and left immutable after activation. Candidate code uses its candidate environment; the previous release retains its own compatible environment. This gives the clearest rollback boundary and avoids changing packages under an active or rollback application.

| Strategy | Benefit | Risk/cost | Assessment |
| --- | --- | --- | --- |
| Reuse one mutable production environment | Lowest disk overhead and no second environment installation. | A partial pip failure can leave active code with incompatible packages; rollback may not restore prior dependencies. | Reject for release activation. |
| One environment per release | Code and dependencies roll back together; failed candidate install cannot mutate active environment. | Higher disk use and install time; virtualenv must stay at its final path. | Recommended starting point, pending disk and memory assessment. |
| Environments keyed by manifest/interpreter fingerprint | Can reuse compatible packages and save disk after proven identity checks. | More lifecycle, integrity, ownership, cleanup, and path coupling; same fingerprint is not itself proof of intact environment. | Defer until measured need. |

The candidate interpreter must match production's approved Python 3.12 identity. Record implementation/version, ABI/platform, and resolved base interpreter identity. Install only declared manifests, then run `pip check` and offline validation. A dependency declaration fingerprint can detect manifest changes, but current direct pins do not necessarily lock every transitive artifact; exact reproducibility and package-index availability remain separate questions. No package version changes, extra cache service, or offline wheelhouse is proposed here.

Disk overhead per release and installation peak memory have not been measured. Prior VM disk headroom was ample, but two environments consume more disk; installation may create a memory peak on a 952 MiB VM without swap. D.3 must assess available disk, install behavior, and whether dependency preparation needs a maintenance window or stronger resource safeguards. No production benchmark or installation is authorized here.

## 9. Release metadata contract

Use a small versioned JSON record stored inside each release. Proposed minimum fields:

- `schema_version`.
- Full `commit_sha`.
- SHA-256 fingerprint of runtime dependency manifest files.
- Python implementation, exact version, ABI/platform, and base interpreter identity.
- UTC `prepared_at`.
- `validation_status` and bounded named check results.
- `activated_at` when activated.
- `previous_release_sha` when known.
- Current lifecycle `state`, `failure_stage`, and a sanitized `failure_category` where relevant.

Metadata contains no credentials, dotenv content, chat IDs, raw exception messages, HTTP bodies, or user data. Validate schema, field types, SHA, expected release path, and manifest/interpreter identity before trusting it.

Write metadata to a new restrictive temporary file in the same release directory, flush and fsync as required, then atomically rename it over the record. An incomplete temporary record is ignored as non-authoritative and reviewed during recovery. Keep a small external deployment journal for multi-step activation/recovery, also written atomically and without secrets.

The `current` symlink target is the runtime source of truth; metadata is evidence that the target is a validated release. If pointer, release metadata, and journal disagree, do not guess or automatically switch. Preserve all objects, log a sanitized inconsistency, and require controlled reconciliation. Recovery logic must handle a crash between updating `previous`, replacing `current`, and recording activation metadata.

## 10. Candidate isolation and validation

Candidate preparation must not mutate `current`, the previous release, the shared dotenv, existing logs, cron, or the active virtual environment. Validate exact SHA availability and commit identity before materialization. Build the candidate at its final release path; never use a production application run as a health check.

CI remains responsible for static quality, the 3.12/3.14 test matrix, and Linux runner tests. VM-side candidate checks should be bounded and offline: expected file inventory, exact SHA and manifest fingerprint, Python identity, environment executable, `pip check`, syntax/import checks that do not load application settings or make requests, synthetic settings/file-loading checks in an isolated fixture, and runner preflight against synthetic state/log directories. No Telegram, email, Gold API, AI provider call, production dotenv read, or application delivery is part of candidate validation.

## 11. Activation and recovery invariants

Activation is eligible only for a `ready` release whose SHA and metadata match the validated workflow target. Under the shared lock, verify that the active pointer still matches the expected prior release, update the previous reference, and atomically replace `current` using a same-filesystem rename. Re-read both links and metadata after the switch. Any mismatch blocks further work and invokes the separately implemented recovery procedure; no fallback to `origin/main` or another SHA is permitted.

Before pointer replacement, failures leave the active release untouched; retain or mark the candidate failed. During an interrupted switch, preserve journal, links, and releases and reconcile before any new deployment. After activation, recovery must restore the verified previous release and its own environment under the same lock. Preserve the shared configuration and scheduler separately. No application should be automatically run after deployment to test delivery. These are design invariants, not tested recovery guarantees; D.5 and D.6 must implement and fault-test them.

## 12. Bootstrap migration sequence

The migration from the in-place checkout is a controlled cutover, not a script-only file copy:

1. Complete release tooling and offline integration tests; keep the workflow's deployment job hard-disabled.
2. Before any unsafe `main` integration, explicitly disable or replace the hosted legacy main deployment path and verify its state. Do not assume new scripts are already installed on the VM. The owner has confirmed VM deployment is exclusively through GitHub Actions, but hosted workflow state must still be checked at cutover.
3. Reinspect the VM's real filesystem, free space, owners/modes, Python 3.12, `flock`, dotenv metadata, AI News log, cron, and deployed SHA. Select and approve the stable root/config/log/state locations; do not copy or display secrets.
4. Preserve the entire old checkout, `.venv`, dotenv, and logs unchanged. Prepare the first release from the observed deployed commit with a release-specific environment, shared dotenv link, and candidate validation. Keep the existing service path available as a recovery source.
5. Plan a brief coordinated scheduler cutover. The currently installed cron invocation may not use the new cooperating lock. Avoid running old and new runners concurrently: pause/quiesce the old invocation and manual executions under separate approval, then switch cron to the new runner and verify metadata/lock behavior without executing a real report. This may cause a missed daily report; explicitly accept or reschedule it rather than risking duplicate delivery.
6. Only after the new AI News invocation path and recovery have been demonstrated should the old in-place layout be retired. Finance scheduling and activation are separate approvals and remain disabled.
7. Enable the new main deployment route only after Phase 1.16.7 review and explicit production approval; ensure exactly one hosted deployment path remains.

If bootstrap fails before cutover, retain the original checkout/cron and abandon the candidate. If failure occurs during cutover, stop both paths from overlapping and restore the original scheduler and checkout using the approved recovery plan. Do not claim zero downtime or guaranteed rollback before a rehearsed recovery.

## 13. Retention and cleanup

Initially retain the active release and at least one previous release whose metadata and environment have been verified. Keep failed and unknown candidates until manually reviewed. Do not delete shared configuration, logs, state, the stable lock file, unknown directories, or any release referenced by `current`/`previous`.

No automated deletion is proposed for initial deployment. Cleanup eligibility requires the shared lock, validated pointer state, proof the target is neither active nor previous, and evidence no running process uses it. Remove only a specifically identified release directory after review; never recursively delete an unchecked constructed path. Cleanup is a separate operation with its own logs and recovery considerations.

## 14. Resource and security considerations

- **Observed:** prior audit recorded about 952 MiB RAM and no swap; prior disk report had substantial free space. Values are not current measurements.
- **Estimated:** an additional source tree and Python environment per retained release increase disk use; candidate dependency installation can temporarily consume CPU, memory, and disk. No size or peak measurement is available.
- The shared lock prevents cooperating application and deployment commands from overlapping, but cannot stop old runners or direct module execution that bypasses it.
- Keep candidate data, metadata, logs, config, and lock owned by the approved execution identity. Fail closed on unsafe paths; avoid `sudo`, broad chmod/chown, secret duplication, or shell sourcing.
- Exact SHA validation prevents branch drift only when the future deployment script independently verifies the requested commit and ordering. GitHub workflow concurrency is not a substitute for remote stale-target checks.
- GitHub-hosted Linux CI verified current runner behavior, not Oracle filesystem atomicity, VM resource suitability, deployment, or rollback.

## 15. Required future implementation files

Later phases are expected to touch narrowly scoped deployment tooling and tests, subject to review:

- A candidate preparation/orchestration interface under `scripts/` that accepts only validated exact SHA input.
- Release metadata and filesystem validation helpers with atomic writes.
- A deployment runner that uses the shared lock identity, preserves existing deployment credentials by secret name only, and never executes the legacy in-place reset path.
- Quality workflow integration only after deployment and rollback tooling pass review; current hard-false safeguard remains.
- Offline Linux integration tests using temporary roots, fake Git repositories, synthetic interpreters/commands, injected failures, symlink checks, lock contention, interrupted metadata/pointer operations, and rollback verification.
- Documentation for approved production root, ownership, permissions, retention, scheduler migration, and explicit activation approval.

No implementation file is changed by D.1.

## 16. Outstanding decisions

1. Approve a concrete stable deployment root and shared config/log/state locations after read-only VM inspection.
2. Confirm the deployment/execution ownership identity and exact permission requirements for cron and GitHub Actions SSH execution.
3. Decide whether candidate dependency installation can overlap applications on the small no-swap VM or requires a maintenance window.
4. Confirm acceptable transitive dependency reproducibility and package-index reliance without changing pins in D.1.
5. Approve the scheduler cutover window and handling of a potentially missed AI News report.
6. Approve retention limits only after measuring release/environment disk consumption.
7. Decide whether failed candidates are retained indefinitely until manual cleanup or for a bounded reviewed period.

## 17. D.2 implementation status

The local exact-SHA source preparation component is documented in [Exact-SHA Candidate Preparation](EXACT_SHA_CANDIDATE_PREPARATION.md). It materializes committed Git blobs into an isolated same-filesystem staging directory, validates them, writes `source_prepared` metadata, and publishes without replacement. It does not install dependencies, validate or activate a candidate. Linux runtime verification of this new component remains pending; the accepted Phase 1.16.6C runner CI does not verify D.2.

## 18. D.2 acceptance status and next phase

D.1 was accepted as the local implementation basis. D.2's component and offline test suite are implemented, and Windows portable tests and local quality checks pass. D.2 is not fully runtime-verified until its Linux-only publication, locking, path permission, idempotency, and failure-isolation tests execute on Linux. No production checkout or VM state was touched.

D.3 must create release-specific environments only at final release paths, preserve the `source_prepared` state without treating it as ready, and retain the prior release/environment. D.2 must be extended only through an explicit reviewed lifecycle transition; it must never overwrite or reset an environment or release that has advanced beyond `source_prepared`.


## D.2-V.1A

Source preparation validates the complete v1 metadata record and creates private directory components individually. Later lifecycle states require explicit schema validation. Directory fsync and crash recovery remain D.5/D.6 work.


## D.2-V.1B

Source preparation accepts locally complete promisor repositories. Required objects must already be available via the permitted local object database. Missing commits, trees or blobs fail locally. The orchestration host must pass the Git no-lazy-fetch capability check before adoption.


## D.3.1 proposed dependency transition

The [dependency environment contract](DEPENDENCY_ENVIRONMENT_DESIGN_AND_CONTRACT.md) proposes creation at the final release-local path and a strictly validated schema v2 record after successful preparation. D.2 v1 reuse stays restricted to pristine source-prepared releases. The active and previous environments remain protected.


## D.3.2-V.1A writer supervision

The stable state directory can contain `dependency-writer-inflight.json`. An abandoned or unresolved guard blocks ordinary operations under the same lock. A v1 release with incomplete `.venv` still requires explicit recovery. Later activation and rollback must honor the guard.
