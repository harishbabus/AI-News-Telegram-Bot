"""Scoped Linux dependency-environment bootstrap for verified source releases."""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from scripts import prepare_release as source
from scripts.prepare_release import PreparationError

_PROBE = """
import importlib.util, json, sys, sysconfig
spec = importlib.util.find_spec('pip')
print(json.dumps(dict(
    implementation=sys.implementation.name,
    version=list(sys.version_info[:3]), releaselevel=sys.version_info.releaselevel,
    prefix=sys.prefix, base_prefix=sys.base_prefix,
    abi=sysconfig.get_config_var('SOABI'),
    venv=importlib.util.find_spec('venv') is not None,
    ensurepip=importlib.util.find_spec('ensurepip') is not None,
    pip=spec.origin if spec else None,
    purelib=sysconfig.get_path('purelib'), platlib=sysconfig.get_path('platlib'),
    filesystem_encoding=sys.getfilesystemencoding(),
)))
"""

_ACTIVATION_SCRIPT_NAMES = frozenset(
    {"activate", "Activate.ps1", "activate.fish", "activate.csh"}
)


@dataclass(frozen=True)
class DependencyAttempt:
    """Validated paths in a live attempt, usable only inside its context."""

    release: Path
    environment: Path
    python: Path
    base_python: Path
    base_sha256: str
    version: tuple[int, int, int]
    _supervisor: _WriterSupervisor = field(repr=False, compare=False)


@dataclass
class _Interruption:
    pending: bool = False


class _WriterSupervisor:
    """Private synchronous subprocess capability for one live attempt."""

    def __init__(
        self, workspace: Path, base: Path, interruption: _Interruption
    ) -> None:
        self.workspace = workspace
        self.base = base
        self.interruption = interruption
        self.environment_python: Path | None = None
        self.active = True
        self.unresolved = False
        self.writer: subprocess.Popen[bytes] | None = None

    def run(
        self,
        python: Path,
        args: tuple[str, ...],
        timeout: float,
        stage: str,
        *,
        capture: bool = False,
    ) -> bytes:
        if (
            not self.active
            or threading.current_thread() is not threading.main_thread()
            or python not in (self.base, self.environment_python)
            or self.writer is not None
        ):
            raise PreparationError("dependency_supervision_unavailable")
        if self.unresolved:
            raise PreparationError("dependency_recovery_required")
        if not math.isfinite(timeout) or timeout <= 0:
            raise PreparationError("dependency_subprocess_timeout_invalid")
        if self.interruption.pending:
            raise PreparationError(f"{stage}_interrupted")
        try:
            result = _run(
                python,
                args,
                self.workspace,
                timeout,
                stage,
                capture=capture,
                supervisor=self,
            )
        except PreparationError as exc:
            if exc.category == "dependency_recovery_required":
                self.unresolved = True
            raise
        if self.interruption.pending:
            raise PreparationError(f"{stage}_interrupted")
        return result


def _group_alive(group: int) -> bool:
    if sys.platform != "linux":
        raise PreparationError("linux_required")
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    return True


def _stop_process(process: subprocess.Popen[bytes]) -> None:
    if sys.platform != "linux":
        raise PreparationError("linux_required")
    for signum in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, signum)
        except ProcessLookupError:
            pass
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if process.poll() is not None and not _group_alive(process.pid):
                return
            time.sleep(0.025)
    raise PreparationError("dependency_recovery_required")


@contextmanager
def _attempt_signals() -> Iterator[_Interruption]:
    if threading.current_thread() is not threading.main_thread():
        raise PreparationError("dependency_main_thread_required")

    interruption = _Interruption()

    def interrupt(signum: int, frame: object) -> None:
        interruption.pending = True

    previous_int = signal.signal(signal.SIGINT, interrupt)
    try:
        previous_term = signal.signal(signal.SIGTERM, interrupt)
        try:
            yield interruption
            if interruption.pending:
                raise PreparationError("dependency_attempt_interrupted")
        finally:
            signal.signal(signal.SIGTERM, previous_term)
    finally:
        signal.signal(signal.SIGINT, previous_int)


@contextmanager
def _writer_guard(
    state: Path, sha: str, supervisor: _WriterSupervisor
) -> Iterator[None]:
    # Publish before spawning. Readers check presence only, so even an
    # interrupted or incomplete write is conservative.
    path = state / source._WRITER_GUARD_NAME
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            original = os.fstat(stream.fileno())
            payload = {
                "schema_version": 1,
                "release_sha": sha,
                "attempt": supervisor.workspace.name,
                "reason": "writer_termination_unconfirmed_if_abandoned",
            }
            stream.write((json.dumps(payload, sort_keys=True) + "\n").encode("ascii"))
            stream.flush()
            os.fsync(stream.fileno())
        directory_flag = getattr(os, "O_DIRECTORY", 0)
        directory = os.open(state, os.O_RDONLY | directory_flag)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    except OSError:
        raise PreparationError("dependency_guard_arm_failed") from None
    try:
        yield
    finally:
        supervisor.active = False
        if not supervisor.unresolved and supervisor.writer is None:
            try:
                current = path.lstat()
                if (current.st_dev, current.st_ino) != (
                    original.st_dev,
                    original.st_ino,
                ):
                    raise PreparationError("dependency_guard_disarm_failed")
                path.unlink()
            except OSError:
                raise PreparationError("dependency_guard_disarm_failed") from None


def _run(
    python: Path,
    args: tuple[str, ...],
    workspace: Path,
    timeout: float,
    stage: str,
    *,
    supervisor: _WriterSupervisor,
    capture: bool = False,
) -> bytes:
    env = {
        "HOME": str(workspace),
        "TMPDIR": str(workspace),
        "PATH": os.defpath,
        "LC_ALL": "C",
        "PIP_CONFIG_FILE": os.devnull,
        "PIP_NO_INDEX": "1",
        "PIP_NO_INPUT": "1",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1",
    }
    with tempfile.TemporaryFile(dir=workspace) as output:
        if supervisor.interruption.pending:
            raise PreparationError(f"{stage}_interrupted")
        try:
            process = subprocess.Popen(
                [str(python), "-I", "-B", *args],
                stdin=subprocess.DEVNULL,
                stdout=output if capture else subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                cwd=workspace,
                env=env,
                umask=0o077,
                start_new_session=True,
                close_fds=True,
            )
        except BaseException:
            # No process handle was returned. Do not infer that a failed
            # launch left no process, even if the error looks like exec failed.
            supervisor.unresolved = True
            raise PreparationError("dependency_recovery_required") from None
        supervisor.writer = process
        try:
            deadline = time.monotonic() + timeout
            while True:
                if supervisor.interruption.pending:
                    raise KeyboardInterrupt
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(stage, timeout)
                try:
                    status = process.wait(timeout=min(remaining, 0.1))
                    break
                except subprocess.TimeoutExpired:
                    continue
            descendants = _group_alive(process.pid)
        except BaseException as exc:
            try:
                _stop_process(process)
            except BaseException:
                supervisor.unresolved = True
                raise PreparationError("dependency_recovery_required") from None
            supervisor.writer = None
            if isinstance(exc, subprocess.TimeoutExpired):
                raise PreparationError(f"{stage}_timeout") from None
            if isinstance(exc, KeyboardInterrupt):
                raise PreparationError(f"{stage}_interrupted") from None
            raise
        if descendants:
            try:
                _stop_process(process)
            except BaseException:
                supervisor.unresolved = True
                raise PreparationError("dependency_recovery_required") from None
            supervisor.writer = None
            raise PreparationError(f"{stage}_unexpected_descendants")
        supervisor.writer = None
        if status:
            raise PreparationError(f"{stage}_failed")
        output.seek(0)
        return output.read(16385) if capture else b""


def _probe(
    python: Path, supervisor: _WriterSupervisor, stage: str
) -> dict[str, object]:
    payload = supervisor.run(python, ("-c", _PROBE), 30, stage, capture=True)
    try:
        result = json.loads(payload)
    except (ValueError, UnicodeError):
        raise PreparationError(f"{stage}_invalid") from None
    if not isinstance(result, dict) or not all(isinstance(key, str) for key in result):
        raise PreparationError(f"{stage}_invalid")
    return dict(result)


@contextmanager
def _scratch_workspace(state: Path) -> Iterator[Path]:
    workspace = Path(tempfile.mkdtemp(prefix=".dependency-attempt-", dir=state))
    retain = False
    try:
        yield workspace
    except PreparationError as exc:
        retain = exc.category == "dependency_recovery_required"
        raise
    finally:
        if not retain:
            try:
                shutil.rmtree(workspace)
            except OSError:
                raise PreparationError("dependency_scratch_cleanup_failed") from None


def _trusted_base(path: str | os.PathLike[str]) -> tuple[Path, str]:
    supplied = Path(path)
    if not supplied.is_absolute() or ".." in supplied.parts:
        raise PreparationError("base_python_path_invalid")
    try:
        executable = supplied.resolve(strict=True)
        info = executable.stat()
        trusted = {0, source._effective_uid()}
        if not stat.S_ISREG(info.st_mode) or not os.access(executable, os.X_OK):
            raise PreparationError("base_python_not_executable")
        for entry in (executable, *executable.parents):
            info = entry.stat()
            if info.st_uid not in trusted or info.st_mode & 0o022:
                raise PreparationError("base_python_path_untrusted")
        with executable.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
    except (OSError, RuntimeError):
        raise PreparationError("base_python_unavailable") from None
    return executable, digest


def _base_version(
    probe: dict[str, object], *, allow_python314_for_tests: bool
) -> tuple[int, int, int]:
    version = probe.get("version")
    supported = ([3, 12], [3, 14]) if allow_python314_for_tests else ([3, 12],)
    if (
        probe.get("implementation") != "cpython"
        or probe.get("releaselevel") != "final"
        or not isinstance(version, list)
        or len(version) != 3
        or not all(type(part) is int and part >= 0 for part in version)
        or version[:2] not in supported
    ):
        raise PreparationError("base_python_unsupported")
    if (
        not isinstance(probe.get("prefix"), str)
        or probe["prefix"] != probe.get("base_prefix")
        or not isinstance(probe.get("abi"), str)
        or not isinstance(probe.get("filesystem_encoding"), str)
    ):
        raise PreparationError("base_python_identity_invalid")
    if probe.get("venv") is not True or probe.get("ensurepip") is not True:
        raise PreparationError("base_python_bootstrap_unavailable")
    major, minor, patch = version
    return int(major), int(minor), int(patch)


def _interpreter_aliases(
    version: tuple[int, int, int], base_probe: dict[str, object]
) -> set[str]:
    aliases = {"python", "python3", f"python{version[0]}.{version[1]}"}
    if version[:2] == (3, 14) and base_probe.get("filesystem_encoding") == "utf-8":
        aliases.add("\U0001d70bthon")
    return aliases


def _normalize_activation_scripts(environment: Path, created: os.stat_result) -> None:
    """Remove group/other write bits from the four known venv activation files."""
    directory_flag = getattr(os, "O_DIRECTORY", None)
    nofollow_flag = getattr(os, "O_NOFOLLOW", None)
    nonblock_flag = getattr(os, "O_NONBLOCK", None)
    if (
        os.name != "posix"
        or not isinstance(directory_flag, int)
        or not isinstance(nofollow_flag, int)
        or not isinstance(nonblock_flag, int)
    ):
        raise PreparationError("environment_normalization_unavailable")
    if (
        not callable(getattr(os, "fchmod", None))
        or os.open not in os.supports_dir_fd
        or os.stat not in os.supports_dir_fd
        or os.stat not in os.supports_follow_symlinks
    ):
        raise PreparationError("environment_normalization_unavailable")

    cloexec = getattr(os, "O_CLOEXEC", 0)
    directory_flags = os.O_RDONLY | directory_flag | nofollow_flag | cloexec
    file_flags = os.O_RDONLY | nofollow_flag | nonblock_flag | cloexec
    uid = source._effective_uid()
    root_fd = -1
    bin_fd = -1
    try:
        root_info = environment.lstat()
        if (
            (root_info.st_dev, root_info.st_ino) != (created.st_dev, created.st_ino)
            or root_info.st_uid != uid
            or not stat.S_ISDIR(root_info.st_mode)
            or stat.S_IMODE(root_info.st_mode) & 0o077
        ):
            raise PreparationError("environment_path_unsafe")
        root_fd = os.open(environment, directory_flags)
        opened_root = os.fstat(root_fd)
        if (
            (opened_root.st_dev, opened_root.st_ino) != (created.st_dev, created.st_ino)
            or opened_root.st_uid != uid
            or not stat.S_ISDIR(opened_root.st_mode)
        ):
            raise PreparationError("environment_path_unsafe")

        bin_info = os.stat("bin", dir_fd=root_fd, follow_symlinks=False)
        if (
            bin_info.st_uid != uid
            or stat.S_IMODE(bin_info.st_mode) & 0o022
            or not stat.S_ISDIR(bin_info.st_mode)
        ):
            raise PreparationError("environment_path_unsafe")
        bin_fd = os.open("bin", directory_flags, dir_fd=root_fd)
        opened_bin = os.fstat(bin_fd)
        if (
            (opened_bin.st_dev, opened_bin.st_ino) != (bin_info.st_dev, bin_info.st_ino)
            or opened_bin.st_uid != uid
            or not stat.S_ISDIR(opened_bin.st_mode)
        ):
            raise PreparationError("environment_path_unsafe")

        for name in sorted(_ACTIVATION_SCRIPT_NAMES):
            try:
                entry = os.stat(name, dir_fd=bin_fd, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if (
                not stat.S_ISREG(entry.st_mode)
                or entry.st_uid != uid
                or entry.st_nlink != 1
            ):
                raise PreparationError("environment_path_unsafe")
            fd = os.open(name, file_flags, dir_fd=bin_fd)
            try:
                opened = os.fstat(fd)
                if (
                    (opened.st_dev, opened.st_ino) != (entry.st_dev, entry.st_ino)
                    or not stat.S_ISREG(opened.st_mode)
                    or opened.st_uid != uid
                    or opened.st_nlink != 1
                ):
                    raise PreparationError("environment_path_unsafe")
                old_mode = stat.S_IMODE(opened.st_mode)
                new_mode = old_mode & ~0o022
                if new_mode != old_mode:
                    os.fchmod(fd, new_mode)
                    updated = os.fstat(fd)
                    if (
                        (updated.st_dev, updated.st_ino)
                        != (opened.st_dev, opened.st_ino)
                        or updated.st_uid != uid
                        or updated.st_nlink != 1
                        or stat.S_IMODE(updated.st_mode) != new_mode
                    ):
                        raise PreparationError("environment_normalization_failed")
            finally:
                os.close(fd)
    except PreparationError:
        raise
    except OSError:
        raise PreparationError("environment_normalization_failed") from None
    finally:
        if bin_fd >= 0:
            os.close(bin_fd)
        if root_fd >= 0:
            os.close(root_fd)


def _check_environment(
    environment: Path,
    base: Path,
    base_digest: str,
    base_probe: dict[str, object],
    version: tuple[int, int, int],
    supervisor: _WriterSupervisor,
) -> Path:
    executable = environment / "bin" / "python"
    cfg = environment / "pyvenv.cfg"
    aliases = _interpreter_aliases(version, base_probe)
    try:
        source._check_owned_private_directory(environment)
        for path in environment.rglob("*"):
            info = path.lstat()
            relative = path.relative_to(environment)
            if info.st_uid != source._effective_uid():
                raise PreparationError("environment_path_unsafe")
            if stat.S_ISLNK(info.st_mode):
                target = path.resolve(strict=True)
                if relative == Path("lib64") and target == environment / "lib":
                    continue
                if relative.parent == Path("bin") and relative.name in aliases:
                    if target == base:
                        continue
                    if target.parent == environment / "bin" and target.name in aliases:
                        with target.open("rb") as stream:
                            if (
                                hashlib.file_digest(stream, "sha256").hexdigest()
                                == base_digest
                            ):
                                continue
                raise PreparationError("environment_path_unsafe")
            if info.st_mode & 0o022 or not (
                stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)
            ):
                raise PreparationError("environment_path_unsafe")
        if cfg.is_symlink() or not cfg.is_file():
            raise PreparationError("environment_configuration_invalid")
        fields: dict[str, str] = {}
        for line in cfg.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition("=")
            key = key.strip().lower()
            if not separator or key in fields:
                raise PreparationError("environment_configuration_invalid")
            fields[key] = value.strip()
        home = Path(fields.get("home", ""))
        if (
            fields.get("include-system-site-packages", "").lower() != "false"
            or not home.is_absolute()
            or home.resolve() != base.parent
        ):
            raise PreparationError("environment_configuration_invalid")
        if not executable.is_file() or not os.access(executable, os.X_OK):
            raise PreparationError("environment_python_missing")
        with executable.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != base_digest:
                raise PreparationError("environment_python_identity_invalid")
    except (OSError, RuntimeError, UnicodeError):
        raise PreparationError("environment_layout_invalid") from None
    supervisor.environment_python = executable
    probe = _probe(executable, supervisor, "environment_python_probe")
    if probe.get("prefix") != str(environment) or (
        probe.get("base_prefix") != base_probe["base_prefix"]
        or probe.get("base_prefix") == str(environment)
    ):
        raise PreparationError("environment_prefix_invalid")
    if any(
        probe.get(key) != base_probe[key]
        for key in (
            "version",
            "implementation",
            "abi",
            "releaselevel",
            "filesystem_encoding",
        )
    ):
        raise PreparationError("environment_python_identity_invalid")
    for key in ("purelib", "platlib", "pip"):
        observed_path = probe.get(key)
        category = (
            "environment_pip_missing" if key == "pip" else "environment_layout_invalid"
        )
        if not isinstance(observed_path, str) or not Path(
            observed_path
        ).resolve().is_relative_to(environment):
            raise PreparationError(category)
    supervisor.run(executable, ("-m", "pip", "--version"), 30, "environment_pip")
    return executable


@contextmanager
def dependency_preparation(
    deployment_root: str | os.PathLike[str],
    source_repository: str | os.PathLike[str],
    commit_sha: str,
    base_python: str | os.PathLike[str],
    *,
    lock_wait_seconds: float = 600.0,
    venv_timeout_seconds: float = 120.0,
    allow_python314_for_tests: bool = False,
) -> Iterator[DependencyAttempt]:
    """Create and verify a temporary-in-lifetime venv at its final release path."""
    if sys.platform != "linux":
        raise PreparationError("linux_required")
    if not math.isfinite(venv_timeout_seconds) or not 0 < venv_timeout_seconds <= 120:
        raise PreparationError("venv_timeout_invalid")
    sha = source._canonical_sha(commit_sha)
    try:
        root = source._resolve_deployment_root(deployment_root)
        state = root / "shared" / "state"
        source._check_owned_private_directory(state.parent)
        source._check_owned_private_directory(state)
        with (
            _attempt_signals() as interruption,
            source._publication_lock(
                root / source._LOCK_RELATIVE_PATH, lock_wait_seconds
            ),
        ):
            source._resolve_deployment_root(root)
            source._check_owned_private_directory(state.parent)
            source._check_owned_private_directory(state)
            repository = source._resolve_repository(source_repository)
            if (
                repository == root
                or repository in root.parents
                or root in repository.parents
            ):
                raise PreparationError("source_and_deployment_roots_overlap")
            releases = root / "releases"
            release = releases / sha
            source._check_owned_private_directory(releases)
            source._check_owned_private_directory(release)
            source._check_current_and_previous(root, releases, release)
            env = release / ".venv"
            if os.path.lexists(env):
                raise PreparationError("environment_already_exists")
            commit, tree, entries = source._verify_commit(repository, sha)
            manifest = source._manifest_fingerprint(repository, entries)
            if manifest is None:
                raise PreparationError("runtime_manifest_missing")
            source._validate_existing_release(
                repository, release, commit, tree, entries, manifest
            )
            metadata = (release / source._METADATA_NAME).read_bytes()
            base, digest = _trusted_base(base_python)
            with _scratch_workspace(state) as workspace:
                supervisor = _WriterSupervisor(workspace, base, interruption)
                with _writer_guard(state, sha, supervisor):
                    probe = _probe(base, supervisor, "base_python_probe")
                    version = _base_version(
                        probe, allow_python314_for_tests=allow_python314_for_tests
                    )
                    try:
                        env.mkdir(mode=0o700)
                    except FileExistsError:
                        raise PreparationError("environment_already_exists") from None
                    except OSError:
                        raise PreparationError("environment_create_failed") from None
                    created = env.lstat()
                    retain = False
                    try:
                        source._check_owned_private_directory(env)
                        supervisor.run(
                            base,
                            ("-m", "venv", str(env)),
                            venv_timeout_seconds,
                            "venv_creation",
                        )
                        current = env.lstat()
                        if (current.st_dev, current.st_ino) != (
                            created.st_dev,
                            created.st_ino,
                        ):
                            raise PreparationError(
                                "environment_cleanup_recovery_required"
                            )
                        if interruption.pending:
                            raise PreparationError("dependency_attempt_interrupted")
                        _normalize_activation_scripts(env, created)
                        if interruption.pending:
                            raise PreparationError("dependency_attempt_interrupted")
                        executable = _check_environment(
                            env, base, digest, probe, version, supervisor
                        )
                        source._check_current_and_previous(root, releases, release)
                        source._validate_existing_release(
                            repository,
                            release,
                            commit,
                            tree,
                            entries,
                            manifest,
                            allow_attempt_venv=True,
                        )
                        if (release / source._METADATA_NAME).read_bytes() != metadata:
                            raise PreparationError("source_metadata_changed")
                        if interruption.pending:
                            raise PreparationError("dependency_attempt_interrupted")
                        yield DependencyAttempt(
                            release, env, executable, base, digest, version, supervisor
                        )
                    except PreparationError as exc:
                        retain = exc.category == "dependency_recovery_required"
                        raise
                    finally:
                        supervisor.active = False
                        if supervisor.unresolved or supervisor.writer is not None:
                            raise PreparationError(
                                "dependency_recovery_required"
                            ) from None
                        if not retain:
                            _cleanup_environment(root, releases, release, env, created)
    except OSError:
        raise PreparationError("dependency_filesystem_failed") from None


def _cleanup_environment(
    root: Path, releases: Path, release: Path, env: Path, created: os.stat_result
) -> None:
    try:
        source._resolve_deployment_root(root)
        source._check_owned_private_directory(releases)
        source._check_owned_private_directory(release)
        source._check_current_and_previous(root, releases, release)
        current = env.lstat()
        if (
            (current.st_dev, current.st_ino) != (created.st_dev, created.st_ino)
            or current.st_uid != source._effective_uid()
            or not stat.S_ISDIR(current.st_mode)
            or not shutil.rmtree.avoids_symlink_attacks
        ):
            raise PreparationError("environment_cleanup_recovery_required")
        shutil.rmtree(env)
    except (OSError, PreparationError):
        raise PreparationError("environment_cleanup_recovery_required") from None
