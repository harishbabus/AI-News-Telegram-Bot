#!/usr/bin/env bash

# Deploy an already available, quality-verified commit into the conventional
# checkout while holding the same lock used by both application runners.
set -Eeuo pipefail

_deploy_error() {
    local category="$1"
    printf 'Deployment failed category=%s\n' "$category" >&2
    exit 1
}

_deploy_path_identity() {
    stat -c '%d:%i' -- "$1" 2>/dev/null
}

_deploy_private_path() {
    local path="$1"
    local expected_owner="$2"
    local owner mode
    owner="$(stat -c '%u' -- "$path" 2>/dev/null)" || return 1
    mode="$(stat -c '%a' -- "$path" 2>/dev/null)" || return 1
    [[ "$owner" == "$expected_owner" && "$mode" =~ ^[0-7]+$ ]] || return 1
    (( (8#$mode & 077) == 0 ))
}

_deploy_restore() {
    local previous_sha="$1"
    if git checkout --detach "$previous_sha" >/dev/null 2>&1; then
        printf 'Deployment rolled back revision=%s\n' "$previous_sha" >&2
        return 0
    fi
    printf 'Deployment failed category=rollback_failed previous_revision=%s\n' \
        "$previous_sha" >&2
    return 1
}

if [[ "$#" != 1 ]]; then
    _deploy_error "target_sha_invalid"
fi
target_sha="$1"
if [[ ! "$target_sha" =~ ^[0-9a-f]{40}$ ]]; then
    _deploy_error "target_sha_invalid"
fi

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)" || \
    _deploy_error "script_location"
app_root="$(cd -- "$script_dir/.." && pwd -P)" || \
    _deploy_error "repository_location"
cd -- "$app_root" || _deploy_error "repository_location"

repository_root="$(git rev-parse --show-toplevel 2>/dev/null)" || \
    _deploy_error "repository_unavailable"
[[ "$repository_root" == "$app_root" ]] || _deploy_error "repository_mismatch"

resolved_sha="$(git rev-parse --verify --quiet "${target_sha}^{commit}" 2>/dev/null)" || \
    _deploy_error "target_revision_unavailable"
[[ "$resolved_sha" == "$target_sha" ]] || _deploy_error "target_revision_invalid"
previous_sha="$(git rev-parse --verify HEAD 2>/dev/null)" || \
    _deploy_error "current_revision_unavailable"

if ! git diff --quiet "$previous_sha" "$target_sha" -- requirements.txt; then
    _deploy_error "runtime_manifest_changed"
fi

worktree_status="$(git status --porcelain=v1 --untracked-files=all 2>/dev/null)" || \
    _deploy_error "worktree_inspection_failed"
[[ -z "$worktree_status" ]] || _deploy_error "worktree_dirty"

[[ -f .env && ! -L .env ]] || _deploy_error "configuration_file_unavailable"
[[ -d .venv && ! -L .venv ]] || _deploy_error "virtual_environment_unavailable"
[[ -d logs && ! -L logs ]] || _deploy_error "application_logs_unavailable"
for protected_path in .env .venv logs; do
    if [[ -n "$(git ls-tree -r --name-only "$target_sha" -- "$protected_path")" ]]; then
        _deploy_error "target_contains_protected_path"
    fi
done

effective_uid="$(id -u 2>/dev/null)" || _deploy_error "execution_user"
_deploy_private_path .env "$effective_uid" || _deploy_error "configuration_permissions"
python_path="$app_root/.venv/bin/python"
[[ -f "$python_path" && -x "$python_path" ]] || \
    _deploy_error "python_interpreter_unavailable"

# This location and filename are shared with scripts/runner_common.sh.
state_dir="${app_root%/*}/.ai-news-telegram-bot-state"
umask 077
if [[ ! -e "$state_dir" ]]; then
    mkdir -m 700 -- "$state_dir" 2>/dev/null || _deploy_error "state_directory"
fi
[[ -d "$state_dir" && ! -L "$state_dir" ]] || _deploy_error "state_directory"
_deploy_private_path "$state_dir" "$effective_uid" || \
    _deploy_error "state_directory_permissions"

lock_file="$state_dir/operations.lock"
if [[ -L "$lock_file" || ( -e "$lock_file" && ! -f "$lock_file" ) ]]; then
    _deploy_error "lock_file_type"
fi
if [[ -e "$lock_file" ]]; then
    _deploy_private_path "$lock_file" "$effective_uid" || \
        _deploy_error "lock_file_permissions"
fi
exec 9>>"$lock_file" || _deploy_error "lock_file_access"
_deploy_private_path "$lock_file" "$effective_uid" || \
    _deploy_error "lock_file_permissions"
if flock -x -w 60 -E 75 9 2>/dev/null; then
    :
else
    lock_status=$?
    if [[ "$lock_status" == 75 ]]; then
        _deploy_error "application_lock_timeout"
    fi
    _deploy_error "application_lock_failed"
fi

worktree_status="$(git status --porcelain=v1 --untracked-files=all 2>/dev/null)" || \
    _deploy_error "worktree_inspection_failed"
[[ -z "$worktree_status" ]] || _deploy_error "worktree_dirty"
writer_guard="$(find "$state_dir" -maxdepth 1 \
    -name 'dependency-writer-inflight.json' -print -quit 2>/dev/null)" || \
    _deploy_error "recovery_guard_inspection"
[[ -z "$writer_guard" ]] || _deploy_error "dependency_recovery_required"

env_identity="$(_deploy_path_identity .env)" || _deploy_error "configuration_identity"
venv_identity="$(_deploy_path_identity .venv)" || _deploy_error "virtual_environment_identity"
logs_identity="$(_deploy_path_identity logs)" || _deploy_error "application_logs_identity"

_deploy_validate_runtime() {
    "$python_path" -B -c 'import sys; from pathlib import Path; expected = Path(sys.argv[1]).resolve(); actual = Path(sys.prefix).resolve(); supported = sys.version_info[:2] in {(3, 12), (3, 14)}; raise SystemExit(0 if actual == expected and supported else 1)' "$app_root/.venv" \
        >/dev/null 2>&1 || return 1
    "$python_path" -B -m pip check >/dev/null 2>&1 || return 1
}

if ! _deploy_validate_runtime; then
    _deploy_error "runtime_validation"
fi

if [[ "$target_sha" == "$previous_sha" ]]; then
    printf 'Deployment already current revision=%s\n' "$target_sha"
    exit 0
fi

printf 'Deployment started target_revision=%s\n' "$target_sha"
if ! git checkout --detach "$target_sha" >/dev/null 2>&1; then
    _deploy_restore "$previous_sha" || exit 1
    _deploy_error "checkout_failed"
fi

post_checkout_status="$(git status --porcelain=v1 --untracked-files=all 2>/dev/null)" || \
    post_checkout_status="inspection_failed"
if [[ -n "$post_checkout_status" || ! -f app/main.py || ! -f app/personal_finance_main.py ]]; then
    _deploy_restore "$previous_sha" || exit 1
    _deploy_error "checkout_validation"
fi

if [[ "$(_deploy_path_identity .env 2>/dev/null || true)" != "$env_identity" || \
    "$(_deploy_path_identity .venv 2>/dev/null || true)" != "$venv_identity" || \
    "$(_deploy_path_identity logs 2>/dev/null || true)" != "$logs_identity" ]]; then
    _deploy_restore "$previous_sha" || exit 1
    _deploy_error "protected_path_changed"
fi

if ! _deploy_validate_runtime; then
    _deploy_restore "$previous_sha" || exit 1
    _deploy_error "post_checkout_runtime_validation"
fi

rollback_record="$state_dir/previous-deployment.sha"
temporary_record="$state_dir/.previous-deployment.sha.$$"
if ! printf '%s\n' "$previous_sha" >"$temporary_record" || \
    ! chmod 600 -- "$temporary_record" || \
    ! mv -f -- "$temporary_record" "$rollback_record"; then
    rm -f -- "$temporary_record" 2>/dev/null || true
    _deploy_restore "$previous_sha" || exit 1
    _deploy_error "rollback_record_write"
fi

printf 'Deployment succeeded revision=%s previous_revision=%s\n' \
    "$target_sha" "$previous_sha"
