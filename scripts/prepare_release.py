"""Prepare an isolated, exact-commit source release without activating it."""

from __future__ import annotations

import argparse
import ctypes
import errno
import hashlib
import importlib
import json
import math
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

try:
    fcntl: Any = importlib.import_module("fcntl")
except ImportError:  # pragma: no cover - exercised on Windows
    fcntl = None

_FULL_SHA = re.compile(r"[0-9a-fA-F]{40}\Z")
_RUNTIME_MANIFESTS = ("requirements.txt",)
_RUNTIME_MANIFEST_LIMIT = 64 * 1024
_METADATA_NAME = ".release.json"
_LOCK_RELATIVE_PATH = Path("shared") / "state" / "operations.lock"
_WRITER_GUARD_NAME = "dependency-writer-inflight.json"


class PreparationError(Exception):
    """A sanitized, categorized preparation failure."""

    def __init__(self, category: str) -> None:
        super().__init__(category)
        self.category = category


@dataclass(frozen=True)
class PreparationResult:
    """Result of preparing or reusing a source-only release."""

    commit_sha: str
    release_path: Path
    state: str
    reused: bool


@dataclass(frozen=True)
class _TreeEntry:
    mode: str
    object_type: str
    object_id: str
    relative_path: str


def _git(repository: Path, *arguments: str) -> bytes:
    # Require Git to recognize this option rather than silently ignoring an
    # unsupported environment variable on older Git versions.
    command = ["git", "--no-lazy-fetch", "-C", os.fspath(repository), *arguments]
    clean_env = os.environ.copy()
    for key in tuple(clean_env):
        if key.upper().startswith("GIT_"):
            clean_env.pop(key)
    clean_env["GIT_NO_REPLACE_OBJECTS"] = "1"
    clean_env["GIT_OPTIONAL_LOCKS"] = "0"
    clean_env["GIT_NO_LAZY_FETCH"] = "1"
    clean_env["GIT_ALLOW_PROTOCOL"] = ""
    clean_env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        result = subprocess.run(
            command,
            check=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=clean_env,
            timeout=30,
        )
    except subprocess.TimeoutExpired as exc:
        raise PreparationError("git_operation_timeout") from exc
    except OSError as exc:
        raise PreparationError("git_unavailable") from exc
    if result.returncode != 0:
        raise PreparationError("git_operation_failed")
    return result.stdout


def _read_runtime_manifest_blob(repository: Path, object_id: str) -> bytes:
    """Read one exact runtime-manifest blob after validating its bounded size."""
    if not isinstance(object_id, str) or _FULL_SHA.fullmatch(object_id) is None:
        raise PreparationError("runtime_manifest_object_invalid")
    try:
        object_type = _git(repository, "cat-file", "-t", object_id)
    except PreparationError:
        raise PreparationError("runtime_manifest_object_unavailable") from None
    if object_type != b"blob\n":
        raise PreparationError("runtime_manifest_object_type_invalid")
    try:
        size_output = _git(repository, "cat-file", "-s", object_id)
    except PreparationError:
        raise PreparationError("runtime_manifest_object_unavailable") from None
    if re.fullmatch(rb"(?:0|[1-9][0-9]*)\n", size_output) is None:
        raise PreparationError("runtime_manifest_object_size_invalid")
    size_digits = size_output[:-1]
    if len(size_digits) > len(str(_RUNTIME_MANIFEST_LIMIT)):
        raise PreparationError("runtime_manifest_oversized")
    declared_size = int(size_digits)
    if declared_size > _RUNTIME_MANIFEST_LIMIT:
        raise PreparationError("runtime_manifest_oversized")
    try:
        content = _git(repository, "cat-file", "blob", object_id)
    except PreparationError:
        raise PreparationError("runtime_manifest_object_unavailable") from None
    if len(content) != declared_size:
        raise PreparationError("runtime_manifest_object_size_mismatch")
    return content


def _canonical_sha(value: str) -> str:
    if not isinstance(value, str) or _FULL_SHA.fullmatch(value) is None:
        raise PreparationError("invalid_full_commit_sha")
    return value.lower()


def _resolve_repository(repository: str | os.PathLike[str]) -> Path:
    supplied = Path(repository)
    if not supplied.is_absolute() or ".." in supplied.parts:
        raise PreparationError("source_repository_path_invalid")
    try:
        resolved = supplied.resolve(strict=True)
    except OSError as exc:
        raise PreparationError("source_repository_unavailable") from exc
    if not resolved.is_dir():
        raise PreparationError("source_repository_not_directory")
    try:
        top_level = _git(resolved, "rev-parse", "--show-toplevel").decode().strip()
        bare = _git(resolved, "rev-parse", "--is-bare-repository").decode().strip()
    except (UnicodeDecodeError, PreparationError) as exc:
        raise PreparationError("source_repository_invalid") from exc
    if Path(top_level).resolve() != resolved or bare != "false":
        raise PreparationError("source_repository_must_be_worktree_root")
    object_format = _git(resolved, "rev-parse", "--show-object-format").decode().strip()
    if object_format != "sha1":
        raise PreparationError("source_repository_object_format_unsupported")
    return resolved


def _resolve_deployment_root(root: str | os.PathLike[str]) -> Path:
    supplied = Path(root)
    if not supplied.is_absolute() or ".." in supplied.parts:
        raise PreparationError("deployment_root_must_be_absolute_and_normalized")
    try:
        info = supplied.lstat()
        resolved = supplied.resolve(strict=True)
    except OSError as exc:
        raise PreparationError("deployment_root_unavailable") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise PreparationError("deployment_root_must_be_real_directory")
    if resolved != supplied:
        raise PreparationError("deployment_root_symlink_component")
    _check_owned_private_directory(resolved)
    return resolved


def _check_owned_private_directory(path: Path) -> None:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise PreparationError("operational_path_not_directory")
    if os.name == "posix":
        if info.st_uid != _effective_uid():
            raise PreparationError("operational_directory_owner_mismatch")
        if stat.S_IMODE(info.st_mode) & 0o077:
            raise PreparationError("operational_directory_permissions")


def _effective_uid() -> int:
    get_euid = getattr(os, "geteuid", None)
    if not callable(get_euid):
        raise PreparationError("effective_uid_unavailable")
    return int(get_euid())


def _ensure_private_directory(path: Path) -> None:
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        pass
    except OSError as exc:
        raise PreparationError("operational_directory_create_failed") from exc
    try:
        _check_owned_private_directory(path)
    except OSError as exc:
        raise PreparationError("operational_directory_unavailable") from exc


def _tree_entries(repository: Path, commit_sha: str) -> list[_TreeEntry]:
    raw = _git(repository, "ls-tree", "-r", "-z", "--full-tree", commit_sha)
    entries: list[_TreeEntry] = []
    for record in raw.split(b"\0"):
        if not record:
            continue
        try:
            header, path_bytes = record.split(b"\t", 1)
            mode_bytes, type_bytes, object_bytes = header.split(b" ", 2)
            relative_path = path_bytes.decode("utf-8", errors="strict")
            mode = mode_bytes.decode("ascii")
            object_type = type_bytes.decode("ascii")
            object_id = object_bytes.decode("ascii")
        except (ValueError, UnicodeDecodeError) as exc:
            raise PreparationError("git_tree_entry_invalid") from exc
        pure_path = PurePosixPath(relative_path)
        if (
            pure_path.is_absolute()
            or not relative_path
            or "\\" in relative_path
            or any(part in ("", ".", "..") for part in relative_path.split("/"))
            or "\x00" in relative_path
        ):
            raise PreparationError("git_tree_path_unsafe")
        if relative_path in (
            _METADATA_NAME,
            ".env",
            ".venv",
        ) or relative_path.startswith(".venv/"):
            raise PreparationError("git_tree_reserved_release_path")
        if mode in ("120000", "160000"):
            raise PreparationError("git_symlinks_or_submodules_unsupported")
        if mode not in ("100644", "100755") or object_type != "blob":
            raise PreparationError("git_tree_entry_type_unsupported")
        entries.append(_TreeEntry(mode, object_type, object_id, relative_path))
    if not entries:
        raise PreparationError("git_commit_tree_empty")
    return entries


def _verify_commit(
    repository: Path, requested_sha: str
) -> tuple[str, str, list[_TreeEntry]]:
    object_type = _git(repository, "cat-file", "-t", requested_sha).decode().strip()
    if object_type != "commit":
        raise PreparationError("requested_object_is_not_commit")
    resolved_sha = (
        _git(repository, "rev-parse", "--verify", f"{requested_sha}^{{commit}}")
        .decode()
        .strip()
        .lower()
    )
    if resolved_sha != requested_sha:
        raise PreparationError("resolved_commit_sha_mismatch")
    tree_sha = _git(repository, "rev-parse", "--verify", f"{requested_sha}^{{tree}}")
    try:
        normalized_tree = tree_sha.decode().strip().lower()
    except UnicodeDecodeError as exc:
        raise PreparationError("git_tree_identity_invalid") from exc
    return resolved_sha, normalized_tree, _tree_entries(repository, requested_sha)


def _manifest_fingerprint(repository: Path, entries: list[_TreeEntry]) -> str | None:
    entry_by_path = {entry.relative_path: entry for entry in entries}
    digest = hashlib.sha256()
    found = False
    for name in _RUNTIME_MANIFESTS:
        entry = entry_by_path.get(name)
        if entry is None:
            continue
        found = True
        content = _read_runtime_manifest_blob(repository, entry.object_id)
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(content)
        digest.update(b"\0")
    return digest.hexdigest() if found else None


def _write_tree(repository: Path, entries: list[_TreeEntry], destination: Path) -> None:
    for entry in entries:
        parts = PurePosixPath(entry.relative_path).parts
        try:
            parent = destination
            for part in parts[:-1]:
                parent = parent / part
                _ensure_private_directory(parent)
            target = parent / parts[-1]
            content = (
                _read_runtime_manifest_blob(repository, entry.object_id)
                if entry.relative_path in _RUNTIME_MANIFESTS
                else _git(repository, "cat-file", "blob", entry.object_id)
            )
            descriptor = os.open(
                target,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o700 if entry.mode == "100755" else 0o600,
            )
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            if os.name == "posix":
                target.chmod(0o700 if entry.mode == "100755" else 0o600)
        except PreparationError:
            raise
        except OSError as exc:
            raise PreparationError("candidate_source_write_failed") from exc


def _atomic_write_metadata(candidate: Path, metadata: dict[str, object]) -> None:
    destination = candidate / _METADATA_NAME
    temporary = candidate / f"m-{uuid.uuid4().hex}.tmp"
    payload = json.dumps(metadata, sort_keys=True, separators=(",", ":")) + "\n"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    try:
        descriptor = os.open(temporary, flags, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    except OSError as exc:
        raise PreparationError("metadata_write_failed") from exc
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            pass


@contextmanager
def _publication_lock(lock_path: Path, timeout: float) -> Iterator[None]:
    if fcntl is None:
        raise PreparationError("linux_flock_unavailable")
    if not math.isfinite(timeout) or timeout < 0:
        raise PreparationError("lock_timeout_invalid")
    flags = os.O_RDWR | os.O_CREAT
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(lock_path, flags | nofollow, 0o600)
    except OSError as exc:
        raise PreparationError("operational_lock_unavailable") from exc
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise PreparationError("operational_lock_not_regular_file")
        if os.name == "posix":
            if info.st_uid != _effective_uid():
                raise PreparationError("operational_lock_owner_mismatch")
            if stat.S_IMODE(info.st_mode) & 0o077:
                raise PreparationError("operational_lock_permissions")
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError as exc:
                contention_error: OSError = exc
            except OSError as exc:
                if exc.errno == errno.EINTR:
                    continue
                raise PreparationError("operational_lock_failed") from exc
            else:
                break
            if time.monotonic() >= deadline:
                raise PreparationError("lock_contention") from contention_error
            time.sleep(min(0.025, max(0.0, deadline - time.monotonic())))
        try:
            # Every directory entry at this name blocks, including malformed
            # files and dangling links. Never read or follow the guard.
            try:
                (lock_path.parent / _WRITER_GUARD_NAME).lstat()
            except FileNotFoundError:
                pass
            except OSError:
                raise PreparationError("dependency_recovery_required") from None
            else:
                raise PreparationError("dependency_recovery_required")
            yield
        finally:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_UN)
            except OSError as exc:
                raise PreparationError("operational_lock_release_failed") from exc
    finally:
        os.close(descriptor)


def _validate_existing_release(
    repository: Path,
    release_path: Path,
    commit_sha: str,
    tree_sha: str,
    entries: list[_TreeEntry],
    manifest_sha256: str | None,
    *,
    allow_attempt_venv: bool = False,
) -> bool:
    if release_path.is_symlink() or not release_path.is_dir():
        raise PreparationError("release_path_collision")
    metadata_path = release_path / _METADATA_NAME
    try:
        if metadata_path.is_symlink() or not metadata_path.is_file():
            raise PreparationError("existing_release_metadata_invalid")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except PreparationError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PreparationError("existing_release_metadata_invalid") from exc
    if not isinstance(metadata, dict):
        raise PreparationError("existing_release_metadata_invalid")
    expected = _source_metadata(commit_sha, tree_sha, manifest_sha256)
    timestamp = metadata.get("prepared_at")
    try:
        if not isinstance(timestamp, str):
            raise ValueError
        parsed = datetime.fromisoformat(timestamp)
        if parsed.tzinfo != UTC or parsed.isoformat(timespec="seconds") != timestamp:
            raise ValueError
    except ValueError as exc:
        raise PreparationError("existing_release_metadata_invalid") from exc
    expected["prepared_at"] = timestamp
    if type(metadata.get("schema_version")) is not int or metadata != expected:
        raise PreparationError("existing_release_metadata_mismatch")
    _check_owned_private_directory(release_path)
    _verify_materialized_source(
        repository,
        release_path,
        entries,
        allow_metadata=True,
        allow_attempt_venv=allow_attempt_venv,
    )
    return True


def _source_metadata(
    commit_sha: str, tree_sha: str, manifest_sha: str | None
) -> dict[str, object]:
    return {
        "schema_version": 1,
        "commit_sha": commit_sha,
        "source_tree_sha": tree_sha,
        "source_status": "source_prepared",
        "lifecycle_state": "source_prepared",
        "source_verification_method": "git_tree_blob_objects",
        "prepared_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "dependency_manifest_sha256": manifest_sha,
        "dependency_status": "not_installed",
        "validation_status": "not_run",
        "activation_status": "inactive",
    }


def _verify_materialized_source(
    repository: Path,
    source_root: Path,
    entries: list[_TreeEntry],
    *,
    allow_metadata: bool = False,
    allow_attempt_venv: bool = False,
) -> None:
    expected = {entry.relative_path: entry for entry in entries}
    actual_files: set[str] = set()
    actual_directories: set[str] = set()
    for current_root, directories, filenames in os.walk(source_root, followlinks=False):
        base = Path(current_root)
        for name in list(directories):
            path = base / name
            if path.is_symlink():
                raise PreparationError("existing_release_symlink_unsupported")
            _check_existing_private_object(path, is_directory=True)
            if allow_attempt_venv and base == source_root and name == ".venv":
                directories.remove(name)
                continue
            relative = path.relative_to(source_root).as_posix()
            actual_directories.add(relative)
        for name in filenames:
            path = base / name
            if path.is_symlink():
                raise PreparationError("existing_release_symlink_unsupported")
            _check_existing_private_object(path, is_directory=False)
            relative = path.relative_to(source_root).as_posix()
            if relative != _METADATA_NAME:
                actual_files.add(relative)
            elif not allow_metadata:
                raise PreparationError("candidate_source_layout_mismatch")
    if actual_files != set(expected):
        raise PreparationError("candidate_source_mismatch")
    required_dirs = {
        parent.as_posix()
        for entry in entries
        for parent in PurePosixPath(entry.relative_path).parents
        if parent.as_posix() != "."
    }
    if actual_directories != required_dirs:
        raise PreparationError("candidate_source_layout_mismatch")
    for relative, entry in expected.items():
        candidate_file = source_root.joinpath(*PurePosixPath(relative).parts)
        committed = (
            _read_runtime_manifest_blob(repository, entry.object_id)
            if relative in _RUNTIME_MANIFESTS
            else _git(repository, "cat-file", "blob", entry.object_id)
        )
        try:
            if candidate_file.read_bytes() != committed:
                raise PreparationError("candidate_source_mismatch")
            if os.name == "posix":
                executable = bool(candidate_file.stat().st_mode & stat.S_IXUSR)
                if executable != (entry.mode == "100755"):
                    raise PreparationError("candidate_source_mode_mismatch")
        except OSError as exc:
            raise PreparationError("candidate_source_unreadable") from exc


def _check_existing_private_object(path: Path, *, is_directory: bool) -> None:
    try:
        info = path.lstat()
    except OSError as exc:
        raise PreparationError("existing_release_path_unavailable") from exc
    correct_type = (
        stat.S_ISDIR(info.st_mode) if is_directory else stat.S_ISREG(info.st_mode)
    )
    if not correct_type:
        raise PreparationError("existing_release_path_type_invalid")
    if os.name == "posix":
        if info.st_uid != _effective_uid():
            raise PreparationError("existing_release_owner_mismatch")
        if stat.S_IMODE(info.st_mode) & 0o077:
            raise PreparationError("existing_release_permissions")


def _rename_directory_noreplace(source: Path, destination: Path) -> None:
    if not sys.platform.startswith("linux"):
        raise PreparationError("linux_required")
    libc = ctypes.CDLL(None, use_errno=True)
    renameat2 = getattr(libc, "renameat2", None)
    if renameat2 is None:
        raise PreparationError("atomic_noreplace_rename_unavailable")
    renameat2.argtypes = [
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_int,
        ctypes.c_char_p,
        ctypes.c_uint,
    ]
    renameat2.restype = ctypes.c_int
    result = renameat2(-100, os.fsencode(source), -100, os.fsencode(destination), 1)
    if result != 0:
        error_number = ctypes.get_errno()
        if error_number == errno.EEXIST:
            raise PreparationError("release_path_collision")
        raise PreparationError("candidate_publication_failed")


def _check_current_and_previous(root: Path, releases: Path, target: Path) -> None:
    releases_resolved = releases.resolve(strict=True)
    for name in ("current", "previous"):
        pointer = root / name
        if not os.path.lexists(pointer):
            continue
        if not pointer.is_symlink():
            raise PreparationError("release_pointer_not_symlink")
        try:
            resolved = pointer.resolve(strict=True)
        except OSError as exc:
            raise PreparationError("release_pointer_broken") from exc
        if (
            resolved.parent != releases_resolved
            or _FULL_SHA.fullmatch(resolved.name) is None
            or not resolved.is_dir()
        ):
            raise PreparationError("release_pointer_target_invalid")
        if resolved == target:
            raise PreparationError("existing_release_is_active_or_previous")


def prepare_release(
    deployment_root: str | os.PathLike[str],
    source_repository: str | os.PathLike[str],
    commit_sha: str,
    *,
    lock_wait_seconds: float = 600.0,
) -> PreparationResult:
    """Prepare exact committed source; do not install, validate, or activate it."""
    if not sys.platform.startswith("linux"):
        raise PreparationError("linux_required")
    canonical_sha = _canonical_sha(commit_sha)
    repository = _resolve_repository(source_repository)
    root = _resolve_deployment_root(deployment_root)
    if repository == root or repository in root.parents or root in repository.parents:
        raise PreparationError("source_and_deployment_roots_overlap")

    resolved_sha, tree_sha, entries = _verify_commit(repository, canonical_sha)
    manifest_sha = _manifest_fingerprint(repository, entries)
    releases = root / "releases"
    staging = root / "staging"
    state = root / _LOCK_RELATIVE_PATH.parent
    for directory in (releases, staging, root / "shared", state):
        _ensure_private_directory(directory)
    if releases.stat().st_dev != staging.stat().st_dev:
        raise PreparationError("staging_and_releases_filesystem_mismatch")

    try:
        temporary_candidate = Path(tempfile.mkdtemp(prefix=".c-", dir=staging))
    except OSError as exc:
        raise PreparationError("temporary_candidate_create_failed") from exc
    published = False
    try:
        _write_tree(repository, entries, temporary_candidate)
        _verify_materialized_source(repository, temporary_candidate, entries)
        metadata = _source_metadata(resolved_sha, tree_sha, manifest_sha)
        _atomic_write_metadata(temporary_candidate, metadata)
        release_path = releases / resolved_sha
        lock_path = root / _LOCK_RELATIVE_PATH
        with _publication_lock(lock_path, lock_wait_seconds):
            _check_current_and_previous(root, releases, release_path)
            if os.path.lexists(release_path):
                reused = _validate_existing_release(
                    repository,
                    release_path,
                    resolved_sha,
                    tree_sha,
                    entries,
                    manifest_sha,
                )
                return PreparationResult(
                    resolved_sha, release_path, "source_prepared", reused
                )
            _rename_directory_noreplace(temporary_candidate, release_path)
            published = True
        return PreparationResult(resolved_sha, release_path, "source_prepared", False)
    finally:
        if not published and os.path.lexists(temporary_candidate):
            try:
                if (
                    temporary_candidate.parent == staging
                    and not temporary_candidate.is_symlink()
                ):
                    shutil.rmtree(temporary_candidate)
            except OSError as exc:
                raise PreparationError("temporary_cleanup_failed") from exc


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Prepare an exact local Git commit as an inactive source release."
    )
    parser.add_argument("--deployment-root", required=True)
    parser.add_argument("--source-repository", required=True)
    parser.add_argument("--commit-sha", required=True)
    arguments = parser.parse_args()
    if not sys.platform.startswith("linux"):
        print("release preparation failure category=linux_required", file=sys.stderr)
        return 78
    try:
        result = prepare_release(
            arguments.deployment_root,
            arguments.source_repository,
            arguments.commit_sha,
        )
    except PreparationError as exc:
        print(f"release preparation failure category={exc.category}", file=sys.stderr)
        return 75 if exc.category == "lock_contention" else 78
    print(
        json.dumps(
            {
                "commit_sha": result.commit_sha,
                "state": result.state,
                "reused": result.reused,
                "result": "success",
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
