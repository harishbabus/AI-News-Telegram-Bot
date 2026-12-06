"""Linux-only tests for the shared-lock application runners."""

from __future__ import annotations

import os
import shutil
import signal
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUNNER_SCRIPTS = {
    "ai_news": PROJECT_ROOT / "scripts" / "run.sh",
    "personal_finance": PROJECT_ROOT / "scripts" / "run_personal_finance.sh",
}
LINUX_SHELL_AVAILABLE = (
    sys.platform == "linux"
    and shutil.which("bash") is not None
    and shutil.which("flock") is not None
)
pytestmark = pytest.mark.skipif(
    not LINUX_SHELL_AVAILABLE,
    reason="Runner locking requires Linux Bash and util-linux flock.",
)

FAKE_INTERPRETER = """#!/usr/bin/env bash
printf 'start %s %s\\n' "$PWD" "$*" >> "$RUNNER_TEST_CAPTURE"
printf 'synthetic application stdout\\n'
printf 'synthetic application stderr\\n' >&2
if [[ -n ${RUNNER_TEST_SLEEP:-} ]]; then
    if [[ ${RUNNER_TEST_EXEC_SLEEP:-0} == 1 ]]; then
        exec sleep "$RUNNER_TEST_SLEEP"
    fi
    sleep "$RUNNER_TEST_SLEEP"
fi
printf 'finish %s\\n' "$*" >> "$RUNNER_TEST_CAPTURE"
exit "${RUNNER_TEST_EXIT:-0}"
"""


@pytest.fixture
def runner_environment(tmp_path: Path) -> Callable[[str], dict[str, str]]:
    app_root = tmp_path / "application root with spaces"
    app_directory = app_root / "app"
    app_directory.mkdir(parents=True)
    (app_directory / "main.py").write_text("", encoding="utf-8")
    (app_directory / "personal_finance_main.py").write_text("", encoding="utf-8")

    fake_python = tmp_path / "fake python"
    fake_python.write_text(FAKE_INTERPRETER, encoding="utf-8", newline="\n")
    fake_python.chmod(0o700)
    state_directory = tmp_path / "shared operational state"
    log_directory = tmp_path / "application logs"
    capture_file = tmp_path / "invocations.txt"

    def make_environment(application: str) -> dict[str, str]:
        return {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(tmp_path),
            "APP_ROOT": str(app_root),
            "APP_PYTHON": str(fake_python),
            "APP_STATE_DIR": str(state_directory),
            "APP_LOG_DIR": str(log_directory),
            "RUNNER_LOCK_WAIT_SECONDS": "0.15",
            "RUNNER_TEST_CAPTURE": str(capture_file),
            "RUNNER_TEST_EXIT": "0",
            "RUNNER_TEST_SLEEP": "",
            "RUNNER_TEST_EXEC_SLEEP": "0",
            "BOT_TOKEN": "synthetic-runner-token-marker",
            "CHAT_ID": "synthetic-news-destination-marker",
            "PERSONAL_FINANCE_CHAT_ID": "synthetic-finance-destination-marker",
            "PYTHON_DOTENV_DISABLED": "1",
        }

    return make_environment


def _run_runner(
    application: str,
    environment: dict[str, str],
    *,
    timeout: float = 5,
) -> subprocess.CompletedProcess[str]:
    bash = shutil.which("bash")
    assert bash is not None
    command = [bash, str(RUNNER_SCRIPTS[application])]
    process = subprocess.Popen(
        command,
        cwd=PROJECT_ROOT,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _terminate_process_tree(process, include_descendants=True)
        stdout, stderr = process.communicate(timeout=2)
        raise subprocess.TimeoutExpired(
            command, timeout, output=stdout, stderr=stderr
        ) from None
    except BaseException:
        _terminate_process_tree(process, include_descendants=True)
        raise
    assert process.returncode is not None
    return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)


def _send_process_group_signal(process_id: int, signal_name: str) -> None:
    """Call Linux-only process-group APIs without suppressing Windows typing."""
    kill_process_group = getattr(os, "killpg", None)
    signal_value = getattr(signal, signal_name, None)
    if not callable(kill_process_group) or signal_value is None:
        raise RuntimeError("Process-group signaling is unavailable on this platform.")
    kill_process_group(process_id, signal_value)


def _terminate_process_tree(
    process: subprocess.Popen[str], *, include_descendants: bool = False
) -> None:
    """Stop only this test's dedicated process group and reap its leader."""
    if process.poll() is None or include_descendants:
        try:
            _send_process_group_signal(process.pid, "SIGTERM")
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            try:
                _send_process_group_signal(process.pid, "SIGKILL")
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
        if include_descendants:
            # The group is unique to this Popen because it starts a new session.
            try:
                _send_process_group_signal(process.pid, "SIGKILL")
            except ProcessLookupError:
                pass
    if process.poll() is None:
        process.kill()
        process.wait(timeout=2)
    if process.stdout is not None or process.stderr is not None:
        try:
            process.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                _send_process_group_signal(process.pid, "SIGKILL")
            except ProcessLookupError:
                pass
            process.communicate(timeout=2)


@pytest.fixture
def tracked_processes() -> Iterator[list[subprocess.Popen[str]]]:
    """Reap test-owned process groups even when a test assertion fails."""
    processes: list[subprocess.Popen[str]] = []
    yield processes
    for process in reversed(processes):
        _terminate_process_tree(process, include_descendants=process.poll() is None)


def _start_tracked_process(
    processes: list[subprocess.Popen[str]],
    command: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    stdout: int | None = None,
    stderr: int | None = None,
) -> subprocess.Popen[str]:
    process = subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdout=stdout,
        stderr=stderr,
        text=True,
        start_new_session=True,
    )
    processes.append(process)
    return process


@pytest.mark.parametrize(
    ("application", "module", "application_log"),
    [
        ("ai_news", "app.main", "cron.log"),
        ("personal_finance", "app.personal_finance_main", "personal_finance.log"),
    ],
)
def test_runner_uses_explicit_interpreter_module_and_spaced_root(
    application: str,
    module: str,
    application_log: str,
    runner_environment: Callable[[str], dict[str, str]],
) -> None:
    environment = runner_environment(application)

    completed = _run_runner(application, environment)

    assert completed.returncode == 0
    capture_file = Path(environment["RUNNER_TEST_CAPTURE"])
    assert capture_file.read_text(encoding="utf-8").splitlines() == [
        f"start {environment['APP_ROOT']} -m {module}",
        f"finish -m {module}",
    ]
    assert (Path(environment["APP_LOG_DIR"]) / application_log).is_file()
    assert (
        Path(environment["APP_LOG_DIR"]) / f"runner-{application.replace('_', '-')}.log"
    ).is_file()
    application_output = (Path(environment["APP_LOG_DIR"]) / application_log).read_text(
        encoding="utf-8"
    )
    assert "synthetic application stdout" in application_output
    assert "synthetic application stderr" in application_output


@pytest.mark.parametrize(
    ("application", "exit_status"),
    [
        (application, exit_status)
        for application in ("ai_news", "personal_finance")
        for exit_status in (0, 1, 2, 3, 4, 9)
    ],
)
def test_runner_preserves_application_exit_status_without_retry(
    application: str,
    exit_status: int,
    runner_environment: Callable[[str], dict[str, str]],
) -> None:
    environment = runner_environment(application)
    environment["RUNNER_TEST_EXIT"] = str(exit_status)

    completed = _run_runner(application, environment)

    assert completed.returncode == exit_status
    assert len(Path(environment["RUNNER_TEST_CAPTURE"]).read_text().splitlines()) == 2


def test_application_logs_append_separately_with_private_new_file_modes(
    runner_environment: Callable[[str], dict[str, str]],
) -> None:
    environment = runner_environment("ai_news")
    log_directory = Path(environment["APP_LOG_DIR"])
    log_directory.mkdir(mode=0o700)
    old_ai_news = log_directory / "cron.log"
    old_finance = log_directory / "personal_finance.log"
    old_ai_news.write_text("existing AI News log\n", encoding="utf-8")
    old_finance.write_text("existing Finance log\n", encoding="utf-8")
    old_ai_news.chmod(0o600)
    old_finance.chmod(0o600)

    first = _run_runner("ai_news", environment)
    finance_env = runner_environment("personal_finance")
    second = _run_runner("personal_finance", finance_env)

    assert first.returncode == second.returncode == 0
    assert old_ai_news.read_text(encoding="utf-8").startswith("existing AI News log\n")
    assert old_finance.read_text(encoding="utf-8").startswith("existing Finance log\n")
    assert stat.S_IMODE(old_ai_news.stat().st_mode) == 0o600
    assert stat.S_IMODE(old_finance.stat().st_mode) == 0o600
    assert stat.S_IMODE(log_directory.stat().st_mode) == 0o700
    assert stat.S_IMODE(Path(environment["APP_STATE_DIR"]).stat().st_mode) == 0o700
    assert (
        stat.S_IMODE(
            (Path(environment["APP_STATE_DIR"]) / "operations.lock").stat().st_mode
        )
        == 0o600
    )
    assert stat.S_IMODE((log_directory / "runner-ai-news.log").stat().st_mode) == 0o600
    runner_logs = (
        log_directory / "runner-ai-news.log",
        Path(finance_env["APP_LOG_DIR"]) / "runner-personal-finance.log",
    )
    for runner_log in runner_logs:
        contents = runner_log.read_text(encoding="utf-8")
        assert "synthetic-runner-token-marker" not in contents
        assert "synthetic-news-destination-marker" not in contents
        assert "synthetic-finance-destination-marker" not in contents
    assert "event=start module=app.main" in (
        log_directory / "runner-ai-news.log"
    ).read_text(encoding="utf-8")
    assert "event=finish exit_status=0 elapsed_seconds=" in (
        log_directory / "runner-ai-news.log"
    ).read_text(encoding="utf-8")


def test_both_runners_share_one_stable_lock_and_unlocked_file_is_accepted(
    runner_environment: Callable[[str], dict[str, str]],
) -> None:
    ai_news_environment = runner_environment("ai_news")
    lock_file = Path(ai_news_environment["APP_STATE_DIR"]) / "operations.lock"
    lock_file.parent.mkdir(mode=0o700)
    lock_file.touch(mode=0o600)
    original_inode = lock_file.stat().st_ino

    ai_news = _run_runner("ai_news", ai_news_environment)
    finance_environment = runner_environment("personal_finance")
    finance = _run_runner("personal_finance", finance_environment)

    assert ai_news.returncode == finance.returncode == 0
    assert lock_file.stat().st_ino == original_inode


def test_default_lock_path_is_shared_across_a_stable_release_symlink(
    runner_environment: Callable[[str], dict[str, str]],
    tmp_path: Path,
) -> None:
    environment = runner_environment("ai_news")
    release_base = tmp_path / "release root"
    release_one = release_base / "release-one"
    release_two = release_base / "release-two"
    current = release_base / "current"
    for release in (release_one, release_two):
        app_directory = release / "app"
        app_directory.mkdir(parents=True)
        (app_directory / "main.py").touch()
        (app_directory / "personal_finance_main.py").touch()
    current.symlink_to(release_one, target_is_directory=True)
    environment["APP_ROOT"] = str(current)
    environment.pop("APP_STATE_DIR")

    ai_news = _run_runner("ai_news", environment)
    lock_file = release_base / ".ai-news-telegram-bot-state" / "operations.lock"
    original_inode = lock_file.stat().st_ino
    current.unlink()
    current.symlink_to(release_two, target_is_directory=True)
    finance_environment = runner_environment("personal_finance")
    finance_environment["APP_ROOT"] = str(current)
    finance_environment.pop("APP_STATE_DIR")

    finance = _run_runner("personal_finance", finance_environment)

    assert ai_news.returncode == finance.returncode == 0
    assert lock_file.stat().st_ino == original_inode


@pytest.mark.parametrize(
    ("first_application", "second_application"),
    [
        ("ai_news", "ai_news"),
        ("personal_finance", "personal_finance"),
        ("ai_news", "personal_finance"),
    ],
)
def test_application_lock_prevents_application_overlap(
    first_application: str,
    second_application: str,
    runner_environment: Callable[[str], dict[str, str]],
    tracked_processes: list[subprocess.Popen[str]],
) -> None:
    first_environment = runner_environment(first_application)
    first_environment["RUNNER_TEST_SLEEP"] = "0.35"
    second_environment = runner_environment(second_application)
    second_environment["RUNNER_TEST_SLEEP"] = "0.05"
    second_environment["RUNNER_LOCK_WAIT_SECONDS"] = "1.0"
    bash = shutil.which("bash")
    assert bash is not None

    first = _start_tracked_process(
        tracked_processes,
        [bash, str(RUNNER_SCRIPTS[first_application])],
        cwd=PROJECT_ROOT,
        env=first_environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    capture_file = Path(first_environment["RUNNER_TEST_CAPTURE"])
    deadline = time.monotonic() + 3
    while not capture_file.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert capture_file.exists(), f"first runner did not start; status={first.poll()}"
    second = _start_tracked_process(
        tracked_processes,
        [bash, str(RUNNER_SCRIPTS[second_application])],
        cwd=PROJECT_ROOT,
        env=second_environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    first_output = first.communicate(timeout=5)
    second_output = second.communicate(timeout=5)

    assert first.returncode == second.returncode == 0
    assert first_output[0] == second_output[0] == ""
    capture = capture_file.read_text(encoding="utf-8").splitlines()
    assert len(capture) == 4
    assert [line.split()[0] for line in capture] == [
        "start",
        "finish",
        "start",
        "finish",
    ]


def test_existing_deployment_lock_causes_contention_without_retry(
    runner_environment: Callable[[str], dict[str, str]],
    tracked_processes: list[subprocess.Popen[str]],
) -> None:
    environment = runner_environment("personal_finance")
    state_directory = Path(environment["APP_STATE_DIR"])
    state_directory.mkdir(mode=0o700)
    lock_file = state_directory / "operations.lock"
    lock_file.touch(mode=0o600)
    capture_before = Path(environment["RUNNER_TEST_CAPTURE"])

    holder = _start_tracked_process(
        tracked_processes,
        [
            shutil.which("bash") or "bash",
            "-c",
            'exec 7>>"$1"; flock -x 7; printf held > "$2"; sleep 0.45',
            "runner-lock-holder",
            str(lock_file),
            str(state_directory / "holder-ready"),
        ],
        env={"PATH": environment["PATH"]},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    ready_file = state_directory / "holder-ready"
    deadline = time.monotonic() + 3
    while not ready_file.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert ready_file.exists(), f"lock holder did not start; status={holder.poll()}"
    completed = _run_runner("personal_finance", environment)
    holder.wait(timeout=5)

    assert completed.returncode == 75
    assert not capture_before.exists()
    assert "event=lock_contention" in (
        Path(environment["APP_LOG_DIR"]) / "runner-personal-finance.log"
    ).read_text(encoding="utf-8")

    acquired_after_release = _run_runner("personal_finance", environment)
    assert acquired_after_release.returncode == 0


def test_lock_is_released_after_application_failure(
    runner_environment: Callable[[str], dict[str, str]],
) -> None:
    environment = runner_environment("ai_news")
    environment["RUNNER_TEST_EXIT"] = "4"
    failed = _run_runner("ai_news", environment)
    environment["RUNNER_TEST_EXIT"] = "0"
    succeeded = _run_runner("personal_finance", environment)

    assert failed.returncode == 4
    assert succeeded.returncode == 0


@pytest.mark.parametrize(
    ("environment_key", "environment_value", "expected_category"),
    [
        ("APP_PYTHON", "missing-interpreter", "python_interpreter"),
        ("APP_ROOT", "missing-application-root", "application_root"),
        ("APP_STATE_DIR", "", "operational_state_directory"),
        ("APP_LOG_DIR", "", "application_log_directory"),
        ("RUNNER_LOCK_WAIT_SECONDS", "61", "lock_wait_configuration"),
    ],
)
def test_invalid_preflight_configuration_returns_78_without_execution(
    environment_key: str,
    environment_value: str,
    expected_category: str,
    runner_environment: Callable[[str], dict[str, str]],
) -> None:
    environment = runner_environment("personal_finance")
    environment[environment_key] = environment_value

    completed = _run_runner("personal_finance", environment)

    assert completed.returncode == 78
    assert expected_category in completed.stderr
    assert not Path(environment["RUNNER_TEST_CAPTURE"]).exists()


def test_missing_entry_point_returns_78_without_global_python_fallback(
    runner_environment: Callable[[str], dict[str, str]],
) -> None:
    environment = runner_environment("personal_finance")
    entry_point = Path(environment["APP_ROOT"]) / "app" / "personal_finance_main.py"
    entry_point.unlink()

    completed = _run_runner("personal_finance", environment)

    assert completed.returncode == 78
    assert "entry_point_missing" in completed.stderr
    assert not Path(environment["RUNNER_TEST_CAPTURE"]).exists()


def test_missing_flock_returns_78_without_execution(
    runner_environment: Callable[[str], dict[str, str]],
    tmp_path: Path,
) -> None:
    environment = runner_environment("ai_news")
    restricted_path = tmp_path / "path without flock"
    restricted_path.mkdir()
    for executable in ("date", "dirname", "id", "mkdir", "stat", "uname"):
        target = shutil.which(executable)
        assert target is not None
        (restricted_path / executable).symlink_to(target)
    environment["PATH"] = str(restricted_path)

    completed = _run_runner("ai_news", environment)

    assert completed.returncode == 78
    assert "flock_unavailable" in completed.stderr
    assert not Path(environment["RUNNER_TEST_CAPTURE"]).exists()


def test_unexpected_lock_failure_is_preflight_error_not_contention(
    runner_environment: Callable[[str], dict[str, str]],
) -> None:
    environment = runner_environment("ai_news")
    state_path = Path(environment["APP_STATE_DIR"])
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text("not a directory", encoding="utf-8")

    completed = _run_runner("ai_news", environment)

    assert completed.returncode == 78
    assert not Path(environment["RUNNER_TEST_CAPTURE"]).exists()


def test_shared_state_directory_with_broad_permissions_is_rejected(
    runner_environment: Callable[[str], dict[str, str]],
) -> None:
    environment = runner_environment("ai_news")
    state_directory = Path(environment["APP_STATE_DIR"])
    state_directory.mkdir(mode=0o755)

    completed = _run_runner("ai_news", environment)

    assert completed.returncode == 78
    assert "operational_state_permissions" in completed.stderr
    assert stat.S_IMODE(state_directory.stat().st_mode) == 0o755
    assert not Path(environment["RUNNER_TEST_CAPTURE"]).exists()


def test_existing_broad_log_permissions_are_not_silently_changed(
    runner_environment: Callable[[str], dict[str, str]],
) -> None:
    environment = runner_environment("personal_finance")
    log_directory = Path(environment["APP_LOG_DIR"])
    log_directory.mkdir(mode=0o700)
    finance_log = log_directory / "personal_finance.log"
    finance_log.write_text("existing log\n", encoding="utf-8")
    finance_log.chmod(0o644)

    completed = _run_runner("personal_finance", environment)

    assert completed.returncode == 78
    assert "operational_file_permissions" in completed.stderr
    assert stat.S_IMODE(finance_log.stat().st_mode) == 0o644
    assert not Path(environment["RUNNER_TEST_CAPTURE"]).exists()


def test_finance_runner_does_not_require_configuration_values(
    runner_environment: Callable[[str], dict[str, str]],
) -> None:
    environment = runner_environment("personal_finance")
    for key in (
        "BOT_TOKEN",
        "CHAT_ID",
        "PERSONAL_FINANCE_CHAT_ID",
        "AI_PROVIDER",
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
    ):
        environment.pop(key, None)

    completed = _run_runner("personal_finance", environment)

    assert completed.returncode == 0
    assert Path(environment["RUNNER_TEST_CAPTURE"]).exists()


def test_runner_does_not_source_dotenv_as_shell_configuration(
    runner_environment: Callable[[str], dict[str, str]],
) -> None:
    environment = runner_environment("personal_finance")
    dotenv_path = Path(environment["APP_ROOT"]) / ".env"
    dotenv_path.write_text("RUNNER_TEST_EXIT=9\n", encoding="utf-8")

    completed = _run_runner("personal_finance", environment)

    assert completed.returncode == 0
    assert dotenv_path.read_text(encoding="utf-8") == "RUNNER_TEST_EXIT=9\n"


def test_sigterm_is_forwarded_and_lock_is_released(
    runner_environment: Callable[[str], dict[str, str]],
    tracked_processes: list[subprocess.Popen[str]],
) -> None:
    environment = runner_environment("personal_finance")
    environment["RUNNER_TEST_SLEEP"] = "20"
    environment["RUNNER_TEST_EXEC_SLEEP"] = "1"
    bash = shutil.which("bash")
    assert bash is not None
    runner = _start_tracked_process(
        tracked_processes,
        [bash, str(RUNNER_SCRIPTS["personal_finance"])],
        cwd=PROJECT_ROOT,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    capture_file = Path(environment["RUNNER_TEST_CAPTURE"])
    deadline = time.monotonic() + 3
    while not capture_file.exists() and time.monotonic() < deadline:
        time.sleep(0.02)

    assert capture_file.exists(), f"runner did not start; status={runner.poll()}"
    runner.send_signal(signal.SIGTERM)
    runner.communicate(timeout=5)

    assert runner.returncode == 143
    environment["RUNNER_TEST_SLEEP"] = ""
    retry = _run_runner("ai_news", environment)
    assert retry.returncode == 0


def test_child_descriptor_keeps_lock_after_runner_is_killed(
    runner_environment: Callable[[str], dict[str, str]],
    tracked_processes: list[subprocess.Popen[str]],
) -> None:
    environment = runner_environment("ai_news")
    environment["RUNNER_TEST_SLEEP"] = "0.7"
    environment["RUNNER_TEST_EXEC_SLEEP"] = "1"
    bash = shutil.which("bash")
    assert bash is not None
    runner = _start_tracked_process(
        tracked_processes,
        [bash, str(RUNNER_SCRIPTS["ai_news"])],
        cwd=PROJECT_ROOT,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        capture_file = Path(environment["RUNNER_TEST_CAPTURE"])
        deadline = time.monotonic() + 3
        while not capture_file.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert capture_file.exists(), f"runner did not start; status={runner.poll()}"

        runner.kill()
        runner.wait(timeout=5)
        while (
            time.monotonic() < deadline
            and len(capture_file.read_text().splitlines()) < 1
        ):
            time.sleep(0.02)
        environment["RUNNER_TEST_EXIT"] = "0"
        contending = _run_runner("personal_finance", environment)

        assert contending.returncode == 75
        time.sleep(0.75)
        after_child_exit = _run_runner("personal_finance", environment)
        assert after_child_exit.returncode == 0
    finally:
        # The runner leader is deliberately killed while its fake child keeps
        # the inherited lock descriptor open. Clean only this test-owned group.
        _terminate_process_tree(runner, include_descendants=True)


@pytest.mark.parametrize("application", ["ai_news", "personal_finance"])
@pytest.mark.parametrize("kind", ["valid", "malformed", "symlink", "broad"])
def test_writer_guard_blocks_both_runners_without_starting_application(
    runner_environment: Callable[[str], dict[str, str]],
    application: str,
    kind: str,
) -> None:
    environment = runner_environment(application)
    state = Path(environment["APP_STATE_DIR"])
    state.mkdir(mode=0o700)
    guard = state / "dependency-writer-inflight.json"
    if kind == "symlink":
        guard.symlink_to(state / "missing")
    else:
        guard.write_text(
            '{"schema_version":1,"release_sha":"'
            + "a" * 40
            + '","attempt":".dependency-attempt-test",'
            '"reason":"writer_termination_unconfirmed_if_abandoned"}'
            if kind == "valid"
            else "{"
        )
        guard.chmod(0o644 if kind == "broad" else 0o600)
    before = guard.lstat()
    completed = _run_runner(application, environment)
    assert completed.returncode == 78
    assert "category=dependency_recovery_required" in completed.stderr
    assert not Path(environment["RUNNER_TEST_CAPTURE"]).exists()
    assert guard.lstat().st_ino == before.st_ino
