#!/usr/bin/env bash

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -L)" || {
    printf '%s\n' 'runner preflight failure category=runner_location' >&2
    exit 78
}

# shellcheck source=scripts/runner_common.sh
source "$SCRIPT_DIR/runner_common.sh" || {
    printf '%s\n' 'runner preflight failure category=runner_helper' >&2
    exit 78
}

runner_main "personal_finance" "app.personal_finance_main" \
    "personal_finance.log" "runner-personal-finance.log"
