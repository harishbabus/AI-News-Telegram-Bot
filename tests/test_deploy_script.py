"""Linux integration tests for the conventional exact-revision deploy script."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

LINUX_DEPLOY_TOOLS_AVAILABLE = (
    sys.platform == "linux"
    and shutil.which("bash") is not None
    and shutil.which("flock") is not None
)
pytestmark = pytest.mark.skipif(
    not LINUX_DEPLOY_TOOLS_AVAILABLE,
    reason="Deployment integration requires Linux Bash and util-linux flock.",
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEPLOY_SCRIPT = PROJECT_ROOT / "scripts" / "deploy.sh"
FAKE_PYTHON = """#!/usr/bin/env bash
set -eu
printf '%s\\n' "$*" >> "$DEPLOY_TEST_CAPTURE"
if [[ "$1" == "-B" && "$2" == "-c" ]]; then
    exit "${DEPLOY_TEST_INTERPRETER_STATUS:-0}"
fi
if [[ "$1" == "-B" && "$2" == "-m" && "$3" == "pip" && "$4" == "check" ]]; then
    count=0
    if [[ -f "$DEPLOY_TEST_PIP_COUNT" ]]; then
        count="$(cat "$DEPLOY_TEST_PIP_COUNT")"
    fi
    count="$((count + 1))"
    printf '%s\\n' "$count" > "$DEPLOY_TEST_PIP_COUNT"
    if [[ "${DEPLOY_TEST_PIP_FAIL_CALL:-0}" == "$count" ]]; then
        exit 1
    fi
    exit 0
fi
printf '%s\\n' 'unexpected fake interpreter invocation' >&2
exit 90
"""


def _git(repository: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["git", *arguments],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def _commit(repository: Path, message: str) -> str:
    _git(repository, "add", "-A")
    _git(repository, "commit", "-m", message)
    return _git(repository, "rev-parse", "HEAD")


@pytest.fixture
def deployment_repository(
    tmp_path: Path,
) -> Iterator[tuple[Path, str, str, dict[str, str]]]:
    repository = tmp_path / "application"
    (repository / "scripts").mkdir(parents=True)
    (repository / "app").mkdir()
    (repository / ".venv" / "bin").mkdir(parents=True)
    (repository / "logs").mkdir()
    shutil.copyfile(DEPLOY_SCRIPT, repository / "scripts" / "deploy.sh")
    (repository / "app" / "main.py").write_text("# AI News entry\n", encoding="utf-8")
    (repository / "app" / "personal_finance_main.py").write_text(
        "# Finance entry\n", encoding="utf-8"
    )
    (repository / "requirements.txt").write_text("requests==1.0\n", encoding="utf-8")
    (repository / ".gitignore").write_text(".env\n.venv/\nlogs/\n", encoding="utf-8")
    (repository / ".env").write_text("synthetic configuration\n", encoding="utf-8")
    (repository / ".env").chmod(0o600)
    fake_python = repository / ".venv" / "bin" / "python"
    fake_python.write_text(FAKE_PYTHON, encoding="utf-8", newline="\n")
    fake_python.chmod(0o700)
    (repository / ".venv" / "keep.txt").write_text("preserve venv\n", encoding="utf-8")
    (repository / "logs" / "existing.log").write_text(
        "preserve log\n", encoding="utf-8"
    )

    _git(repository, "init", "--quiet")
    _git(repository, "config", "user.name", "Deployment Test")
    _git(repository, "config", "user.email", "deployment-test@example.test")
    initial_sha = _commit(repository, "initial")
    (repository / "revision.txt").write_text("candidate\n", encoding="utf-8")
    target_sha = _commit(repository, "candidate")
    _git(repository, "checkout", "--detach", initial_sha)
    assert _git(repository, "rev-parse", "HEAD") == initial_sha
    assert not _git(repository, "status", "--porcelain=v1", "--untracked-files=all")

    capture = tmp_path / "python-calls.txt"
    pip_count = tmp_path / "pip-count.txt"
    environment = {
        **os.environ,
        "DEPLOY_TEST_CAPTURE": str(capture),
        "DEPLOY_TEST_PIP_COUNT": str(pip_count),
        "DEPLOY_TEST_PIP_FAIL_CALL": "0",
        "DEPLOY_TEST_INTERPRETER_STATUS": "0",
    }
    yield repository, initial_sha, target_sha, environment


def _run_deploy(
    repository: Path,
    target_sha: str,
    environment: dict[str, str],
    *,
    timeout: float = 10,
) -> subprocess.CompletedProcess[str]:
    bash = shutil.which("bash")
    assert bash is not None
    return subprocess.run(
        [bash, str(repository / "scripts" / "deploy.sh"), target_sha],
        cwd=repository,
        env=environment,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


@pytest.mark.parametrize(
    ("target", "category"),
    [("invalid", "target_sha_invalid"), ("f" * 40, "target_revision_unavailable")],
)
def test_deploy_rejects_invalid_or_unavailable_target(
    deployment_repository: tuple[Path, str, str, dict[str, str]],
    target: str,
    category: str,
) -> None:
    repository, initial_sha, _, environment = deployment_repository

    completed = _run_deploy(repository, target, environment)

    assert completed.returncode != 0
    assert f"category={category}" in completed.stderr
    assert _git(repository, "rev-parse", "HEAD") == initial_sha


def test_deploy_rejects_dirty_checkout_without_discarding_changes(
    deployment_repository: tuple[Path, str, str, dict[str, str]],
) -> None:
    repository, initial_sha, target_sha, environment = deployment_repository
    changed_file = repository / "app" / "main.py"
    changed_file.write_text("local change\n", encoding="utf-8")

    completed = _run_deploy(repository, target_sha, environment)

    assert completed.returncode != 0
    assert "category=worktree_dirty" in completed.stderr
    assert changed_file.read_text(encoding="utf-8") == "local change\n"
    assert _git(repository, "rev-parse", "HEAD") == initial_sha


def test_deploy_rejects_runtime_manifest_change_before_checkout(
    deployment_repository: tuple[Path, str, str, dict[str, str]],
) -> None:
    repository, initial_sha, _, environment = deployment_repository
    (repository / "requirements.txt").write_text("requests==2.0\n", encoding="utf-8")
    target_sha = _commit(repository, "runtime manifest change")
    _git(repository, "checkout", "--detach", initial_sha)

    completed = _run_deploy(repository, target_sha, environment)

    assert completed.returncode != 0
    assert "category=runtime_manifest_changed" in completed.stderr
    assert _git(repository, "rev-parse", "HEAD") == initial_sha
    assert (repository / "requirements.txt").read_text(
        encoding="utf-8"
    ) == "requests==1.0\n"


def test_deploy_waits_for_shared_application_lock(
    deployment_repository: tuple[Path, str, str, dict[str, str]], tmp_path: Path
) -> None:
    repository, initial_sha, target_sha, environment = deployment_repository
    state_directory = tmp_path / ".ai-news-telegram-bot-state"
    state_directory.mkdir(mode=0o700)
    lock_file = state_directory / "operations.lock"
    lock_file.touch(mode=0o600)
    lock_file.chmod(0o600)
    ready_file = tmp_path / "lock-ready"
    release_file = tmp_path / "release-lock"
    flock_calls = tmp_path / "flock-calls"
    wrapper_directory = tmp_path / "command wrappers"
    wrapper_directory.mkdir()
    real_flock = shutil.which("flock")
    assert real_flock is not None
    flock_wrapper = wrapper_directory / "flock"
    flock_wrapper.write_text(
        '#!/usr/bin/env bash\nprintf "called\\n" >> "$DEPLOY_TEST_FLOCK_CALLS"\n'
        'exec "$DEPLOY_TEST_REAL_FLOCK" "$@"\n',
        encoding="utf-8",
        newline="\n",
    )
    flock_wrapper.chmod(0o700)
    lock_environment = {
        **environment,
        "DEPLOY_TEST_FLOCK_CALLS": str(flock_calls),
        "DEPLOY_TEST_REAL_FLOCK": real_flock,
        "PATH": str(wrapper_directory) + os.pathsep + environment["PATH"],
    }
    holder_script = (
        'exec 9>>"$1"; flock -x 9; : >"$2"; '
        'while [[ ! -e "$3" ]]; do sleep 0.01; done'
    )
    bash = shutil.which("bash")
    assert bash is not None
    holder = subprocess.Popen(
        [
            bash,
            "-c",
            holder_script,
            "lock-holder",
            str(lock_file),
            str(ready_file),
            str(release_file),
        ],
        cwd=repository,
        env=lock_environment,
    )
    deploy_process: subprocess.Popen[str] | None = None
    try:
        deadline = time.monotonic() + 5
        while not ready_file.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready_file.exists()
        flock_calls.write_text("", encoding="utf-8")

        deploy_process = subprocess.Popen(
            [bash, str(repository / "scripts" / "deploy.sh"), target_sha],
            cwd=repository,
            env=lock_environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.monotonic() + 5
        while (
            not flock_calls.exists() or not flock_calls.read_text(encoding="utf-8")
        ) and time.monotonic() < deadline:
            time.sleep(0.01)
        assert flock_calls.read_text(encoding="utf-8").splitlines() == ["called"]
        time.sleep(0.15)
        assert deploy_process.poll() is None
        assert _git(repository, "rev-parse", "HEAD") == initial_sha
    finally:
        release_file.touch()
        holder.wait(timeout=5)
    assert deploy_process is not None
    stdout, stderr = deploy_process.communicate(timeout=10)
    assert deploy_process.returncode == 0, (stdout, stderr)
    assert _git(repository, "rev-parse", "HEAD") == target_sha


def test_deploy_checks_out_requested_revision_and_preserves_local_state(
    deployment_repository: tuple[Path, str, str, dict[str, str]], tmp_path: Path
) -> None:
    repository, initial_sha, target_sha, environment = deployment_repository
    env_before = (repository / ".env").read_bytes()
    venv_before = (repository / ".venv" / "keep.txt").read_bytes()
    log_before = (repository / "logs" / "existing.log").read_bytes()

    completed = _run_deploy(repository, target_sha, environment)

    assert completed.returncode == 0, (completed.stdout, completed.stderr)
    assert f"revision={target_sha}" in completed.stdout
    assert _git(repository, "rev-parse", "HEAD") == target_sha
    assert (repository / ".env").read_bytes() == env_before
    assert (repository / ".venv" / "keep.txt").read_bytes() == venv_before
    assert (repository / "logs" / "existing.log").read_bytes() == log_before
    assert (
        tmp_path / ".ai-news-telegram-bot-state" / "previous-deployment.sha"
    ).read_text(encoding="utf-8") == f"{initial_sha}\n"
    calls = environment["DEPLOY_TEST_CAPTURE"]
    assert Path(calls).read_text(encoding="utf-8").count("-m pip check") == 2
    assert "install" not in Path(calls).read_text(encoding="utf-8")


def test_deploy_rolls_back_after_post_checkout_validation_failure(
    deployment_repository: tuple[Path, str, str, dict[str, str]],
) -> None:
    repository, initial_sha, target_sha, environment = deployment_repository
    environment["DEPLOY_TEST_PIP_FAIL_CALL"] = "2"

    completed = _run_deploy(repository, target_sha, environment)

    assert completed.returncode != 0
    assert "category=post_checkout_runtime_validation" in completed.stderr
    assert f"rolled back revision={initial_sha}" in completed.stderr
    assert _git(repository, "rev-parse", "HEAD") == initial_sha
    assert not (
        repository.parent / ".ai-news-telegram-bot-state" / "previous-deployment.sha"
    ).exists()
