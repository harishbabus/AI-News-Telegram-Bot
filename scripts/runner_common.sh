#!/usr/bin/env bash

# Shared Linux execution and advisory-lock behavior for the application runners.

_runner_log() {
    local message="$1"
    local timestamp
    timestamp="$(date -u '+%Y-%m-%dT%H:%M:%SZ' 2>/dev/null)" || return 1
    printf '%s application=%s %s\n' "$timestamp" "$RUNNER_APPLICATION" \
        "$message" >&9
}

_runner_preflight_failure() {
    local category="$1"
    if [[ ${RUNNER_LOG_READY:-0} == 1 ]]; then
        _runner_log "event=preflight_failure category=$category" || true
    fi
    printf '%s\n' "runner preflight failure category=$category" >&2
    exit 78
}

_runner_signal_handler() {
    local signal_name="$1"
    local signal_status=143
    if [[ "$signal_name" == "INT" ]]; then
        signal_status=130
    elif [[ "$signal_name" == "HUP" ]]; then
        signal_status=129
    fi

    trap - INT TERM HUP
    if [[ -n ${RUNNER_CHILD_PID:-} ]]; then
        kill -s "$signal_name" "$RUNNER_CHILD_PID" 2>/dev/null || true
        wait "$RUNNER_CHILD_PID" 2>/dev/null || true
        RUNNER_CHILD_PID=""
    fi

    _runner_log "event=interrupted signal=$signal_name exit_status=$signal_status" \
        || printf '%s\n' 'runner operational logging failure category=signal_finish' >&2
    exit "$signal_status"
}

_runner_resolve_directory() {
    local path="$1"
    local base="$2"
    if [[ "$path" != /* ]]; then
        path="$base/$path"
    fi
    (cd -- "$path" 2>/dev/null && pwd -L)
}

_runner_check_private_path() {
    local path="$1"
    local expected_owner="$2"
    local mode owner

    mode="$(stat -c '%a' -- "$path" 2>/dev/null)" || return 1
    owner="$(stat -c '%u' -- "$path" 2>/dev/null)" || return 1
    [[ "$owner" == "$expected_owner" ]] || return 1
    [[ "$mode" =~ ^[0-7]+$ ]] || return 1
    (( (8#$mode & 077) == 0 ))
}

_runner_check_owned_directory() {
    local path="$1"
    local expected_owner="$2"
    local mode owner

    mode="$(stat -c '%a' -- "$path" 2>/dev/null)" || return 1
    owner="$(stat -c '%u' -- "$path" 2>/dev/null)" || return 1
    [[ "$owner" == "$expected_owner" ]] || return 1
    [[ "$mode" =~ ^[0-7]+$ ]] || return 1
    (( (8#$mode & 022) == 0 ))
}

runner_main() {
    local application="$1"
    local module="$2"
    local application_log_name="$3"
    local operational_log_name="$4"
    local runner_script script_directory default_root root_value app_root
    local python_value app_python state_value state_dir log_value log_dir
    local lock_file application_log operational_log lock_wait lock_wait_integer
    local lock_wait_fraction
    local effective_uid mode flock_status application_status started_at

    RUNNER_APPLICATION="$application"
    RUNNER_CHILD_PID=""
    RUNNER_LOG_READY=0

    [[ -n ${BASH_VERSION:-} ]] || _runner_preflight_failure "bash_required"
    [[ "$(uname -s 2>/dev/null)" == "Linux" ]] || \
        _runner_preflight_failure "linux_required"
    command -v date >/dev/null 2>&1 || _runner_preflight_failure "date_unavailable"
    command -v stat >/dev/null 2>&1 || _runner_preflight_failure "stat_unavailable"
    command -v id >/dev/null 2>&1 || _runner_preflight_failure "id_unavailable"
    command -v flock >/dev/null 2>&1 || _runner_preflight_failure "flock_unavailable"

    runner_script="${BASH_SOURCE[1]:-}"
    [[ -n "$runner_script" ]] || _runner_preflight_failure "runner_location"
    script_directory="$(cd -- "$(dirname -- "$runner_script")" 2>/dev/null && pwd -L)" \
        || _runner_preflight_failure "runner_location"
    default_root="$(cd -- "$script_directory/.." 2>/dev/null && pwd -L)" \
        || _runner_preflight_failure "application_root"

    if [[ ${APP_ROOT+x} ]]; then
        [[ -n "$APP_ROOT" ]] || _runner_preflight_failure "application_root"
        root_value="$APP_ROOT"
    else
        root_value="$default_root"
    fi
    app_root="$(_runner_resolve_directory "$root_value" "$PWD")" \
        || _runner_preflight_failure "application_root"
    [[ -d "$app_root" ]] || _runner_preflight_failure "application_root"
    [[ -f "$app_root/${module//./\/}.py" ]] || \
        _runner_preflight_failure "entry_point_missing"

    if [[ ${APP_PYTHON+x} ]]; then
        [[ -n "$APP_PYTHON" ]] || _runner_preflight_failure "python_interpreter"
        python_value="$APP_PYTHON"
    else
        python_value="$app_root/.venv/bin/python"
    fi
    if [[ "$python_value" != /* ]]; then
        python_value="$app_root/$python_value"
    fi
    app_python="$python_value"
    [[ -f "$app_python" && -x "$app_python" ]] || \
        _runner_preflight_failure "python_interpreter"

    state_value="${APP_STATE_DIR-}"
    if [[ ${APP_STATE_DIR+x} && -z "$state_value" ]]; then
        _runner_preflight_failure "operational_state_directory"
    fi
    if [[ ! ${APP_STATE_DIR+x} ]]; then
        state_value="${app_root%/*}/.ai-news-telegram-bot-state"
    fi

    log_value="${APP_LOG_DIR-}"
    if [[ ${APP_LOG_DIR+x} && -z "$log_value" ]]; then
        _runner_preflight_failure "application_log_directory"
    fi
    if [[ ! ${APP_LOG_DIR+x} ]]; then
        log_value="$app_root/logs"
    fi

    if [[ "$state_value" != /* ]]; then
        state_value="$app_root/$state_value"
    fi
    if [[ "$log_value" != /* ]]; then
        log_value="$app_root/$log_value"
    fi

    lock_wait="${RUNNER_LOCK_WAIT_SECONDS-60}"
    [[ "$lock_wait" =~ ^([0-9]{1,2})([.][0-9]+)?$ ]] || \
        _runner_preflight_failure "lock_wait_configuration"
    lock_wait_integer="${BASH_REMATCH[1]}"
    lock_wait_fraction="${BASH_REMATCH[2]:-}"
    if (( 10#$lock_wait_integer > 60 )); then
        _runner_preflight_failure "lock_wait_configuration"
    fi
    if (( 10#$lock_wait_integer == 60 )) && \
        [[ -n "$lock_wait_fraction" && ! "$lock_wait_fraction" =~ ^[.]0+$ ]]; then
        _runner_preflight_failure "lock_wait_configuration"
    fi

    umask 077
    if ! mkdir -p -- "$state_value" "$log_value" 2>/dev/null; then
        _runner_preflight_failure "operational_directory"
    fi
    state_dir="$(_runner_resolve_directory "$state_value" "$app_root")" \
        || _runner_preflight_failure "operational_state_directory"
    log_dir="$(_runner_resolve_directory "$log_value" "$app_root")" \
        || _runner_preflight_failure "application_log_directory"
    [[ ! -L "$state_value" && ! -L "$log_value" ]] || \
        _runner_preflight_failure "operational_directory_type"
    [[ -d "$state_dir" && -w "$state_dir" && -x "$state_dir" ]] || \
        _runner_preflight_failure "operational_state_directory"
    [[ -d "$log_dir" && -w "$log_dir" && -x "$log_dir" ]] || \
        _runner_preflight_failure "application_log_directory"

    effective_uid="$(id -u 2>/dev/null)" || _runner_preflight_failure "execution_user"
    _runner_check_private_path "$state_dir" "$effective_uid" || \
        _runner_preflight_failure "operational_state_permissions"
    _runner_check_owned_directory "$log_dir" "$effective_uid" || \
        _runner_preflight_failure "application_log_directory_permissions"

    lock_file="$state_dir/operations.lock"
    application_log="$log_dir/$application_log_name"
    operational_log="$log_dir/$operational_log_name"
    for mode in "$lock_file" "$application_log" "$operational_log"; do
        if [[ -L "$mode" ]]; then
            _runner_preflight_failure "operational_file_type"
        fi
        if [[ -e "$mode" && ! -f "$mode" ]]; then
            _runner_preflight_failure "operational_file_type"
        fi
        if [[ -e "$mode" ]]; then
            _runner_check_private_path "$mode" "$effective_uid" || \
                _runner_preflight_failure "operational_file_permissions"
        fi
    done

    # Restrictive umask applies to newly created files; existing modes are never changed.
    if ! { exec 7>>"$lock_file"; } 2>/dev/null; then
        _runner_preflight_failure "lock_file_access"
    fi
    if ! { exec 8>>"$application_log"; } 2>/dev/null; then
        _runner_preflight_failure "application_log_access"
    fi
    if ! { exec 9>>"$operational_log"; } 2>/dev/null; then
        _runner_preflight_failure "operational_log_access"
    fi
    RUNNER_LOG_READY=1

    if flock -x -w "$lock_wait" -E 75 7 2>/dev/null; then
        :
    else
        flock_status=$?
        if [[ "$flock_status" == 75 ]]; then
            _runner_log "event=lock_contention wait_seconds=$lock_wait" || true
            printf '%s\n' "runner lock unavailable application=$application" >&2
            exit 75
        fi
        _runner_preflight_failure "lock_acquisition"
    fi

    # Check under the operations lock. Directory enumeration also detects
    # dangling links and reports inspection errors instead of assuming absence.
    local writer_guard
    if ! writer_guard="$(find "$state_dir" -maxdepth 1 -name 'dependency-writer-inflight.json' -print 2>/dev/null)" ||
        [[ -n "$writer_guard" ]]; then
        _runner_preflight_failure "dependency_recovery_required"
    fi

    trap '_runner_signal_handler INT' INT
    trap '_runner_signal_handler TERM' TERM
    trap '_runner_signal_handler HUP' HUP

    started_at="$SECONDS"
    _runner_log "event=start module=$module" || {
        printf '%s\n' 'runner operational logging failure category=start' >&2
        exit 78
    }

    (
        cd -- "$app_root" || exit 78
        exec "$app_python" -m "$module"
    ) >&8 2>&1 &
    RUNNER_CHILD_PID=$!

    if wait "$RUNNER_CHILD_PID"; then
        application_status=0
    else
        application_status=$?
    fi
    RUNNER_CHILD_PID=""

    if ! _runner_log "event=finish exit_status=$application_status elapsed_seconds=$((SECONDS - started_at))"; then
        printf '%s\n' 'runner operational logging failure category=finish' >&2
    fi

    exit "$application_status"
}
