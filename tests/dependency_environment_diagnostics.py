"""Opt-in pytest plugin for a temporary Linux venv filesystem investigation."""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import inspect
import json
import os
import platform
import re
import shutil
import stat
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

import pytest

from scripts import prepare_dependencies as deps
from scripts.prepare_release import PreparationError

_OPT_IN = "DEPENDENCY_ENVIRONMENT_DIAGNOSTICS"
_TARGET_NODE = (
    "tests/test_prepare_dependencies.py::"
    "test_real_scoped_venv_is_created_at_final_path_and_removed"
)
_DETAIL_LIMIT = 20
_ENTRY_LIMIT = 100_000
# pyvenv.cfg is normally tiny; this cap also bounds hostile synthetic contents.
_CONFIG_READ_LIMIT = 64 * 1024
# Leave ample room for a Python executable while bounding diagnostic I/O.
_EXECUTABLE_READ_LIMIT = 512 * 1024 * 1024
_READ_CHUNK_SIZE = 1024 * 1024


class _DiagnosticReadError(Exception):
    """Sanitized reason why the diagnostic could not safely read a file."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _stat_identity(info: os.stat_result) -> tuple[int, int, int, int, int, int, int]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_uid,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


@contextmanager
def _open_diagnostic_regular_file(
    path: Path, *, allowed_root: Path
) -> Iterator[tuple[BinaryIO, os.stat_result]]:
    """Open a regular diagnostic file without following/blocking on its leaf."""
    nofollow = getattr(os, "O_NOFOLLOW", None)
    nonblocking = getattr(os, "O_NONBLOCK", None)
    if not isinstance(nofollow, int) or not isinstance(nonblocking, int):
        raise _DiagnosticReadError("required_nonblocking_nofollow_flags_unavailable")

    absolute_path = Path(os.path.abspath(path))
    absolute_root = Path(os.path.abspath(allowed_root))
    try:
        relative = absolute_path.relative_to(absolute_root)
    except ValueError as exc:
        raise _DiagnosticReadError("path_outside_approved_scope") from exc
    if not relative.parts:
        raise _DiagnosticReadError("path_is_not_a_file_below_scope")

    try:
        root_info = absolute_root.lstat()
        if not stat.S_ISDIR(root_info.st_mode) or stat.S_ISLNK(root_info.st_mode):
            raise _DiagnosticReadError("approved_scope_is_not_a_real_directory")
        current = absolute_root
        for part in relative.parts[:-1]:
            current = current / part
            ancestor = current.lstat()
            if not stat.S_ISDIR(ancestor.st_mode) or stat.S_ISLNK(ancestor.st_mode):
                raise _DiagnosticReadError("path_ancestor_is_not_a_real_directory")
        before = absolute_path.lstat()
    except _DiagnosticReadError:
        raise
    except OSError as exc:
        raise _DiagnosticReadError("path_unavailable_during_inspection") from exc
    if stat.S_ISLNK(before.st_mode):
        raise _DiagnosticReadError("final_component_is_symlink")
    if not stat.S_ISREG(before.st_mode):
        raise _DiagnosticReadError("entry_is_not_regular_file")

    flags = os.O_RDONLY | nofollow | nonblocking
    flags |= getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(absolute_path, flags)
    except OSError as exc:
        raise _DiagnosticReadError("safe_open_failed") from exc

    raw_descriptor: int | None = descriptor
    try:
        try:
            opened = os.fstat(descriptor)
        except OSError as exc:
            raise _DiagnosticReadError("descriptor_inspection_failed") from exc
        if not stat.S_ISREG(opened.st_mode):
            raise _DiagnosticReadError("opened_entry_is_not_regular_file")
        if _stat_identity(before) != _stat_identity(opened):
            raise _DiagnosticReadError("entry_identity_changed_during_open")
        stream = os.fdopen(descriptor, "rb", closefd=True)
        raw_descriptor = None
        with stream:
            yield stream, opened
    finally:
        if raw_descriptor is not None:
            os.close(raw_descriptor)


def _read_diagnostic_file(path: Path, *, allowed_root: Path, max_bytes: int) -> bytes:
    with _open_diagnostic_regular_file(path, allowed_root=allowed_root) as (
        stream,
        opened,
    ):
        if opened.st_size > max_bytes:
            raise _DiagnosticReadError("file_exceeds_diagnostic_read_limit")
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = stream.read(min(_READ_CHUNK_SIZE, max_bytes - total + 1))
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise _DiagnosticReadError("file_exceeds_diagnostic_read_limit")
            chunks.append(chunk)
        after = os.fstat(stream.fileno())
        if _stat_identity(opened) != _stat_identity(after) or total != opened.st_size:
            raise _DiagnosticReadError("file_changed_during_diagnostic_read")
        return b"".join(chunks)


def _fingerprint_diagnostic_file(
    path: Path,
    *,
    allowed_root: Path,
    max_bytes: int = _EXECUTABLE_READ_LIMIT,
) -> str:
    with _open_diagnostic_regular_file(path, allowed_root=allowed_root) as (
        stream,
        opened,
    ):
        if opened.st_size > max_bytes:
            raise _DiagnosticReadError("file_exceeds_diagnostic_fingerprint_limit")
        digest = hashlib.sha256()
        total = 0
        while True:
            chunk = stream.read(_READ_CHUNK_SIZE)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise _DiagnosticReadError("file_exceeds_diagnostic_fingerprint_limit")
            digest.update(chunk)
        after = os.fstat(stream.fileno())
        if _stat_identity(opened) != _stat_identity(after) or total != opened.st_size:
            raise _DiagnosticReadError("file_changed_during_diagnostic_fingerprint")
        return digest.hexdigest()


def _is_below(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _emit(payload: dict[str, object]) -> None:
    try:
        print(
            "VENVDIAG " + json.dumps(payload, sort_keys=True, ensure_ascii=True),
            flush=True,
        )
    except Exception:
        pass


def _parent_umask() -> str | None:
    try:
        for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
            if line.startswith("Umask:"):
                return f"{int(line.partition(':')[2].strip(), 8):04o}"
    except (OSError, ValueError):
        return None
    return None


def _child_umask_from_implementation() -> str | None:
    try:
        tree = ast.parse(inspect.getsource(deps._run))
    except (OSError, SyntaxError, TypeError):
        return None
    for call in ast.walk(tree):
        if not isinstance(call, ast.Call):
            continue
        function = call.func
        if not (
            isinstance(function, ast.Attribute)
            and function.attr == "Popen"
            and isinstance(function.value, ast.Name)
            and function.value.id == "subprocess"
        ):
            continue
        for keyword in call.keywords:
            if keyword.arg == "umask":
                value = ast.literal_eval(keyword.value)
                if type(value) is int and 0 <= value <= 0o777:
                    return f"{value:04o}"
    return None


def _linux_distribution() -> str:
    try:
        details = platform.freedesktop_os_release()
    except (OSError, AttributeError):
        return "unknown"
    name = details.get("NAME", "unknown")
    version = details.get("VERSION_ID", "unknown")
    safe_name = re.sub(r"[^A-Za-z0-9._ -]", "?", name)[:60]
    safe_version = re.sub(r"[^A-Za-z0-9._-]", "?", version)[:20]
    return f"{safe_name} {safe_version}"


def _git_version() -> str:
    executable = shutil.which("git")
    if executable is None:
        return "unavailable"
    try:
        result = subprocess.run(
            [executable, "--version"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
            env={"PATH": os.defpath, "LC_ALL": "C"},
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unavailable"
    match = re.fullmatch(rb"git version ([0-9A-Za-z.+-]+)\s*\n?", result.stdout)
    return (
        match.group(1).decode("ascii")
        if result.returncode == 0 and match
        else "unknown"
    )


def _mode(info: os.stat_result) -> str:
    return f"{stat.S_IMODE(info.st_mode):04o}"


def _effective_uid() -> int:
    get_euid = getattr(os, "geteuid", None)
    if not callable(get_euid):
        raise RuntimeError("effective UID is unavailable")
    return int(get_euid())


def _entry_type(info: os.stat_result) -> str:
    if stat.S_ISDIR(info.st_mode):
        return "directory"
    if stat.S_ISREG(info.st_mode):
        return "regular_file"
    if stat.S_ISLNK(info.st_mode):
        return "symlink"
    if stat.S_ISFIFO(info.st_mode):
        return "fifo"
    if stat.S_ISSOCK(info.st_mode):
        return "socket"
    if stat.S_ISCHR(info.st_mode):
        return "character_device"
    if stat.S_ISBLK(info.st_mode):
        return "block_device"
    return "unknown"


def _symlink_status(
    path: Path,
    relative: Path,
    environment: Path,
    base: Path,
    base_digest: str,
    aliases: set[str],
) -> tuple[str, bool]:
    try:
        target = path.resolve(strict=True)
    except (OSError, RuntimeError):
        return "broken_target", False
    if relative == Path("lib64") and target == environment / "lib":
        return "inside_environment", True
    if relative.parent == Path("bin") and relative.name in aliases:
        if target == base:
            return "approved_base_interpreter", True
        if (
            _is_below(target, environment)
            and target.parent == environment / "bin"
            and target.name in aliases
        ):
            try:
                permitted = (
                    _fingerprint_diagnostic_file(target, allowed_root=environment)
                    == base_digest
                )
            except _DiagnosticReadError as exc:
                if exc.reason == "entry_is_not_regular_file":
                    return "inside_environment_unapproved", False
                raise
            except OSError:
                permitted = False
            if permitted:
                return "inside_environment", True
    if target.is_relative_to(environment):
        return "inside_environment_unapproved", False
    return "outside_environment_unapproved", False


def _read_environment_configuration(
    config: Path, *, environment: Path
) -> dict[str, str]:
    contents = _read_diagnostic_file(
        config, allowed_root=environment, max_bytes=_CONFIG_READ_LIMIT
    )
    fields: dict[str, str] = {}
    for line in contents.decode("utf-8").splitlines():
        key, separator, value = line.partition("=")
        key = key.strip().lower()
        if not separator or key in fields:
            raise _DiagnosticReadError("configuration_format_invalid")
        fields[key] = value.strip()
    return fields


def _root_summary(
    environment: Path, effective_uid: int
) -> tuple[os.stat_result | None, bool]:
    try:
        info = environment.lstat()
    except OSError:
        return None, False
    safe = (
        stat.S_ISDIR(info.st_mode)
        and not stat.S_ISLNK(info.st_mode)
        and info.st_uid == effective_uid
        and stat.S_IMODE(info.st_mode) & 0o077 == 0
    )
    return info, safe


def _inspect_environment(
    environment: Path,
    base: Path,
    base_digest: str,
    version: tuple[int, int, int],
    venv_args: tuple[str, ...] | None,
) -> None:
    effective_uid = _effective_uid()
    root_info, root_owned_private = _root_summary(environment, effective_uid)
    aliases = {"python", "python3", f"python{version[0]}.{version[1]}"}
    pending = (
        [environment]
        if root_info is not None
        and stat.S_ISDIR(root_info.st_mode)
        and not stat.S_ISLNK(root_info.st_mode)
        else []
    )
    inspected = 1 if root_info is not None else 0
    violations: dict[str, dict[str, object]] = {}
    incomplete_inspections: list[dict[str, object]] = []
    scan_truncated = False
    scan_incomplete = False

    def record(relative: str, detail: dict[str, object]) -> None:
        existing = violations.get(relative)
        if existing is None:
            violations[relative] = detail
            return
        predicates = existing.setdefault("production_predicates", [])
        new_predicates = detail.get("production_predicates", [])
        if isinstance(predicates, list) and isinstance(new_predicates, list):
            predicates.extend(item for item in new_predicates if item not in predicates)

    if root_info is None:
        record(
            ".",
            {
                "relative_path": ".",
                "production_predicates": ["environment_root_must_be_statable"],
            },
        )
    else:
        root_predicates: list[str] = []
        if not stat.S_ISDIR(root_info.st_mode) or stat.S_ISLNK(root_info.st_mode):
            root_predicates.append("root_must_be_a_real_directory")
        if root_info.st_uid != effective_uid:
            root_predicates.append("root_owner_must_match_effective_uid")
        if stat.S_IMODE(root_info.st_mode) & 0o077:
            root_predicates.append("root_must_have_no_group_or_other_permissions")
        if root_predicates:
            record(
                ".",
                {
                    "relative_path": ".",
                    "entry_type": _entry_type(root_info),
                    "mode_octal": _mode(root_info),
                    "owner_matches_effective_uid": root_info.st_uid == effective_uid,
                    "group_write": bool(root_info.st_mode & stat.S_IWGRP),
                    "other_write": bool(root_info.st_mode & stat.S_IWOTH),
                    "is_symlink": stat.S_ISLNK(root_info.st_mode),
                    "symlink_destination_class": (
                        _symlink_status(
                            environment,
                            Path("."),
                            environment,
                            base,
                            base_digest,
                            aliases,
                        )[0]
                        if stat.S_ISLNK(root_info.st_mode)
                        else None
                    ),
                    "symlink_permitted": (
                        False if stat.S_ISLNK(root_info.st_mode) else None
                    ),
                    "production_predicates": root_predicates,
                },
            )
    while pending:
        directory = pending.pop()
        try:
            with os.scandir(directory) as entries:
                children = list(entries)
        except OSError as exc:
            scan_incomplete = True
            record(
                ".",
                {
                    "relative_path": ".",
                    "production_predicates": ["directory_enumeration_failed"],
                    "exception_type": type(exc).__name__,
                },
            )
            continue
        for child in children:
            if inspected >= _ENTRY_LIMIT:
                scan_truncated = True
                pending.clear()
                break
            inspected += 1
            path = Path(child.path)
            relative = path.relative_to(environment)
            try:
                info = path.lstat()
            except OSError as exc:
                scan_incomplete = True
                record(
                    relative.as_posix(),
                    {
                        "relative_path": relative.as_posix(),
                        "production_predicates": ["lstat_failed"],
                        "exception_type": type(exc).__name__,
                    },
                )
                continue

            entry_type = _entry_type(info)
            owned = info.st_uid == effective_uid
            group_write = bool(info.st_mode & stat.S_IWGRP)
            other_write = bool(info.st_mode & stat.S_IWOTH)
            predicates: list[str] = []
            destination_class: str | None = None
            symlink_permitted: bool | None = None
            if not owned:
                predicates.append("entry_owner_must_match_effective_uid")

            if stat.S_ISLNK(info.st_mode):
                try:
                    destination_class, symlink_permitted = _symlink_status(
                        path, relative, environment, base, base_digest, aliases
                    )
                except _DiagnosticReadError as exc:
                    destination_class = "target_inspection_incomplete"
                    symlink_permitted = None
                    incomplete_inspections.append(
                        {
                            "relative_path": relative.as_posix(),
                            "entry_type": entry_type,
                            "mode_octal": _mode(info),
                            "owner_matches_effective_uid": owned,
                            "group_write": group_write,
                            "other_write": other_write,
                            "is_symlink": True,
                            "symlink_destination_class": destination_class,
                            "symlink_permitted": None,
                            "diagnostic_issue": exc.reason,
                            "production_predicate_status": "not_determined",
                        }
                    )
                if symlink_permitted is False:
                    predicates.append("symlink_must_match_one_explicit_allowance")
            else:
                if group_write:
                    predicates.append("entry_must_not_be_group_writable")
                if other_write:
                    predicates.append("entry_must_not_be_other_writable")
                if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
                    predicates.append("entry_must_be_regular_file_or_directory")
                if stat.S_ISDIR(info.st_mode):
                    pending.append(path)

            if predicates:
                record(
                    relative.as_posix(),
                    {
                        "relative_path": relative.as_posix(),
                        "entry_type": entry_type,
                        "mode_octal": _mode(info),
                        "owner_matches_effective_uid": owned,
                        "group_write": group_write,
                        "other_write": other_write,
                        "is_symlink": stat.S_ISLNK(info.st_mode),
                        "symlink_destination_class": destination_class,
                        "symlink_permitted": symlink_permitted,
                        "production_predicates": predicates,
                    },
                )

    config = environment / "pyvenv.cfg"
    fields: dict[str, str] | None = None
    try:
        config_info = config.lstat()
        config_valid = stat.S_ISREG(config_info.st_mode) and not stat.S_ISLNK(
            config_info.st_mode
        )
        if config_valid:
            fields = _read_environment_configuration(config, environment=environment)
            config_valid = (
                fields.get("include-system-site-packages", "").lower() == "false"
            )
            home = Path(fields.get("home", ""))
            config_valid = (
                config_valid and home.is_absolute() and home.resolve() == base.parent
            )
        else:
            record(
                "pyvenv.cfg",
                {
                    "relative_path": "pyvenv.cfg",
                    "entry_type": _entry_type(config_info),
                    "mode_octal": _mode(config_info),
                    "owner_matches_effective_uid": (
                        config_info.st_uid == effective_uid
                    ),
                    "group_write": bool(config_info.st_mode & stat.S_IWGRP),
                    "other_write": bool(config_info.st_mode & stat.S_IWOTH),
                    "is_symlink": stat.S_ISLNK(config_info.st_mode),
                    "production_predicates": ["pyvenv_cfg_must_be_regular_file"],
                },
            )
    except _DiagnosticReadError as exc:
        config_valid = False
        if exc.reason == "configuration_format_invalid":
            record(
                "pyvenv.cfg",
                {
                    "relative_path": "pyvenv.cfg",
                    "production_predicates": ["pyvenv_cfg_format_must_be_valid"],
                },
            )
        else:
            incomplete_inspections.append(
                {
                    "relative_path": "pyvenv.cfg",
                    "diagnostic_issue": exc.reason,
                    "production_predicate_status": "not_determined",
                }
            )
    except UnicodeError:
        config_valid = False
        record(
            "pyvenv.cfg",
            {
                "relative_path": "pyvenv.cfg",
                "production_predicates": ["configuration_must_be_valid_utf8"],
            },
        )
    except FileNotFoundError:
        config_valid = False
        record(
            "pyvenv.cfg",
            {
                "relative_path": "pyvenv.cfg",
                "production_predicates": ["pyvenv_cfg_must_exist"],
            },
        )
    except (OSError, RuntimeError):
        config_valid = False
        incomplete_inspections.append(
            {
                "relative_path": "pyvenv.cfg",
                "diagnostic_issue": "configuration_inspection_failed",
                "production_predicate_status": "not_determined",
            }
        )
    if not config_valid and fields is not None:
        record(
            "pyvenv.cfg",
            {
                "relative_path": "pyvenv.cfg",
                "production_predicates": [
                    "environment_configuration_requires_regular_file_private_sites_and_base_home"
                ],
            },
        )

    executable = environment / "bin" / "python"
    try:
        executable_info = executable.lstat()
        executable_symlink = stat.S_ISLNK(executable_info.st_mode)
        executable_link_permitted = True
        executable_scope = environment
        if executable_symlink:
            destination, executable_link_permitted = _symlink_status(
                executable,
                Path("bin/python"),
                environment,
                base,
                base_digest,
                aliases,
            )
            if destination == "approved_base_interpreter":
                executable_scope = base.parent
            else:
                executable = executable.resolve(strict=True)
                if not _is_below(executable, environment):
                    executable_link_permitted = False
        executable_valid = (
            executable_link_permitted
            and executable.is_file()
            and os.access(executable, os.X_OK)
        )
        if executable_valid:
            executable_valid = (
                _fingerprint_diagnostic_file(executable, allowed_root=executable_scope)
                == base_digest
            )
    except _DiagnosticReadError as exc:
        executable_valid = False
        if exc.reason not in {
            "entry_is_not_regular_file",
            "final_component_is_symlink",
            "opened_entry_is_not_regular_file",
        }:
            incomplete_inspections.append(
                {
                    "relative_path": "bin/python",
                    "diagnostic_issue": exc.reason,
                    "production_predicate_status": "not_determined",
                }
            )
    except (OSError, RuntimeError):
        executable_valid = False
        incomplete_inspections.append(
            {
                "relative_path": "bin/python",
                "diagnostic_issue": "executable_inspection_failed",
                "production_predicate_status": "not_determined",
            }
        )
    if not executable_valid and not any(
        item.get("relative_path") == "bin/python" for item in incomplete_inspections
    ):
        record(
            "bin/python",
            {
                "relative_path": "bin/python",
                "production_predicates": [
                    "environment_python_must_exist_be_executable_and_match_base_fingerprint"
                ],
            },
        )

    creation_uses_venv = venv_args is not None and venv_args[:2] == ("-m", "venv")
    violations_list = list(violations.values())
    _emit(
        {
            "event": "environment_summary",
            "python_version": platform.python_version(),
            "git_version": _git_version(),
            "linux_distribution": _linux_distribution(),
            "parent_process_umask": _parent_umask(),
            "configured_venv_child_umask": _child_umask_from_implementation(),
            "child_umask_independently_observed": False,
            "venv_creation_stage": "venv_creation_subprocess",
            "venv_args_captured": venv_args is not None,
            "venv_args_use_copies": (
                "--copies" in venv_args if venv_args is not None else None
            ),
            "venv_args_use_symlinks": (
                "--symlinks" in venv_args if venv_args is not None else None
            ),
            "venv_creation_uses_default_pip_bootstrap": (
                creation_uses_venv and "--without-pip" not in (venv_args or ())
                if venv_args is not None
                else None
            ),
            "ensurepip_available_in_selected_runtime": (
                importlib.util.find_spec("ensurepip") is not None
            ),
            "environment_root_mode_octal": _mode(root_info) if root_info else None,
            "environment_root_owner_matches_effective_uid": (
                root_info.st_uid == effective_uid if root_info else None
            ),
            "environment_root_owned_private": root_owned_private,
            "entries_inspected": inspected,
            "violating_entries_observed": len(violations_list),
            "entry_diagnostic_result": (
                "scan_incomplete"
                if scan_truncated or scan_incomplete or incomplete_inspections
                else (
                    "violations_found"
                    if violations_list
                    else "no_offending_entry_identified"
                )
            ),
            "entry_scan_truncated": scan_truncated,
            "entry_scan_incomplete": scan_incomplete,
            "details_truncated": len(violations) > _DETAIL_LIMIT,
            "incomplete_inspections": len(incomplete_inspections),
            "incomplete_details_truncated": len(incomplete_inspections) > _DETAIL_LIMIT,
            "production_filesystem_predicates": [
                "root_is_owned_real_directory_with_no_group_or_other_permissions",
                "entry_owner_matches_effective_uid",
                "entries_are_regular_files_or_directories",
                "entries_are_not_group_or_other_writable",
                "only_explicit_python_aliases_or_lib64_symlink_are_permitted",
                "python_alias_targets_match_base_interpreter_fingerprint",
                "pyvenv_cfg_is_regular_and_disables_system_site_packages",
                "pyvenv_cfg_home_matches_base_interpreter_parent",
                "bin_python_exists_is_executable_and_matches_base_fingerprint",
                "runtime_probe_checks_prefix_version_implementation_abi_and_pip_paths",
            ],
        }
    )
    for detail in violations_list[:_DETAIL_LIMIT]:
        detail["event"] = "violating_entry"
        _emit(detail)
    for detail in incomplete_inspections[:_DETAIL_LIMIT]:
        detail["event"] = "incomplete_inspection"
        _emit(detail)
    if scan_truncated:
        _emit(
            {"event": "diagnostic_limit", "limit": _ENTRY_LIMIT, "scan": "incomplete"}
        )


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Iterator[None]:
    if os.environ.get(_OPT_IN) != "1" or item.nodeid != _TARGET_NODE:
        yield
        return

    original = deps._check_environment
    original_run = deps._run
    venv_arguments: tuple[str, ...] | None = None

    def observe_run(
        python: Path,
        args: tuple[str, ...],
        workspace: Path,
        timeout: float,
        stage: str,
        *,
        supervisor: deps._WriterSupervisor,
        capture: bool = False,
    ) -> bytes:
        nonlocal venv_arguments
        if stage == "venv_creation":
            venv_arguments = args
        return original_run(
            python,
            args,
            workspace,
            timeout,
            stage,
            supervisor=supervisor,
            capture=capture,
        )

    def observe_then_validate(
        environment: Path,
        base: Path,
        base_digest: str,
        base_probe: dict[str, object],
        version: tuple[int, int, int],
        supervisor: deps._WriterSupervisor,
    ) -> Path:
        try:
            _inspect_environment(
                environment, base, base_digest, version, venv_arguments
            )
        except Exception as exc:
            _emit(
                {
                    "event": "inspection_error",
                    "inspection_status": "incomplete",
                    "exception_type": type(exc).__name__,
                    "detail": "diagnostic inspection failed; production validator will still run",
                }
            )
        try:
            result = original(
                environment, base, base_digest, base_probe, version, supervisor
            )
        except BaseException as exc:
            category = (
                exc.category
                if isinstance(exc, PreparationError)
                else type(exc).__name__
            )
            _emit(
                {
                    "event": "production_validator_result",
                    "outcome": "raised",
                    "category": category,
                }
            )
            raise
        _emit({"event": "production_validator_result", "outcome": "passed"})
        return result

    deps._check_environment = observe_then_validate
    deps._run = observe_run
    _emit({"event": "diagnostic_enabled", "test_node_id": _TARGET_NODE})
    try:
        yield
    finally:
        deps._check_environment = original
        deps._run = original_run
