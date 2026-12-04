# Oracle VM environment audit

Audit date: 2026-12-04. This read-only audit was performed after Git Checkpoint 4. It did not deploy or execute either application.

## Scope and method

The operator-authorized SSH alias resolved locally, strict host-key verification succeeded, and the reported server identity matched the operator-provided expected identity. Remote commands were limited to operating-system, resource, clock, file-metadata, Git, Python/package, scheduler, and sanitized log-count inspection. No private key or dotenv value was read. No `sudo`, file creation, package operation, Git mutation, service operation, application run, or external API request occurred.

Deployment configuration identifies the application directory as `~/projects/AI-News-Telegram-Bot`; it is an existing directory on the VM. Detailed host, alias, key, address, and account identifiers are omitted from this public document.

## Operating system and resources

| Item | Observed |
| --- | --- |
| OS | Ubuntu 24.04.5 LTS |
| Kernel | Linux 7.0.0-1016-oracle |
| CPU architecture | x86_64; 2 available CPUs; AMD EPYC 7551 processor family |
| Memory | 952 MiB total; about 669 MiB available at inspection |
| Swap | No configured swap devices |
| Repository filesystem | 45 GiB total; 4.4 GiB used; 40 GiB available (10%) |
| Repository filesystem inodes | 5,980,160 total; 149,588 used; 5,830,572 available (3% used) |
| Uptime | About 20 days, 12 hours |

The initial Finance workload is lightweight and the VM appears resource-suitable by inspection. There is no Finance benchmark. Memory is limited and no swap is configured, so concurrent AI News/provider activity and future operational load should be considered during deployment preparation.

## Timezone and clock

The system timezone is `Etc/UTC`. Local server time, UTC, and `Asia/Kolkata` conversion were consistent at inspection. `timedatectl` reported NTP enabled and synchronized; `systemd-timesyncd` was active. The application can derive IST independently, while quote-age calculations still rely on this system clock remaining synchronized.

## Deployment location, ownership, and permissions

The repository, `.venv`, inspected application source file, runner/deploy scripts, and log directory are owned by the deployment account. The repository and venv directories have mode `0775`; the inspected source file and shell scripts have mode `0664`. The scripts are invoked through `bash` by the visible workflow and cron command, so their missing execute bit does not prevent those invocation forms.

The repository-root `.env` exists and is owned by the deployment account, but has mode **`0664`**: it is group-writable and readable by other local users. Its contents were not inspected. This is a confirmed configuration confidentiality risk and a **production activation blocker**. Correcting permissions is a separate, explicitly approved VM change; no permission was changed in this audit. The cron log also has mode `0664`; its content was not displayed, so assess whether its current permissions are appropriate for the material it records.

The cron runner changes into the repository directory before starting the venv. This matches the Finance entry point's repository-root dotenv discovery policy. The root dotenv file's presence and metadata are verified; actual dotenv value loading was not tested or performed.

The root dotenv file is therefore the documented configuration location for the new entry point, but the presence of required Finance variable names such as `PERSONAL_FINANCE_CHAT_ID` and the explicit production freshness settings is **NOT VERIFIED**. The crontab has no environment assignments for proxy or application settings. Whether other process-level or external configuration supplies values was not established.

## Deployed Git state

| Item | Observed |
| --- | --- |
| Branch | `main` |
| Deployed commit | `8b55e374ce2152cc00da133b9fc941b83b35f1bd` — `ranking hardening` |
| Deployed working tree | Clean; no tracked modifications or untracked paths |
| VM's local upstream reference | Points to the same commit; this is cached repository metadata, not a live GitHub check |
| Relation to Checkpoint 4 | Deployed commit is an ancestor of local Checkpoint 4 `91c229be4127d6b86f74581969bdddd9023b448a`; the deployed clone did not contain the Checkpoint 4 object |

No fetch was performed. The Finance application service, entry point, and release review from Checkpoint 4 are **not deployed** on the VM.

The deployment workflow obtains its connection settings from GitHub Actions secrets. Local Git has an origin URL configured, but its value was withheld; no local `core.sshCommand` or separate push URL is configured.

## Python runtime and dependencies

The default `python` command is unavailable. `python3` resolves to `/usr/bin/python3` and reports Python 3.12.3. The existing `~/projects/AI-News-Telegram-Bot/.venv` interpreter also reports Python 3.12.3; its pip is 26.1.2. No Python 3.14 interpreter was found in the inspected standard locations.

The following installed runtime package versions match the repository pins exactly:

| Package | Installed | Declared |
| --- | ---: | ---: |
| requests | 2.34.2 | 2.34.2 |
| python-dotenv | 1.2.2 | 1.2.2 |
| openai | 2.44.0 | 2.44.0 |
| google-genai | 2.10.0 | 2.10.0 |
| feedparser | 6.0.12 | 6.0.12 |
| tzdata | 2026.3 | 2026.3 |

Read-only `pip check` reported no broken requirements. The existing venv appears reusable for a later Finance deployment because the Finance work adds no dependencies. This inventory is not a Linux execution test of the Checkpoint 4 application.

## Proxy assessment

No proxy variable names were present in the inspected interactive SSH environment, and the user's crontab contains no proxy variable assignments. Dotenv contents and any application-specific external configuration were not read, so proxy configuration there is **NOT VERIFIED**. Direct network connectivity was not tested. Because the shared transport disables Requests environment overrides, verify the intended egress/proxy requirements before activation.

## Preliminary scheduler inventory

The cron service is installed, active, and enabled. The deployment account has one scheduled entry: the existing AI News runner at `30 0 * * *` (00:30 UTC / 06:00 IST). Seventeen systemd timer units were visible, with no timer names matching this application; there were no queued `at` jobs. No Finance cron entry exists.

This is preliminary inventory only. Whether this VM cron overlaps the repository's scheduled GitHub Actions job, which scheduler is authoritative, and how a Finance schedule should be owned are reserved for Phase 1.16.2. No schedule was changed.

## Existing AI News operational health

The existing cron log was readable; metadata showed 96,790 bytes and a modification time of 2026-12-04 00:31 UTC. A sanitized count of its 709 available lines found 9 runner-start records and 9 runner-finish records, 0 uppercase `ERROR` matches, 0 traceback matches, and 0 exception mentions. It also contained 9 send-related matches. A broader failure-word count found 9 lines, but their context was deliberately not exposed and they could not be classified as application failures from counts alone.

These counts are evidence of recent runner completion and Telegram-related logging, not proof of Telegram API acceptance, human receipt, or message readership. Raw log lines and message content were not displayed.

## Production compatibility matrix

| Area | Local development | Observed production | Status | Action required |
| --- | --- | --- | --- | --- |
| Operating system | Windows 10 Enterprise 25H2 | Ubuntu 24.04.5 LTS | PASS | Linux runtime execution of Finance remains pending. |
| CPU architecture | AMD64 / x86_64 | x86_64 | PASS | None for architecture. |
| Python runtime | 3.14.5 | System and venv Python 3.12.3 | ACTION REQUIRED | Verify the Checkpoint 4 Finance command on the target runtime during deployment preparation; do not infer Linux runtime support from local grammar checks. |
| Virtual environment | Existing local venv | Existing repo `.venv`, Python 3.12.3 | PASS | Reuse only after normal deployment approval and Finance runtime validation. |
| Dependencies | Pinned requirements | All inspected runtime pins match; `pip check` passes | PASS | Recheck after any separately approved deployment operation. |
| Timezone | Finance uses fixed IST date policy | System `Etc/UTC`; IST conversion correct | PASS | Keep NTP synchronization monitored. |
| Clock synchronization | Required | NTP enabled/synchronized; timesyncd active | PASS | Recheck during controlled operation. |
| Dotenv location | Repository-root file | Root `.env` exists at expected location | ACTION REQUIRED | Secure mode `0664` before use for Finance; actual loading was not tested. |
| Proxy requirements | Requests environment overrides disabled | Interactive and crontab proxy variables absent; dotenv uninspected | NOT VERIFIED | Confirm app configuration and direct-egress requirements without exposing values. |
| Git state | Checkpoint 4 `91c229be...` | Clean `main` at ancestor `8b55e374...` | ACTION REQUIRED | Finance checkpoint is not deployed; plan deployment separately. |
| Scheduler | Independent jobs intended | Cron active; one AI News job at 00:30 UTC; no Finance job | ACTION REQUIRED | Phase 1.16.2 must establish schedule ownership and overlap. |
| Available resources | Lightweight Finance workload | 2 CPUs, 952 MiB RAM, no swap, ample disk/inodes | PASS (estimated) | No performance claim; account for memory headroom and concurrent AI News workload. |

## Confirmed findings and blockers

1. **Activation blocker — dotenv permissions:** the root `.env` is world-readable and group-writable (`0664`). No value was inspected and no permission was changed.
2. **Activation blocker — code not deployed:** the VM runs an ancestor commit, not Checkpoint 4.
3. **Activation blocker — Finance schedule absent:** there is no Finance cron entry; schedule ownership and GitHub Actions overlap are not yet established.
4. **Activation blocker — proxy behavior not verified:** app-specific dotenv settings were not inspected and direct connectivity was not tested.
5. **Activation blocker — Finance configuration not verified:** required Finance destination and freshness setting names/values were not inspected; do not assume they are present.
6. **Existing production decisions remain open:** freshness thresholds, provider delays/weekend behavior and onward redistribution terms, actual Finance destination identity/bot permissions, retrieval retry and delivery-time freshness policy, duplicate-delivery tolerance, exit-code handling, and rollback.

## Recommended corrective actions and next phase

- In a separately approved VM change, restrict dotenv access to the deployment account (and only a deliberately selected group if required); review log access permissions without exposing log contents.
- Phase 1.16.2 should inspect VM and GitHub Actions schedule ownership/overlap, deployment state, proxy requirements, and production exit-code handling. Do not add a Finance cron entry in this audit.
- Before activation, resolve the documented production data and Telegram decisions, validate the Finance code on the target Linux/Python 3.12.3 environment through an approved deployment-preparation process, and define rollback and controlled-run procedures.

**Phase 1.16.1 conclusion:** the VM's OS, Python 3.12.3 runtime, pinned runtime dependencies, clock synchronization, and basic resources are compatible by inventory. Production activation is **not ready** because Checkpoint 4 is undeployed and the configuration permissions and other production decisions remain unresolved. Ready to proceed to **Phase 1.16.2 — Existing Deployment and Scheduler Audit**.
