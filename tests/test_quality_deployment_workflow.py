"""Contract checks for the quality-gated production deployment workflow."""

from pathlib import Path

_WORKFLOW = (
    Path(__file__).resolve().parents[1] / ".github" / "workflows" / "quality.yml"
)


def _deployment_job() -> str:
    workflow = _WORKFLOW.read_text(encoding="utf-8")
    return workflow.split("\n  deploy:\n", maxsplit=1)[1]


def test_deployment_is_limited_to_successful_main_pushes() -> None:
    job = _deployment_job()

    assert "needs:\n      - static_quality\n      - runtime_tests" in job
    assert (
        "if: ${{ github.event_name == 'push' && "
        "github.ref == 'refs/heads/main' && "
        "needs.static_quality.result == 'success' && "
        "needs.runtime_tests.result == 'success' }}"
    ) in job
    assert "false &&" not in job


def test_deployment_uses_workflow_sha_and_skips_obsolete_main_runs() -> None:
    job = _deployment_job()

    assert "DEPLOY_TARGET_SHA: ${{ github.sha }}" in job
    assert "git ls-remote --exit-code origin refs/heads/main" in job
    assert '[[ "$current_main" != "$DEPLOY_TARGET_SHA" ]]' in job
    assert "Skipping stale deployment" in job


def test_deployments_are_serialized_without_cancelling_active_deployments() -> None:
    job = _deployment_job()

    assert "group: production-deployment" in job
    assert "cancel-in-progress: false" in job


def test_ssh_uses_required_secrets_and_pinned_host_verification() -> None:
    job = _deployment_job()

    for name in ("VM_HOST", "VM_USER", "VM_SSH_KEY", "VM_KNOWN_HOSTS"):
        assert f"{name}: ${{{{ secrets.{name} }}}}" in job
    assert 'ssh-keygen -F "$VM_HOST" -f "$known_hosts_file"' in job
    assert "StrictHostKeyChecking=yes" in job
    assert "GlobalKnownHostsFile=/dev/null" in job
    assert "ssh-keyscan" not in job
    assert "StrictHostKeyChecking=no" not in job


def test_remote_deploy_fetches_and_verifies_exact_sha_and_propagates_failure() -> None:
    job = _deployment_job()

    assert "set -Eeuo pipefail" in job
    assert "git fetch --no-tags origin refs/heads/main" in job
    assert '[[ "$fetched_sha" == "$target_sha" ]]' in job
    assert 'app_root="/home/ubuntu/projects/AI-News-Telegram-Bot"' in job
    assert 'bash scripts/deploy.sh "$target_sha"' in job
    assert '[[ "$deployed_sha" == "$target_sha" ]]' in job
    assert '[[ -z "$(git status --porcelain=v1 --untracked-files=all)" ]]' in job
