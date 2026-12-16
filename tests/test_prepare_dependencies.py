"""Tests for scoped, release-specific dependency bootstrap."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
from collections.abc import Callable
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any

import pytest

from scripts import prepare_dependencies as deps
from scripts import prepare_release as release_module
from scripts.prepare_release import PreparationError, prepare_release
from tests.git_fixture import git, snapshot_repository

_LINUX = pytest.mark.skipif(
    sys.platform != "linux" or shutil.which("git") is None,
    reason="Release preparation requires Linux and Git",
)


@pytest.fixture
def candidate(tmp_path: Path) -> tuple[Path, Path, str]:
    repository = tmp_path / "source"
    repository.mkdir()
    git(repository, "init", "--quiet", "--template=")
    git(repository, "config", "user.name", "Synthetic Test")
    git(repository, "config", "user.email", "synthetic@example.invalid")
    (repository / "requirements.txt").write_text("synthetic-demo==1.0\n")
    (repository / "tracked.py").write_text("# synthetic source\n")
    git(repository, "add", "requirements.txt", "tracked.py")
    git(repository, "commit", "-qm", "fixture")
    root = tmp_path / "deploy"
    root.mkdir(mode=0o700)
    root.chmod(0o700)
    sha = git(repository, "rev-parse", "HEAD")
    prepare_release(root, repository, sha)
    return root, repository, sha


@pytest.fixture
def attempt(
    candidate: tuple[Path, Path, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[..., AbstractContextManager[deps.DependencyAttempt]]:
    root, repository, sha = candidate
    base = Path(getattr(sys, "_base_executable", sys.executable)).resolve()
    real_trust = deps._trusted_base

    def fixture_interpreter(path: str | os.PathLike[str]) -> tuple[Path, str]:
        try:
            return real_trust(path)
        except PreparationError as exc:
            # The hosted toolcache may violate the production ancestor policy.
            # Adapt only this fixture's real interpreter and its specific alias.
            selected = Path(path)
            if (
                exc.category != "base_python_path_untrusted"
                or selected not in {base, tmp_path / "python-link"}
                or selected.resolve(strict=True) != base
            ):
                raise
            with base.open("rb") as stream:
                return base, hashlib.file_digest(stream, "sha256").hexdigest()

    monkeypatch.setattr(deps, "_trusted_base", fixture_interpreter)

    def start(
        *,
        selected: Path = base,
        identity: str = sha,
        timeout: float = 120,
    ) -> AbstractContextManager[deps.DependencyAttempt]:
        return deps.dependency_preparation(
            root,
            repository,
            identity,
            selected,
            lock_wait_seconds=0,
            venv_timeout_seconds=timeout,
            allow_python314_for_tests=True,
        )

    return start


@pytest.mark.parametrize("version", [[3, 11, 9], [3, 14, 0], [3, True, 0]])
def test_production_version_policy_rejects_unsupported_versions(
    version: list[int],
) -> None:
    probe: dict[str, object] = {
        "version": version,
        "implementation": "cpython",
        "releaselevel": "final",
    }
    with pytest.raises(PreparationError, match="^base_python_unsupported$"):
        deps._base_version(probe, allow_python314_for_tests=False)


def test_relative_interpreter_is_rejected_without_searching_path() -> None:
    with pytest.raises(PreparationError, match="^base_python_path_invalid$"):
        deps._trusted_base("python")


def test_interpreter_parent_traversal_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(PreparationError, match="^base_python_path_invalid$"):
        deps._trusted_base(tmp_path / "directory" / ".." / "python")


def test_missing_interpreter_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(PreparationError, match="^base_python_unavailable$"):
        deps._trusted_base(tmp_path / "missing-python")


@pytest.mark.skipif(sys.platform != "linux", reason="POSIX interpreter trust policy")
@pytest.mark.parametrize(
    ("case", "category"),
    [
        ("trusted", None),
        ("alias", None),
        ("non-executable", "base_python_not_executable"),
        ("group-writable", "base_python_path_untrusted"),
        ("world-writable", "base_python_path_untrusted"),
        ("unsafe-parent", "base_python_path_untrusted"),
        ("untrusted-owner", "base_python_path_untrusted"),
    ],
)
def test_actual_interpreter_trust_validator_checks_path_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str, category: str | None
) -> None:
    parent = tmp_path.resolve() / "trusted-interpreter"
    parent.mkdir(mode=0o700)
    parent.chmod(0o700)
    executable = parent / "python"
    contents = b"synthetic executable, never invoked"
    executable.write_bytes(contents)
    executable.chmod(
        {"non-executable": 0o600, "group-writable": 0o720, "world-writable": 0o702}.get(
            case, 0o700
        )
    )
    selected = executable
    if case == "alias":
        selected = tmp_path / "interpreter-link"
        selected.symlink_to(executable)
    if case == "unsafe-parent":
        parent.chmod(0o720)

    # Normalize only ancestors outside the controlled fixture (e.g. /tmp).
    # The validator sees the real fixture's file type and permission bits.
    harness_ancestors = set(parent.parents)
    real_stat = Path.stat

    def fixture_stat(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        info = real_stat(path, follow_symlinks=follow_symlinks)
        if path in harness_ancestors:
            values = list(info)
            values[0] = info.st_mode & ~(stat.S_IWGRP | stat.S_IWOTH)
            values[4] = 0
            return os.stat_result(values)
        if path == executable and case == "untrusted-owner":
            values = list(info)
            values[4] = info.st_uid + 1
            return os.stat_result(values)
        return info

    with monkeypatch.context() as patch:
        patch.setattr(Path, "stat", fixture_stat)
        if category is not None:
            with pytest.raises(PreparationError, match=f"^{category}$"):
                deps._trusted_base(selected)
        else:
            assert deps._trusted_base(selected) == (
                executable,
                hashlib.sha256(contents).hexdigest(),
            )


def test_exact_interpreter_alias_requires_python_314() -> None:
    base_probe: dict[str, object] = {"filesystem_encoding": "utf-8"}
    assert "\U0001d70bthon" not in deps._interpreter_aliases((3, 12, 9), base_probe)


def test_exact_interpreter_alias_requires_utf8_filesystem_encoding() -> None:
    assert "\U0001d70bthon" not in deps._interpreter_aliases(
        (3, 14, 5), {"filesystem_encoding": "ascii"}
    )


@pytest.mark.parametrize("lookalike", ["\u03c0thon", "pithon"])
def test_interpreter_alias_lookalikes_remain_unapproved(lookalike: str) -> None:
    aliases = deps._interpreter_aliases((3, 14, 5), {"filesystem_encoding": "utf-8"})
    assert "\U0001d70bthon" in aliases
    assert lookalike not in aliases


def _environment_validation_fixture(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    version: tuple[int, int, int] = (3, 14, 5),
    encoding: str = "utf-8",
) -> tuple[Path, Path, str, dict[str, object], deps._WriterSupervisor]:
    base = Path(getattr(sys, "_base_executable", sys.executable)).resolve()
    digest = hashlib.sha256(base.read_bytes()).hexdigest()
    environment = tmp_path / "environment"
    environment.mkdir(mode=0o700)
    environment.chmod(0o700)
    bin_path = environment / "bin"
    bin_path.mkdir(mode=0o700)
    bin_path.chmod(0o700)
    (environment / "lib").mkdir(mode=0o700)
    config = environment / "pyvenv.cfg"
    config.write_text(
        f"home = {base.parent}\ninclude-system-site-packages = false\n",
        encoding="utf-8",
    )
    config.chmod(0o600)
    for name in ("python", "python3", f"python{version[0]}.{version[1]}"):
        (bin_path / name).symlink_to(base)
    base_probe: dict[str, object] = {
        "version": list(version),
        "implementation": "cpython",
        "releaselevel": "final",
        "prefix": str(base.parent),
        "base_prefix": str(base.parent),
        "abi": "synthetic-abi",
        "filesystem_encoding": encoding,
        "venv": True,
        "ensurepip": True,
    }
    environment_probe: dict[str, object] = {
        **base_probe,
        "prefix": str(environment),
        "base_prefix": str(base.parent),
        "purelib": str(environment / "lib" / "site-packages"),
        "platlib": str(environment / "lib" / "site-packages"),
        "pip": str(environment / "lib" / "site-packages" / "pip.py"),
    }
    monkeypatch.setattr(deps, "_probe", lambda *args: environment_probe)
    supervisor = deps._WriterSupervisor(tmp_path, base, deps._Interruption())
    monkeypatch.setattr(supervisor, "run", lambda *args, **kwargs: b"")
    return environment, base, digest, base_probe, supervisor


@pytest.mark.skipif(sys.platform != "linux", reason="POSIX venv symlink contract")
def test_exact_unicode_interpreter_alias_to_selected_base_is_allowed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    environment, base, digest, probe, supervisor = _environment_validation_fixture(
        tmp_path, monkeypatch
    )
    (environment / "bin" / "\U0001d70bthon").symlink_to(base)
    assert (
        deps._check_environment(
            environment, base, digest, probe, (3, 14, 5), supervisor
        )
        == environment / "bin" / "python"
    )


@pytest.mark.skipif(sys.platform != "linux", reason="POSIX venv symlink contract")
@pytest.mark.parametrize(
    "destination", ["external", "dangling", "loop", "bad-internal"]
)
def test_unicode_interpreter_alias_rejects_unapproved_destinations(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    destination: str,
) -> None:
    environment, base, digest, probe, supervisor = _environment_validation_fixture(
        tmp_path, monkeypatch
    )
    alias = environment / "bin" / "\U0001d70bthon"
    if destination == "external":
        target = tmp_path / "unrelated-python"
        target.write_bytes(b"unrelated executable")
        target.chmod(0o700)
        alias.symlink_to(target)
    elif destination == "dangling":
        alias.symlink_to(tmp_path / "missing-python")
    elif destination == "loop":
        alias.symlink_to(alias.name)
    else:
        internal = environment / "bin" / "python3.14"
        internal.unlink()
        internal.write_bytes(b"not the selected base interpreter")
        internal.chmod(0o700)
        alias.symlink_to(internal.name)
    with pytest.raises(PreparationError):
        deps._check_environment(
            environment, base, digest, probe, (3, 14, 5), supervisor
        )


@pytest.mark.skipif(
    sys.platform != "linux", reason="POSIX descriptor-relative operations"
)
@pytest.mark.parametrize(
    ("name", "old_mode", "expected_mode"),
    [
        ("activate", 0o777, 0o755),
        ("Activate.ps1", 0o777, 0o755),
        ("activate.fish", 0o777, 0o755),
        ("activate.csh", 0o777, 0o755),
    ],
)
def test_activation_normalization_removes_only_group_and_other_write(
    tmp_path: Path, name: str, old_mode: int, expected_mode: int
) -> None:
    environment = tmp_path / "environment"
    environment.mkdir(mode=0o700)
    environment.chmod(0o700)
    bin_path = environment / "bin"
    bin_path.mkdir(mode=0o700)
    bin_path.chmod(0o700)
    target = bin_path / name
    target.write_bytes(b"synthetic activation script")
    target.chmod(old_mode)
    created = environment.lstat()

    deps._normalize_activation_scripts(environment, created)

    mode = stat.S_IMODE(target.stat().st_mode)
    assert mode == expected_mode
    assert mode & 0o700 == old_mode & 0o700
    assert mode & 0o111 == old_mode & 0o111


@pytest.mark.skipif(
    sys.platform != "linux", reason="POSIX descriptor-relative operations"
)
def test_compliant_activation_script_is_not_chmodded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    environment = tmp_path / "environment"
    environment.mkdir(mode=0o700)
    environment.chmod(0o700)
    bin_path = environment / "bin"
    bin_path.mkdir(mode=0o700)
    target = bin_path / "activate"
    target.write_bytes(b"activation")
    target.chmod(0o755)
    created = environment.lstat()

    def unexpected_chmod(*args: object) -> None:
        pytest.fail("compliant file was unnecessarily chmodded")

    monkeypatch.setattr(os, "fchmod", unexpected_chmod, raising=False)
    deps._normalize_activation_scripts(environment, created)
    assert stat.S_IMODE(target.stat().st_mode) == 0o755


@pytest.mark.skipif(
    sys.platform != "linux", reason="POSIX descriptor-relative operations"
)
def test_activation_normalization_rejects_owner_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    environment = tmp_path / "environment"
    environment.mkdir(mode=0o700)
    environment.chmod(0o700)
    bin_path = environment / "bin"
    bin_path.mkdir(mode=0o700)
    target = bin_path / "activate"
    target.write_bytes(b"activation")
    target.chmod(0o777)
    created = environment.lstat()
    real_stat = os.stat

    def wrong_owner(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        info = real_stat(path, *args, **kwargs)
        if path == "activate" and kwargs.get("dir_fd") is not None:
            values = list(info)
            values[4] = info.st_uid + 1
            return os.stat_result(values)
        return info

    monkeypatch.setattr(os, "stat", wrong_owner)
    monkeypatch.setattr(os, "supports_dir_fd", {*os.supports_dir_fd, wrong_owner})
    monkeypatch.setattr(
        os,
        "supports_follow_symlinks",
        {*os.supports_follow_symlinks, wrong_owner},
    )
    with pytest.raises(PreparationError, match="^environment_path_unsafe$"):
        deps._normalize_activation_scripts(environment, created)


@pytest.mark.skipif(
    sys.platform != "linux", reason="POSIX descriptor-relative operations"
)
@pytest.mark.parametrize("entry_type", ["symlink", "fifo", "hardlink"])
def test_activation_normalization_rejects_unsafe_entries(
    tmp_path: Path, entry_type: str
) -> None:
    environment = tmp_path / "environment"
    environment.mkdir(mode=0o700)
    environment.chmod(0o700)
    bin_path = environment / "bin"
    bin_path.mkdir(mode=0o700)
    target = bin_path / "activate"
    outside = tmp_path / "outside"
    outside.write_bytes(b"outside")
    outside.chmod(0o700)
    if entry_type == "symlink":
        target.symlink_to(outside)
    elif entry_type == "fifo":
        getattr(os, "mkfifo")(target)
    else:
        os.link(outside, target)
        outside.chmod(0o777)
    created = environment.lstat()
    with pytest.raises(PreparationError, match="^environment_path_unsafe$"):
        deps._normalize_activation_scripts(environment, created)


@pytest.mark.skipif(sys.platform != "linux", reason="POSIX environment validation")
def test_unrelated_unsafe_environment_file_remains_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    environment, base, digest, probe, supervisor = _environment_validation_fixture(
        tmp_path, monkeypatch, version=(3, 12, 9)
    )
    unrelated = environment / "bin" / "unrelated"
    unrelated.write_bytes(b"not an activation script")
    unrelated.chmod(0o666)
    deps._normalize_activation_scripts(environment, environment.lstat())
    with pytest.raises(PreparationError, match="^environment_path_unsafe$"):
        deps._check_environment(
            environment, base, digest, probe, (3, 12, 9), supervisor
        )


@_LINUX
def test_activation_normalization_failure_cleans_only_attempt_environment(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, _, sha = candidate
    release = root / "releases" / sha
    metadata_before = (release / ".release.json").read_bytes()
    state = root / "shared" / "state"
    guard = state / release_module._WRITER_GUARD_NAME

    def fail_normalization(environment: Path, created: os.stat_result) -> None:
        raise PreparationError("environment_normalization_failed")

    monkeypatch.setattr(deps, "_normalize_activation_scripts", fail_normalization)
    with pytest.raises(PreparationError, match="^environment_normalization_failed$"):
        with attempt():
            pytest.fail("attempt yielded after normalization failed")
    assert not (release / ".venv").exists()
    assert not guard.exists()
    assert (release / ".release.json").read_bytes() == metadata_before


@_LINUX
def test_real_scoped_venv_is_created_at_final_path_and_removed(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, repository, sha = candidate
    release = root / "releases" / sha
    before = snapshot_repository(release)
    source_before = snapshot_repository(repository)
    alias = tmp_path / "python-link"
    alias.symlink_to(Path(getattr(sys, "_base_executable", sys.executable)).resolve())
    monkeypatch.setenv("PYTHONHOME", str(tmp_path / "invalid"))
    monkeypatch.setenv("PIP_INDEX_URL", "https://synthetic.invalid/")
    with attempt(selected=alias) as created:
        assert created.release == release
        assert created.environment == release / ".venv"
        assert created.python == release / ".venv" / "bin" / "python"
        assert created.base_python == alias.resolve()
        assert (
            "include-system-site-packages = false"
            in (created.environment / "pyvenv.cfg").read_text()
        )
        assert (release / ".release.json").read_bytes() == before[Path(".release.json")]
        with pytest.raises(PreparationError, match="^lock_contention$"):
            with attempt():
                pytest.fail("The shared lock was not retained during the attempt")
    assert not created.environment.exists()
    assert snapshot_repository(release) == before
    assert snapshot_repository(repository) == source_before


@_LINUX
@pytest.mark.parametrize(
    ("fault", "category"),
    [
        ("invalid-sha", "invalid_full_commit_sha"),
        ("metadata", "existing_release_metadata_invalid"),
        ("fingerprint", "existing_release_metadata_mismatch"),
        ("tracked", "candidate_source_mismatch"),
        ("extra", "candidate_source_mismatch"),
        ("current", "existing_release_is_active_or_previous"),
        ("previous", "existing_release_is_active_or_previous"),
        ("bad-pointer", "release_pointer_not_symlink"),
        ("config-link", "existing_release_symlink_unsupported"),
        ("env-file", "environment_already_exists"),
        ("env-link", "environment_already_exists"),
        ("env-directory", "environment_already_exists"),
        ("missing-base", "base_python_unavailable"),
    ],
)
def test_candidate_rejection_preserves_state(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    fault: str,
    category: str,
) -> None:
    root, _, sha = candidate
    release = root / "releases" / sha
    env = release / ".venv"
    metadata = release / ".release.json"
    options: dict[str, object] = {}
    if fault == "invalid-sha":
        options["identity"] = "not-a-sha"
    elif fault == "metadata":
        metadata.write_text("{")
    elif fault == "fingerprint":
        value = json.loads(metadata.read_text())
        value["dependency_manifest_sha256"] = "0" * 64
        metadata.write_text(json.dumps(value))
    elif fault == "tracked":
        (release / "tracked.py").write_text("changed")
    elif fault == "extra":
        extra = release / "extra"
        extra.write_text("unexpected")
        extra.chmod(0o600)
    elif fault in ("current", "previous"):
        (root / fault).symlink_to(release)
    elif fault == "bad-pointer":
        (root / "current").write_text("not a link")
    elif fault == "config-link":
        (release / ".env").symlink_to(release / "tracked.py")
    elif fault == "env-file":
        env.write_text("unknown")
    elif fault == "env-link":
        env.symlink_to(release / "tracked.py")
    elif fault == "env-directory":
        env.mkdir(mode=0o700)
    elif fault == "missing-base":
        options["selected"] = root / "missing-python"
    before = snapshot_repository(root)
    env_before = env.lstat() if env.exists() or env.is_symlink() else None
    with pytest.raises(PreparationError, match=f"^{category}$"):
        with attempt(**options):
            pytest.fail("Invalid candidate was yielded")
    assert snapshot_repository(root) == before
    if env_before is not None:
        assert env.lstat().st_ino == env_before.st_ino
    else:
        assert not env.exists() and not env.is_symlink()


@_LINUX
@pytest.mark.parametrize(
    ("fault", "category"),
    [
        ("creation", "venv_creation_failed"),
        ("probe-failure", "base_python_probe_failed"),
        ("probe-timeout", "base_python_probe_timeout"),
        ("timeout", "venv_creation_timeout"),
        ("interrupt", "venv_creation_interrupted"),
        ("missing-python", "environment_python_missing"),
        ("prefix", "environment_prefix_invalid"),
        ("pip", "environment_pip_missing"),
        ("post-source", "candidate_source_mismatch"),
        ("cleanup", "environment_cleanup_recovery_required"),
        ("unconfirmed-writers", "dependency_recovery_required"),
    ],
)
def test_bootstrap_failures_cleanup_only_owned_environment(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    category: str,
) -> None:
    root, _, sha = candidate
    release = root / "releases" / sha
    env_path = release / ".venv"
    before = snapshot_repository(release)
    real_run = deps._run
    scratch: Path | None = None

    def run(
        python: Path,
        args: tuple[str, ...],
        workspace: Path,
        timeout: float,
        stage: str,
        *,
        supervisor: deps._WriterSupervisor,
        capture: bool = False,
    ) -> bytes:
        nonlocal scratch
        if stage == "base_python_probe" and fault == "probe-failure":
            return real_run(
                python,
                ("-c", "raise SystemExit(1)"),
                workspace,
                timeout,
                stage,
                supervisor=supervisor,
            )
        if stage == "base_python_probe" and fault == "probe-timeout":
            return real_run(
                python,
                ("-c", "import time; time.sleep(20)"),
                workspace,
                0.01,
                stage,
                supervisor=supervisor,
            )
        if stage == "venv_creation":
            if fault == "creation":
                return real_run(
                    python,
                    ("-c", "raise SystemExit(1)"),
                    workspace,
                    timeout,
                    stage,
                    supervisor=supervisor,
                )
            if fault == "timeout":
                return real_run(
                    python,
                    ("-c", "import time; time.sleep(20)"),
                    workspace,
                    0.01,
                    stage,
                    supervisor=supervisor,
                )
            if fault == "interrupt":
                return real_run(
                    python,
                    ("-c", "import time; time.sleep(20)"),
                    workspace,
                    timeout,
                    stage,
                    supervisor=supervisor,
                )
            if fault == "unconfirmed-writers":
                scratch = workspace
                raise PreparationError(category)
            if fault == "missing-python":
                bin_path = env_path / "bin"
                bin_path.mkdir(mode=0o700)
                bin_path.chmod(0o700)
                (env_path / "pyvenv.cfg").write_text(
                    f"home = {python.parent}\ninclude-system-site-packages = false\n"
                )
                return b""
        output = real_run(
            python,
            args,
            workspace,
            timeout,
            stage,
            capture=capture,
            supervisor=supervisor,
        )
        if stage == "environment_python_probe" and fault in ("prefix", "pip"):
            observed = json.loads(output)
            observed["prefix" if fault == "prefix" else "pip"] = None
            return json.dumps(observed).encode()
        if stage == "venv_creation" and fault == "post-source":
            (release / "tracked.py").write_text("changed during creation")
        return output

    monkeypatch.setattr(deps, "_run", run)
    with monkeypatch.context() as patch:
        if fault == "interrupt":
            original_wait = subprocess.Popen.wait

            def interrupt_wait(
                process: subprocess.Popen[bytes],
                timeout: float | None = None,
            ) -> int:
                if "time.sleep(20)" in str(process.args) and timeout is not None:
                    raise KeyboardInterrupt
                return original_wait(process, timeout)

            patch.setattr(subprocess.Popen, "wait", interrupt_wait)
        if fault == "cleanup":
            real_rmtree = shutil.rmtree

            def fail_owned_cleanup(path: Any, *args: Any, **kwargs: Any) -> None:
                if path == env_path:
                    raise PermissionError("synthetic diagnostic")
                real_rmtree(path, *args, **kwargs)

            setattr(
                fail_owned_cleanup,
                "avoids_symlink_attacks",
                real_rmtree.avoids_symlink_attacks,
            )

            patch.setattr(shutil, "rmtree", fail_owned_cleanup)
        with pytest.raises(PreparationError, match=f"^{category}$") as error:
            with attempt():
                assert fault == "cleanup"
        assert str(root) not in str(error.value)
    if fault in ("cleanup", "unconfirmed-writers"):
        assert env_path.is_dir()
        blocked = (
            "dependency_recovery_required"
            if fault == "unconfirmed-writers"
            else "environment_already_exists"
        )
        with pytest.raises(PreparationError, match=f"^{blocked}$"):
            with attempt():
                pytest.fail("Incomplete environment was accepted")
        shutil.rmtree(env_path)
        if scratch is not None:
            shutil.rmtree(scratch)
    assert not env_path.exists()
    assert (release / ".release.json").read_bytes() == before[Path(".release.json")]
    if fault != "post-source":
        assert snapshot_repository(release) == before
    else:
        assert (release / "tracked.py").read_text() == "changed during creation"


@_LINUX
def test_live_writer_recovery_guard_blocks_after_lock_unwinds(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, repository, sha = candidate
    state = root / "shared" / "state"
    guard = state / "dependency-writer-inflight.json"
    release = root / "releases" / sha
    metadata = (release / ".release.json").read_bytes()
    writer: subprocess.Popen[bytes] | None = None

    def fail_escalation(process: subprocess.Popen[bytes]) -> None:
        nonlocal writer
        writer = process
        assert process.poll() is None
        contender = subprocess.run(
            ["flock", "-n", str(state / "operations.lock"), "true"],
            timeout=3,
            check=False,
            capture_output=True,
        )
        assert contender.returncode == 1
        raise PermissionError("synthetic failure to signal")

    try:
        with pytest.raises(PreparationError, match="^dependency_recovery_required$"):
            with attempt() as prepared:
                supervisor = prepared._supervisor
                monkeypatch.setattr(deps, "_stop_process", fail_escalation)
                # Catch the operation error deliberately. Exit must still fail closed.
                with pytest.raises(
                    PreparationError, match="^dependency_recovery_required$"
                ):
                    supervisor.run(
                        prepared.python,
                        ("-c", "import time; time.sleep(20)"),
                        0.2,
                        "synthetic_writer",
                    )
        assert writer is not None and writer.poll() is None
        released = subprocess.run(
            ["flock", "-n", str(state / "operations.lock"), "true"],
            timeout=3,
            check=False,
            capture_output=True,
        )
        assert released.returncode == 0
        assert json.loads(guard.read_bytes())["release_sha"] == sha
        assert guard.stat().st_mode & 0o777 == 0o600
        assert (release / ".venv").is_dir()
        assert supervisor.workspace.is_dir()
        with pytest.raises(PreparationError, match="^dependency_recovery_required$"):
            with attempt():
                pytest.fail("The guard did not block dependency preparation")
        with pytest.raises(PreparationError, match="^dependency_recovery_required$"):
            prepare_release(root, repository, sha, lock_wait_seconds=0)
        assert guard.is_file()
        assert (release / ".release.json").read_bytes() == metadata
    finally:
        if writer is not None:
            writer.kill()
            writer.wait(timeout=5)


@_LINUX
@pytest.mark.parametrize("kind", ["malformed", "symlink", "broad", "directory"])
def test_existing_unsafe_guard_refuses_both_preparation_entrypoints(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    kind: str,
) -> None:
    root, repository, sha = candidate
    guard = root / "shared/state/dependency-writer-inflight.json"
    if kind == "symlink":
        guard.symlink_to(root / "missing")
    elif kind == "directory":
        guard.mkdir()
    else:
        guard.write_text("incomplete")
        guard.chmod(0o644 if kind == "broad" else 0o600)
    before = guard.lstat()
    with pytest.raises(PreparationError, match="^dependency_recovery_required$"):
        with attempt():
            pytest.fail("Unsafe guard was accepted")
    with pytest.raises(PreparationError, match="^dependency_recovery_required$"):
        prepare_release(root, repository, sha, lock_wait_seconds=0)
    assert guard.lstat().st_ino == before.st_ino
    assert not (root / "releases" / sha / ".venv").exists()


@_LINUX
@pytest.mark.parametrize("failure", ["create", "fsync"])
def test_guard_publication_failure_does_not_spawn(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
) -> None:
    root, _, sha = candidate
    guard = root / "shared/state/dependency-writer-inflight.json"

    def fail_sync(fd: int) -> None:
        raise OSError("synthetic sync failure")

    with monkeypatch.context() as patch:
        if failure == "fsync":
            patch.setattr(os, "fsync", fail_sync)
        else:
            original_open = os.open

            def fail_open(
                path: Any,
                flags: int,
                mode: int = 0o777,
                *,
                dir_fd: int | None = None,
            ) -> int:
                guard_create_flags = os.O_CREAT | os.O_EXCL
                if (
                    path == guard
                    and flags & guard_create_flags == guard_create_flags
                    and dir_fd is None
                ):
                    raise PermissionError("synthetic guard permission failure")
                return original_open(path, flags, mode, dir_fd=dir_fd)

            patch.setattr(os, "open", fail_open)
        patch.setattr(
            deps, "_run", lambda *args, **kwargs: pytest.fail("Writer started")
        )
        with pytest.raises(PreparationError, match="^dependency_guard_arm_failed$"):
            with attempt():
                pytest.fail("Incomplete guard was accepted")
    assert guard.is_file() == (failure == "fsync")
    assert not (root / "releases" / sha / ".venv").exists()
    if failure == "fsync":
        with pytest.raises(PreparationError, match="^dependency_recovery_required$"):
            with attempt():
                pytest.fail("Incomplete guard was automatically cleared")


@_LINUX
@pytest.mark.parametrize("error", [RuntimeError, KeyboardInterrupt, SystemExit])
def test_caller_unwind_revokes_scope_and_releases_lock(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    error: type[BaseException],
) -> None:
    root, _, sha = candidate
    with pytest.raises(error):
        with attempt() as prepared:
            raise error()
    assert not prepared.environment.exists()
    assert not (root / "shared/state/dependency-writer-inflight.json").exists()
    with pytest.raises(PreparationError, match="^dependency_supervision_unavailable$"):
        prepared._supervisor.run(prepared.python, ("-c", "pass"), 1, "stale")
    result = subprocess.run(
        ["flock", "-n", str(root / "shared/state/operations.lock"), "true"],
        timeout=3,
        check=False,
        capture_output=True,
    )
    assert result.returncode == 0
    assert (
        json.loads((root / "releases" / sha / ".release.json").read_bytes())[
            "schema_version"
        ]
        == 1
    )


@_LINUX
@pytest.mark.parametrize(
    "boundary",
    ["launch", "registered", "wait", "inspection", "termination", "teardown"],
)
def test_signals_are_deferred_until_supervised_cleanup(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
    boundary: str,
) -> None:
    import signal

    root, _, sha = candidate
    original_handler = signal.getsignal(signal.SIGTERM)
    fire = False
    with monkeypatch.context() as patch:
        if boundary in ("launch", "registered"):
            popen = subprocess.Popen

            def launch(*args: Any, **kwargs: Any) -> subprocess.Popen[bytes]:
                if fire and boundary == "launch":
                    signal.raise_signal(signal.SIGTERM)
                child: subprocess.Popen[bytes] = popen(*args, **kwargs)
                if fire and boundary == "registered":
                    signal.raise_signal(signal.SIGTERM)
                return child

            patch.setattr(subprocess, "Popen", launch)
        elif boundary == "wait":
            original_wait = subprocess.Popen.wait

            def wait(
                child: subprocess.Popen[bytes], timeout: float | None = None
            ) -> int:
                if fire:
                    signal.raise_signal(signal.SIGTERM)
                return original_wait(child, timeout)

            patch.setattr(subprocess.Popen, "wait", wait)
        elif boundary == "inspection":
            group_alive = deps._group_alive

            def inspect(group: int) -> bool:
                if fire:
                    signal.raise_signal(signal.SIGTERM)
                return group_alive(group)

            patch.setattr(deps, "_group_alive", inspect)
        elif boundary == "termination":
            stop = deps._stop_process

            def terminate(child: subprocess.Popen[bytes]) -> None:
                signal.raise_signal(signal.SIGTERM)
                stop(child)

            patch.setattr(deps, "_stop_process", terminate)
        else:
            cleanup = deps._cleanup_environment

            def clean(
                root: Path,
                releases: Path,
                release: Path,
                env: Path,
                created: os.stat_result,
            ) -> None:
                signal.raise_signal(signal.SIGTERM)
                cleanup(root, releases, release, env, created)

            patch.setattr(deps, "_cleanup_environment", clean)
        expected = {
            "termination": "synthetic_timeout",
            "teardown": "dependency_attempt_interrupted",
        }.get(boundary, "synthetic_interrupted")
        with pytest.raises(PreparationError, match=f"^{expected}$"):
            with attempt() as prepared:
                fire = True
                if boundary != "teardown":
                    code = (
                        "pass"
                        if boundary == "inspection"
                        else "import time; time.sleep(2)"
                    )
                    prepared._supervisor.run(
                        prepared.python, ("-c", code), 0.2, "synthetic"
                    )
    assert signal.getsignal(signal.SIGTERM) == original_handler
    assert not (root / "shared/state/dependency-writer-inflight.json").exists()
    assert not (root / "releases" / sha / ".venv").exists()


@_LINUX
def test_parent_exit_and_term_resistant_descendant_are_reaped(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import ctypes
    import signal
    import time

    root, _, _ = candidate
    ready = tmp_path / "descendant.pid"
    # Adopt the synthetic orphan so the test does not depend on CI's PID 1.
    libc = ctypes.CDLL(None, use_errno=True)
    prior = ctypes.c_int()
    assert libc.prctl(37, ctypes.byref(prior), 0, 0, 0) == 0
    assert libc.prctl(36, 1, 0, 0, 0) == 0
    waitpid = getattr(os, "waitpid")
    killpg = getattr(os, "killpg")
    nonblocking = getattr(os, "WNOHANG")
    real_group_alive = deps._group_alive
    signals: list[int] = []
    reaped: list[int] = []

    def inspect(group: int) -> bool:
        if ready.exists() and not reaped:
            pid = int(ready.read_text())
            try:
                child, _ = waitpid(pid, nonblocking)
            except ChildProcessError:
                pass
            else:
                if child:
                    reaped.append(child)
        return real_group_alive(group)

    def send(group: int, signum: int) -> None:
        if signum:
            signals.append(signum)
        killpg(group, signum)

    code = """
import os, signal, sys, time
from pathlib import Path
ready = Path(sys.argv[1])
if os.fork() == 0:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    tmp = ready.with_suffix('.tmp')
    tmp.write_text(str(os.getpid()))
    tmp.replace(ready)
    time.sleep(20)
    os._exit(0)
deadline = time.monotonic() + 4
while not ready.exists():
    if time.monotonic() > deadline:
        os._exit(2)
    time.sleep(0.01)
os._exit(0)
"""
    try:
        with attempt() as prepared:
            monkeypatch.setattr(deps, "_group_alive", inspect)
            monkeypatch.setattr(os, "killpg", send)
            with pytest.raises(
                PreparationError, match="^synthetic_unexpected_descendants$"
            ):
                prepared._supervisor.run(
                    prepared.python, ("-c", code, str(ready)), 5, "synthetic"
                )
            assert prepared.environment.is_dir()
            assert signal.SIGTERM in signals
            assert getattr(signal, "SIGKILL") in signals
            assert reaped == [int(ready.read_text())]
        assert not prepared.environment.exists()
        assert not (root / "shared/state/dependency-writer-inflight.json").exists()
    finally:
        try:
            if ready.exists() and not reaped:
                pid = int(ready.read_text())
                try:
                    os.kill(pid, getattr(signal, "SIGKILL"))
                except ProcessLookupError:
                    pass
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    try:
                        if waitpid(pid, nonblocking)[0]:
                            break
                    except ChildProcessError:
                        break
                    time.sleep(0.025)
        finally:
            assert libc.prctl(36, prior.value, 0, 0, 0) == 0


def test_deferred_interrupt_restores_original_handlers() -> None:
    import signal

    handlers = {
        signum: signal.getsignal(signum) for signum in (signal.SIGINT, signal.SIGTERM)
    }
    with pytest.raises(PreparationError, match="^dependency_attempt_interrupted$"):
        with deps._attempt_signals() as interruption:
            signal.raise_signal(signal.SIGINT)
            assert interruption.pending
    assert all(
        signal.getsignal(signum) == handler for signum, handler in handlers.items()
    )


def test_worker_thread_cannot_install_supervision_signal_handlers() -> None:
    from concurrent.futures import ThreadPoolExecutor

    def invoke() -> str:
        with pytest.raises(PreparationError) as failure:
            with deps._attempt_signals():
                pytest.fail("Worker thread accepted")
        return failure.value.category

    with ThreadPoolExecutor(max_workers=1) as executor:
        assert (
            executor.submit(invoke).result(timeout=2)
            == "dependency_main_thread_required"
        )


def test_runtime_manifest_parser_accepts_exact_runtime_pins() -> None:
    content = Path("requirements.txt").read_bytes()
    requirements = deps._parse_runtime_manifest(content)
    assert requirements == (
        "requests==2.34.2",
        "feedparser==6.0.12",
        "python-dotenv==1.2.2",
        "openai==2.44.0",
        "google-genai==2.10.0",
        "tzdata==2026.3",
        "matplotlib==3.11.2",
    )


@pytest.mark.parametrize(
    "line",
    [
        b"--index-url https://index.invalid/simple/\n",
        b"--extra-index-url https://index.invalid/simple/\n",
        b"--trusted-host index.invalid\n",
        b"--find-links ./wheels\n",
        b"-r nested.txt\n",
        b"-c constraints.txt\n",
        b"-e ./package\n",
        b"demo @ https://example.invalid/demo.whl\n",
        b"./demo.whl\n",
        b"git+https://example.invalid/demo.git\n",
        b"demo==1.0; python_version > '3.0'\n",
        b"demo[extra]==1.0\n",
        b"demo==${VERSION}\n",
        b"# comment\n",
        b"\n",
    ],
)
def test_runtime_manifest_parser_rejects_unsupported_forms(line: bytes) -> None:
    with pytest.raises(PreparationError, match="^runtime_manifest_unsupported$"):
        deps._parse_runtime_manifest(line)


@pytest.mark.parametrize("content", [b"", b"demo==1.0", b"demo==1.0\ndemo==2.0\n"])
def test_runtime_manifest_parser_rejects_empty_unterminated_or_duplicate_pins(
    content: bytes,
) -> None:
    with pytest.raises(PreparationError):
        deps._parse_runtime_manifest(content)


def test_installer_argument_vector_is_fixed_and_offline(tmp_path: Path) -> None:
    manifest = tmp_path / "runtime-requirements.txt"
    wheelhouse = tmp_path / "test-only-wheelhouse"
    assert deps._installer_arguments(manifest, wheelhouse) == (
        "-m",
        "pip",
        "--isolated",
        "install",
        "--disable-pip-version-check",
        "--no-input",
        "--require-virtualenv",
        "--no-cache-dir",
        "--retries",
        "0",
        "--timeout",
        "30",
        "--no-index",
        "--only-binary=:all:",
        "--find-links",
        str(wheelhouse),
        "--requirement",
        str(manifest),
    )
    arguments = deps._installer_arguments(manifest, wheelhouse)
    assert "--extra-index-url" not in arguments
    assert "--trusted-host" not in arguments
    assert "--require-hashes" not in arguments
    assert all("requirements-dev" not in argument for argument in arguments)


def test_installer_fails_closed_without_approved_offline_artifacts() -> None:
    with pytest.raises(
        PreparationError, match="^dependency_offline_artifacts_unavailable$"
    ):
        deps._approved_offline_wheelhouse(None)  # type: ignore[arg-type]


@_LINUX
def test_installer_sanitizes_supervised_child_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    workspace = tmp_path / "attempt"
    workspace.mkdir(mode=0o700)
    workspace.chmod(0o700)
    monkeypatch.setenv("PIP_INDEX_URL", "https://credential.invalid/simple")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    monkeypatch.setenv("HTTPS_PROXY", "https://credential.invalid")
    supervisor = deps._WriterSupervisor(
        workspace, Path(sys.executable).resolve(), deps._Interruption()
    )
    supervisor.environment_python = Path(sys.executable).resolve()
    payload = supervisor.run(
        supervisor.environment_python,
        (
            "-c",
            "import json,os; print(json.dumps({k:os.environ.get(k) for k in "
            "('HOME','TMPDIR','PATH','LC_ALL','PIP_CONFIG_FILE','PIP_NO_INDEX',"
            "'PIP_NO_INPUT','PIP_DISABLE_PIP_VERSION_CHECK','PIP_INDEX_URL',"
            "'PYTHONPATH','HTTPS_PROXY')}))",
        ),
        10,
        "synthetic_environment",
        capture=True,
    )
    observed = json.loads(payload)
    assert observed == {
        "HOME": str(workspace),
        "TMPDIR": str(workspace),
        "PATH": os.defpath,
        "LC_ALL": "C",
        "PIP_CONFIG_FILE": os.devnull,
        "PIP_NO_INDEX": "1",
        "PIP_NO_INPUT": "1",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
        "PIP_INDEX_URL": None,
        "PYTHONPATH": None,
        "HTTPS_PROXY": None,
    }


def _enable_synthetic_installer(
    prepared: deps.DependencyAttempt,
    monkeypatch: pytest.MonkeyPatch,
    *,
    failure: PreparationError | None = None,
) -> list[tuple[Path, tuple[str, ...], float, bool]]:
    """Replace only artifact approval and the installer stage in this fixture."""
    wheelhouse = prepared._supervisor.workspace / "test-only-wheelhouse"
    wheelhouse.mkdir(mode=0o700)
    wheelhouse.chmod(0o700)
    monkeypatch.setattr(
        deps, "_approved_offline_wheelhouse", lambda attempt: wheelhouse
    )
    observed: list[tuple[Path, tuple[str, ...], float, bool]] = []
    real_run = deps._run

    def synthetic_run(
        python: Path,
        args: tuple[str, ...],
        workspace: Path,
        timeout: float,
        stage: str,
        *,
        supervisor: deps._WriterSupervisor,
        capture: bool = False,
    ) -> bytes:
        if stage == "dependency_installation":
            observed.append((python, args, timeout, capture))
            if failure is not None:
                raise failure
            return b""
        return real_run(
            python,
            args,
            workspace,
            timeout,
            stage,
            supervisor=supervisor,
            capture=capture,
        )

    monkeypatch.setattr(deps, "_run", synthetic_run)
    return observed


@_LINUX
def test_installer_uses_live_candidate_interpreter_and_fixed_offline_policy(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, _, sha = candidate
    release = root / "releases" / sha
    metadata_before = (release / ".release.json").read_bytes()
    observed: list[tuple[Path, tuple[str, ...], float, bool]] = []
    with attempt() as prepared:
        observed = _enable_synthetic_installer(prepared, monkeypatch)
        deps._install_runtime_dependencies(prepared)
        assert prepared._supervisor.installation_state == "succeeded"
        assert (release / ".release.json").read_bytes() == metadata_before
        assert (root / "current").is_symlink() is False
        assert (root / "previous").is_symlink() is False
        assert (root / "shared/state/dependency-writer-inflight.json").is_file()
        snapshot = prepared._supervisor.workspace / "runtime-requirements.txt"
        assert snapshot.read_bytes() == b"synthetic-demo==1.0\n"
        assert stat.S_IMODE(snapshot.stat().st_mode) == 0o600
    assert len(observed) == 1
    python, args, timeout, capture = observed[0]
    assert python == prepared.python
    assert timeout == deps._INSTALL_TIMEOUT_SECONDS == 600
    assert not capture
    assert args[:4] == ("-m", "pip", "--isolated", "install")
    assert "--no-index" in args
    assert "--only-binary=:all:" in args
    assert "--requirement" in args
    assert "--find-links" in args
    assert all("requirements-dev" not in value for value in args)
    assert prepared._supervisor.installation_state == "succeeded"
    assert not prepared.environment.exists()


@_LINUX
def test_installer_without_offline_artifacts_fails_before_launch_and_is_one_shot(
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with attempt() as prepared:
        launched: list[str] = []
        real_run = deps._run

        def observe_run(*args: Any, **kwargs: Any) -> bytes:
            launched.append(args[4])
            return real_run(*args, **kwargs)

        monkeypatch.setattr(deps, "_run", observe_run)
        with pytest.raises(
            PreparationError,
            match="^dependency_offline_artifacts_unavailable$",
        ):
            deps._install_runtime_dependencies(prepared)
        assert "dependency_installation" not in launched
        assert prepared._supervisor.installation_state == "failed"
        with pytest.raises(
            PreparationError, match="^dependency_installation_already_attempted$"
        ):
            deps._install_runtime_dependencies(prepared)


@_LINUX
def test_installer_rejects_changed_manifest_before_launch(
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with attempt() as prepared:
        manifest = prepared.release / "requirements.txt"
        original = manifest.read_bytes()
        manifest.write_bytes(b"different==9.9\n")
        monkeypatch.setattr(
            prepared._supervisor,
            "run",
            lambda *args, **kwargs: pytest.fail("Installer launched"),
        )
        try:
            with pytest.raises(PreparationError, match="^runtime_manifest_changed$"):
                deps._install_runtime_dependencies(prepared)
            assert prepared._supervisor.installation_state == "failed"
        finally:
            manifest.write_bytes(original)


@_LINUX
@pytest.mark.parametrize("kind", ["symlink", "directory", "fifo"])
def test_installer_rejects_nonregular_manifest_entry_before_launch(
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    kind: str,
) -> None:
    with attempt() as prepared:
        manifest = prepared.release / "requirements.txt"
        original = manifest.read_bytes()
        manifest.unlink()
        if kind == "symlink":
            manifest.symlink_to(tmp_path / "external-requirements.txt")
        elif kind == "directory":
            manifest.mkdir(mode=0o700)
        else:
            mkfifo = getattr(os, "mkfifo", None)
            assert callable(mkfifo)
            mkfifo(manifest)
        monkeypatch.setattr(
            prepared._supervisor,
            "run",
            lambda *args, **kwargs: pytest.fail("Installer launched"),
        )
        try:
            with pytest.raises(PreparationError):
                deps._install_runtime_dependencies(prepared)
            assert prepared._supervisor.installation_state == "failed"
        finally:
            if manifest.is_dir() and not manifest.is_symlink():
                manifest.rmdir()
            else:
                manifest.unlink()
            manifest.write_bytes(original)
            manifest.chmod(0o600)


@_LINUX
def test_installer_rejects_forged_interpreter_and_closed_attempt(
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from dataclasses import replace

    with attempt() as prepared:
        observed = _enable_synthetic_installer(prepared, monkeypatch)
        forged = replace(prepared, python=tmp_path / "other-python")
        with pytest.raises(PreparationError, match="^dependency_attempt_invalid$"):
            deps._install_runtime_dependencies(forged)
        assert not observed
        assert prepared._supervisor.installation_state == "failed"
    with pytest.raises(
        PreparationError, match="^dependency_installation_already_attempted$"
    ):
        deps._install_runtime_dependencies(prepared)


@_LINUX
def test_installer_rejects_fresh_attempt_after_context_closes(
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
) -> None:
    with attempt() as prepared:
        assert prepared._supervisor.installation_state == "not_started"
    with pytest.raises(PreparationError, match="^dependency_attempt_invalid$"):
        deps._install_runtime_dependencies(prepared)
    assert prepared._supervisor.installation_state == "failed"


@_LINUX
def test_installer_rejects_missing_writer_guard_before_launch(
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with attempt() as prepared:
        guard = (
            prepared._supervisor.workspace.parent / release_module._WRITER_GUARD_NAME
        )
        info = guard.stat()
        guard.chmod(0o644)
        monkeypatch.setattr(
            prepared._supervisor,
            "run",
            lambda *args, **kwargs: pytest.fail("Installer launched"),
        )
        with pytest.raises(PreparationError, match="^dependency_attempt_invalid$"):
            deps._install_runtime_dependencies(prepared)
        assert prepared._supervisor.installation_state == "failed"
        guard.chmod(stat.S_IMODE(info.st_mode))


@_LINUX
def test_installer_rejects_reentrant_invocation(
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with attempt() as prepared:
        wheelhouse = prepared._supervisor.workspace / "test-only-wheelhouse"
        wheelhouse.mkdir(mode=0o700)
        wheelhouse.chmod(0o700)
        observed: list[tuple[Path, tuple[str, ...], float, bool]] = []

        def resolve(active: deps.DependencyAttempt) -> Path:
            with pytest.raises(
                PreparationError, match="^dependency_installation_in_progress$"
            ):
                deps._install_runtime_dependencies(active)
            return wheelhouse

        monkeypatch.setattr(deps, "_approved_offline_wheelhouse", resolve)
        real_run = deps._run

        def synthetic_run(
            python: Path,
            args: tuple[str, ...],
            workspace: Path,
            timeout: float,
            stage: str,
            *,
            supervisor: deps._WriterSupervisor,
            capture: bool = False,
        ) -> bytes:
            if stage == "dependency_installation":
                observed.append((python, args, timeout, capture))
                return b""
            return real_run(
                python,
                args,
                workspace,
                timeout,
                stage,
                supervisor=supervisor,
                capture=capture,
            )

        monkeypatch.setattr(deps, "_run", synthetic_run)
        deps._install_runtime_dependencies(prepared)
        assert len(observed) == 1
        assert prepared._supervisor.installation_state == "succeeded"


@_LINUX
def test_installer_rejects_concurrent_invocation(
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    with attempt() as prepared:
        wheelhouse = prepared._supervisor.workspace / "test-only-wheelhouse"
        wheelhouse.mkdir(mode=0o700)
        wheelhouse.chmod(0o700)
        worker_categories: list[str] = []

        def resolve(active: deps.DependencyAttempt) -> Path:
            def invoke() -> str:
                with pytest.raises(PreparationError) as failure:
                    deps._install_runtime_dependencies(active)
                return failure.value.category

            with ThreadPoolExecutor(max_workers=1) as executor:
                worker_categories.append(executor.submit(invoke).result(timeout=2))
            return wheelhouse

        monkeypatch.setattr(deps, "_approved_offline_wheelhouse", resolve)
        real_run = deps._run

        def synthetic_run(
            python: Path,
            args: tuple[str, ...],
            workspace: Path,
            timeout: float,
            stage: str,
            *,
            supervisor: deps._WriterSupervisor,
            capture: bool = False,
        ) -> bytes:
            if stage == "dependency_installation":
                return b""
            return real_run(
                python,
                args,
                workspace,
                timeout,
                stage,
                supervisor=supervisor,
                capture=capture,
            )

        monkeypatch.setattr(deps, "_run", synthetic_run)
        deps._install_runtime_dependencies(prepared)
        assert worker_categories == ["dependency_installation_in_progress"]
        assert prepared._supervisor.installation_state == "succeeded"


@_LINUX
def test_installer_post_validation_failure_fails_the_attempt(
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with attempt() as prepared:
        _enable_synthetic_installer(prepared, monkeypatch)

        def reject_environment(*args: Any, **kwargs: Any) -> Path:
            raise PreparationError("environment_path_unsafe")

        monkeypatch.setattr(deps, "_check_environment", reject_environment)
        with pytest.raises(PreparationError, match="^environment_path_unsafe$"):
            deps._install_runtime_dependencies(prepared)
        assert prepared._supervisor.installation_state == "failed"


@_LINUX
def test_uncertain_installer_termination_retains_guard_and_attempt_artifacts(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, _, sha = candidate
    release = root / "releases" / sha
    guard = root / "shared/state/dependency-writer-inflight.json"
    environment = release / ".venv"
    workspace: Path | None = None
    with pytest.raises(PreparationError, match="^dependency_recovery_required$"):
        with attempt() as prepared:
            workspace = prepared._supervisor.workspace
            _enable_synthetic_installer(
                prepared,
                monkeypatch,
                failure=PreparationError("dependency_recovery_required"),
            )
            deps._install_runtime_dependencies(prepared)
    assert environment.is_dir()
    assert guard.is_file()
    assert workspace is not None and workspace.is_dir()
    shutil.rmtree(environment)
    guard.unlink()
    shutil.rmtree(workspace)


@_LINUX
@pytest.mark.parametrize(
    ("category", "expected"),
    [
        ("dependency_installation_failed", "dependency_installation_failed"),
        ("dependency_installation_timeout", "dependency_installation_timeout"),
        ("dependency_installation_interrupted", "dependency_installation_interrupted"),
    ],
)
def test_installer_failure_categories_are_preserved_and_not_retried(
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
    category: str,
    expected: str,
) -> None:
    with attempt() as prepared:
        _enable_synthetic_installer(
            prepared,
            monkeypatch,
            failure=PreparationError(category),
        )
        with pytest.raises(PreparationError, match=f"^{expected}$"):
            deps._install_runtime_dependencies(prepared)
        assert prepared._supervisor.installation_state == "failed"
        with pytest.raises(
            PreparationError, match="^dependency_installation_already_attempted$"
        ):
            deps._install_runtime_dependencies(prepared)


@_LINUX
def test_installer_rejects_materialized_manifest_replacement_before_launch(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root, _, sha = candidate
    release = root / "releases" / sha
    manifest = release / "requirements.txt"
    metadata = (release / ".release.json").read_bytes()
    original = manifest.read_bytes()
    original_identity = (manifest.stat().st_dev, manifest.stat().st_ino)
    calls = 0
    safe_read = deps._safe_read_candidate_manifest

    def replace_after_first_read(active: deps.DependencyAttempt) -> bytes:
        nonlocal calls
        content = safe_read(active)
        calls += 1
        if calls == 1:
            replacement = release / ".requirements-replacement"
            replacement.write_bytes(b"synthetic-demo==9.9\n")
            replacement.chmod(0o600)
            os.replace(replacement, manifest)
        return content

    with attempt() as prepared:
        guard = prepared._supervisor.workspace.parent / (
            release_module._WRITER_GUARD_NAME
        )
        monkeypatch.setattr(
            deps, "_safe_read_candidate_manifest", replace_after_first_read
        )
        monkeypatch.setattr(
            prepared._supervisor,
            "run",
            lambda *args, **kwargs: pytest.fail("Installer stage launched"),
        )
        try:
            with pytest.raises(PreparationError, match="^candidate_source_mismatch$"):
                deps._install_runtime_dependencies(prepared)
            assert prepared._supervisor.installation_state == "failed"
            assert calls == 1
            assert guard.is_file()
            assert (release / ".release.json").read_bytes() == metadata
            assert (manifest.stat().st_dev, manifest.stat().st_ino) != original_identity
            with pytest.raises(
                PreparationError, match="^dependency_installation_already_attempted$"
            ):
                deps._install_runtime_dependencies(prepared)
        finally:
            manifest.write_bytes(original)
            manifest.chmod(0o600)
    assert not (root / "shared/state/dependency-writer-inflight.json").exists()
    assert (release / ".release.json").read_bytes() == metadata


@_LINUX
def test_installer_rejects_hard_linked_manifest_without_side_effects(
    candidate: tuple[Path, Path, str],
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    root, _, sha = candidate
    release = root / "releases" / sha
    manifest = release / "requirements.txt"
    metadata = (release / ".release.json").read_bytes()
    linked = tmp_path / "requirements-link"
    original = manifest.read_bytes()
    os.link(manifest, linked)
    try:
        with attempt() as prepared:
            guard = prepared._supervisor.workspace.parent / (
                release_module._WRITER_GUARD_NAME
            )
            monkeypatch.setattr(
                prepared._supervisor,
                "run",
                lambda *args, **kwargs: pytest.fail("Installer stage launched"),
            )
            with pytest.raises(PreparationError, match="^runtime_manifest_invalid$"):
                deps._install_runtime_dependencies(prepared)
            assert prepared._supervisor.installation_state == "failed"
            assert guard.is_file()
            assert linked.is_file() and linked.read_bytes() == original
            assert manifest.read_bytes() == original
            assert (release / ".release.json").read_bytes() == metadata
            with pytest.raises(
                PreparationError, match="^dependency_installation_already_attempted$"
            ):
                deps._install_runtime_dependencies(prepared)
        assert not (root / "shared/state/dependency-writer-inflight.json").exists()
        assert (release / ".release.json").read_bytes() == metadata
        assert linked.read_bytes() == original
    finally:
        linked.unlink(missing_ok=True)


@_LINUX
def test_installer_rejects_pending_signal_before_launch_and_restores_handlers(
    attempt: Callable[..., AbstractContextManager[deps.DependencyAttempt]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = (signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM))
    body_completed = False
    with pytest.raises(PreparationError, match="^dependency_attempt_interrupted$"):
        with attempt() as prepared:
            workspace = prepared._supervisor.workspace
            guard = workspace.parent / release_module._WRITER_GUARD_NAME
            environment = prepared.environment
            metadata_path = prepared.release / release_module._METADATA_NAME
            metadata = metadata_path.read_bytes()

            prepared._supervisor.interruption.pending = True
            assert prepared._supervisor.interruption.pending
            monkeypatch.setattr(
                prepared._supervisor,
                "run",
                lambda *args, **kwargs: pytest.fail("Installer stage launched"),
            )
            with pytest.raises(
                PreparationError, match="^dependency_attempt_interrupted$"
            ):
                deps._install_runtime_dependencies(prepared)
            assert prepared._supervisor.installation_state == "failed"
            assert guard.is_file()
            with pytest.raises(
                PreparationError,
                match="^dependency_installation_already_attempted$",
            ):
                deps._install_runtime_dependencies(prepared)
            body_completed = True

    assert body_completed
    assert not guard.exists()
    assert not environment.exists()
    assert not workspace.exists()
    assert metadata_path.read_bytes() == metadata
    assert json.loads(metadata)["schema_version"] == 1
    assert (signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM)) == before
