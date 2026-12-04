# Personal Finance configuration readiness

Assessment date: 2026-12-04.

## Scope and current state

This assessment covers the independent Finance settings loader, the entry point's explicit dotenv initialization, the production root dotenv metadata, and an offline synthetic dotenv exercise. It did not inspect production dotenv contents, add Finance values to production, enable Finance, execute either application, or contact an external service.

Phase 1.16.5A — secure existing production configuration: **complete**. Following explicit owner approval, the verified regular root `.env` file was changed from mode `0664` to `0600`. The remote identity was checked first. Owner and group matched the application, cron, and deployment account. No supplementary group members or additional primary-group accounts were found. The VM did not have `getfacl`, so extended ACL entries could not be independently inspected. The same account retains read/write access. Post-change mode is `0600`; owner, group, size, and modification timestamp match the captured pre-change metadata. This is metadata evidence only and does not cryptographically prove the contents are identical.

The previous `0664` mode exposed a potential credential confidentiality risk because other local users could read the file and group members could write it. There is no evidence of credential compromise. Credential rotation was not performed and would require separate operational approval.

Phase 1.16.5B — configuration template and offline validation: **complete**. Phase 1.16.5C — final production Finance configuration: **pending**. Production activation remains unapproved.

## Configuration architecture and contract

AI News continues to use its existing import-time settings behavior. Finance uses `load_personal_finance_settings()` with either an explicit mapping or the process environment; its module does not load dotenv or validate settings at import. The Finance entry point explicitly loads only the repository-root `.env` with `override=False`, then validates configuration before constructing network-capable dependencies. Parent-directory discovery is avoided. Process environment values take precedence.

| Scope | Variables | Requirements |
| --- | --- | --- |
| Shared credential | `BOT_TOKEN` | Required by Finance and AI News; nonblank; never copied into this public template as a real value. |
| AI News destination | `CHAT_ID` | Required by the existing AI News application; optional to Finance and used only for collision detection. Never used as Finance fallback. |
| Finance destination | `PERSONAL_FINANCE_CHAT_ID` | Required whenever Finance settings load, including when the feature is disabled; must identify a destination distinct from `CHAT_ID`. |
| Finance feature | `FINANCE_GOLD_SILVER_RATIO_ENABLED` | Defaults to `true` in the loader. Preparation must set it explicitly to `false`. |
| Gold API timeout | `FINANCE_GOLD_API_TIMEOUT_SECONDS` | Defaults to 10 seconds; finite and positive. |
| Finance freshness | `FINANCE_GOLD_SILVER_MAX_QUOTE_AGE_SECONDS`, `FINANCE_GOLD_SILVER_MAX_TIMESTAMP_SKEW_SECONDS`, `FINANCE_GOLD_SILVER_MAX_FUTURE_TOLERANCE_SECONDS` | Required only when enabled; whole seconds; age positive, skew and future tolerance nonnegative. No production values are approved. |
| AI News-only | `AI_PROVIDER`, provider API keys, and existing email settings | Not required by Finance. Existing AI News behavior and configuration remain unchanged. |

When disabled, settings still require the shared bot token and Finance destination, validate the optional timeout, and do not construct a freshness policy or require threshold variables. The application then skips commodity retrieval and delivery. This is not a production activation state.

## Configuration states

| State | Configuration | Status |
| --- | --- | --- |
| A — Existing AI News production | Preserve current AI News values and schedule; Finance is not deployed or scheduled. | Current production state. |
| B — Finance preparation | Reuse shared bot token, preserve AI News destination, prepare a distinct verified Finance destination, set Finance feature false, omit thresholds, add no Finance scheduler. | Template only; not applied to production. |
| C — Finance activation | Shared token; both distinct destinations; feature enabled; owner-approved age, skew, and future limits; controlled execution approval; scheduler approval. | Pending; no production values or activation approval. |

Do not replace the production `.env` with the example. At a future approved preparation step, merge only reviewed Finance settings while preserving all AI News values. Do not configure thresholds until Phase 1.16.3 follow-up observations and the associated policy/redistribution decisions are complete.

## Template

The sanitized preparation template is [`PERSONAL_FINANCE_PREPARATION.env.example`](PERSONAL_FINANCE_PREPARATION.env.example). It uses placeholders, explicitly disables the Finance feature, sets only the existing safe timeout default, and leaves freshness variables commented and empty. It is not a production configuration and contains no real credentials or destination identifiers.

## Synthetic dotenv file-loading verification

The entry point's actual `_initialize_dotenv()` function was exercised with a synthetic `.env` in an isolated temporary project layout. The module's file location was redirected in-process to that synthetic layout; the real repository `.env` was not selected or read. The test ran with synthetic values, no AI provider credentials, and an audit hook blocking socket connection and DNS events.

| Check | Result |
| --- | --- |
| Repository-root selection relative to the entry-point path | PASS — synthetic root `.env` values were loaded. |
| Actual dotenv parsing | PASS — synthetic Finance destination and feature values reached `os.environ` and the settings loader. |
| Process environment precedence | PASS — pre-set process token remained in effect over the synthetic file value (`override=False`). |
| Disabled feature without freshness variables | PASS — settings loaded with no policy. |
| Enabled feature thresholds | PASS — all three synthetic thresholds created the existing policy. |
| Missing `.env` with missing required setting | PASS — safe configuration error named the missing variable. |
| AI News credentials | PASS — no AI provider variables were required. |
| Destination collision | PASS — numerically equivalent synthetic IDs were rejected. |
| Explicit mapping isolation | PASS — an empty mapping did not fall back to process environment. |
| Network access | PASS — no network request was made; socket/DNS audit events were blocked. |

The temporary synthetic file was removed after the successful run. The first attempt used a system temporary directory whose restrictive sandbox ACL prevented creating its child; that failed attempt contained no dotenv data and was cleaned up. The successful verification used a workspace-local synthetic directory and removed it after the checks.

## Python compatibility

The local launcher reports Python 3.14 only; no local Python 3.12 interpreter is installed. The deployed VM has Python 3.12.3, but no Finance code was transferred or executed there. Prior Python 3.12 grammar checks are not runtime verification. Python 3.12 runtime testing remains pending an approved CI/runtime matrix or controlled deployment preparation.

## Security and Git review

The Finance settings dataclasses exclude the bot token and destination from normal representations. Configuration errors identify variable names and constraints without echoing values. The loader does not dump or mutate the environment, and import does not load configuration. Finance does not use `CHAT_ID` as a destination fallback. No change was made to AI News settings or semantics.

`.gitignore` excludes the root `.env`; Git metadata shows no tracked `.env` file. The example template contains placeholders only. No credentials, actual destination identifiers, or production environment values were added to tracked files.

## Configuration readiness matrix

| Item | Status | Evidence / action |
| --- | --- | --- |
| Existing AI News configuration | PASS | Preserved; no production values inspected or changed. |
| Shared bot token | PASS | Existing configuration remains in place; value not read or reported. |
| AI News destination | PASS | Existing setting retained; no fallback path added. |
| Finance destination | ACTION REQUIRED | Identity and posting permission were verified read-only in Phase 1.16.4; value is not yet configured in production. |
| Destination uniqueness | PASS | Telegram API resolved the destinations as distinct; see the sanitized verification report. |
| Finance feature flag | PASS | Template explicitly sets false; template has not been applied. |
| Gold API timeout | PASS | Existing default is 10 seconds; no adapter changes. |
| Quote-age threshold | NOT VERIFIED | Production value pending observations and approval. |
| Timestamp-skew threshold | NOT VERIFIED | Production value pending observations and approval. |
| Future-timestamp tolerance | NOT VERIFIED | Production value pending observations and approval. |
| Dotenv location | PASS | Repository-root file matches Finance discovery policy. |
| Dotenv ownership | PASS | Owner/group match the app, cron, and deployment account. |
| Dotenv permissions | PASS | Explicitly approved mode change to `0600`; metadata checked after change. |
| Extended ACLs | NOT VERIFIED | `getfacl` unavailable on the VM; permission mode and account/group inventory were inspected. |
| Synthetic dotenv loading | PASS | Actual `python-dotenv` loading was exercised with isolated synthetic file. |
| Environment precedence | PASS | `override=False` preserved a pre-set process value. |
| Disabled-feature behavior | PASS | Loads without thresholds and does not instantiate the commodity feature. |
| Secret handling | PASS | No values read into output or tracked docs; safe model/error behavior reviewed. |
| Python 3.12 runtime compatibility | NOT VERIFIED | Local runtime absent; production code was not executed on the VM. |
| Final production Finance configuration | NOT VERIFIED | No Finance variables were added to production. |
| Production activation | NOT VERIFIED | Remains unapproved and blocked by outstanding provider, deployment, scheduler, and execution decisions. |

## Production configuration procedure (proposed)

1. Complete representative Gold API observations and resolve production freshness thresholds and provider redistribution terms.
2. Complete deployment, scheduler, exit-code, concurrency, proxy, rollback, and target-runtime preparation.
3. Confirm the verified Finance destination through the approved configuration change process; retain the existing AI News destination and shared token.
4. For a preparation-only change, merge the placeholder template with Finance disabled and no thresholds. Review the resulting file metadata and preserve owner-only permissions.
5. Keep Finance unscheduled. A disabled run is not proof of live report delivery.
6. Enable the feature only after threshold approval, controlled execution approval, and scheduler approval. Add all three explicit threshold values with no defaults.
7. Execute a separately authorized controlled run, then verify sanitized outcome and only then plan scheduling.

Rollback must preserve the existing AI News configuration: remove only Finance-specific keys from the root `.env`, restore the prior reviewed file through the approved secret-management procedure, and verify the Finance scheduler is absent/disabled. No rollback was performed or tested in this phase.

## Remaining blockers and next milestone

Phase 1.16.3A initial assessment is complete; 1.16.3B representative observations and 1.16.3C threshold/redistribution decision review remain pending. Production Finance destination configuration, thresholds, deployment quality gating and rollback, scheduler ownership, concurrency, runtime verification, proxy confirmation, controlled application execution, and actual message delivery remain outstanding. Production activation remains unapproved.

Phase 1.16.5A and 1.16.5B are complete. Phase 1.16.5C remains pending. The next independent preparation milestone is **Phase 1.16.6 — Deployment Infrastructure and Exit-Code Handling**.
