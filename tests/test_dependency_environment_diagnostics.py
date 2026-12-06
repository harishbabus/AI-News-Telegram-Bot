"""Temporary safety regressions for the Linux venv diagnostic helper."""

from __future__ import annotations

import errno
import hashlib
import os
import subprocess
import sys
from collections.abc import Generator
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from scripts import prepare_dependencies as deps
from scripts.prepare_release import PreparationError
from tests import dependency_environment_diagnostics as diagnostic

_LINUX = pytest.mark.skipif(sys.platform != "linux", reason="requires Linux file flags")


def _run_bounded_child(source: str, root: Path) -> None:
    try:
        result = subprocess.run(
            [sys.executable, "-c", source, str(root)],
            cwd=Path(__file__).resolve().parents[1],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
            check=False,
        )
    except subprocess.TimeoutExpired:
        pytest.fail("isolated diagnostic probe exceeded its bounded timeout")
    assert result.returncode == 0, "isolated diagnostic probe failed"
    assert result.stdout.strip() == "PASS", "isolated diagnostic probe failed"


@_LINUX
def test_safe_read_regular_file_returns_bytes_and_closes_descriptor(
    tmp_path: Path,
) -> None:
    file_path = tmp_path / "regular.bin"
    expected = b"trusted synthetic bytes"
    file_path.write_bytes(expected)
    with diagnostic._open_diagnostic_regular_file(file_path, allowed_root=tmp_path) as (
        stream,
        _,
    ):
        descriptor = stream.fileno()
    assert (
        diagnostic._read_diagnostic_file(
            file_path, allowed_root=tmp_path, max_bytes=128
        )
        == expected
    )
    assert (
        diagnostic._fingerprint_diagnostic_file(file_path, allowed_root=tmp_path)
        == hashlib.sha256(expected).hexdigest()
    )
    with pytest.raises(OSError) as error:
        os.fstat(descriptor)
    assert error.value.errno == errno.EBADF


@_LINUX
def test_safe_read_direct_fifo_rejects_without_waiting_for_writer(
    tmp_path: Path,
) -> None:
    _run_bounded_child(
        """
import os, sys
from pathlib import Path
from tests import dependency_environment_diagnostics as d
root = Path(sys.argv[1])
fifo = root / 'read.fifo'
os.mkfifo(fifo)
try:
    d._read_diagnostic_file(fifo, allowed_root=root, max_bytes=64)
except d._DiagnosticReadError as exc:
    assert exc.reason == 'entry_is_not_regular_file'
    print('PASS')
else:
    raise AssertionError('FIFO was accepted')
""",
        tmp_path,
    )


@_LINUX
def test_interpreter_alias_resolving_to_fifo_is_not_fingerprinted(
    tmp_path: Path,
) -> None:
    _run_bounded_child(
        """
import os, sys
from pathlib import Path
from tests import dependency_environment_diagnostics as d
root = Path(sys.argv[1])
environment = root / 'environment'
(environment / 'bin').mkdir(parents=True)
fifo = environment / 'bin' / 'python3.12'
os.mkfifo(fifo)
(environment / 'bin' / 'python').symlink_to('python3.12')
base = root / 'base-python'
base.write_bytes(b'base')
original_open = os.open
opened = []
def observe_open(*args, **kwargs):
    opened.append(args[0])
    return original_open(*args, **kwargs)
os.open = observe_open
try:
    status = d._symlink_status(
        environment / 'bin' / 'python', Path('bin/python'), environment,
        base, '0' * 64, {'python', 'python3', 'python3.12'}
    )
finally:
    os.open = original_open
assert status == ('inside_environment_unapproved', False)
assert not opened, 'non-regular target reached open'
print('PASS')
""",
        tmp_path,
    )


@_LINUX
def test_interpreter_alias_does_not_open_external_basename_match(
    tmp_path: Path,
) -> None:
    environment = tmp_path / "environment"
    (environment / "bin").mkdir(parents=True)
    external = tmp_path / "external"
    external.mkdir()
    target = external / "python3.12"
    target.write_bytes(b"external file")
    alias = environment / "bin" / "python"
    alias.symlink_to(target)
    base = tmp_path / "base-python"
    base.write_bytes(b"base")
    original_open = os.open
    opened: list[object] = []

    def observe_open(
        path: str | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        opened.append(path)
        return original_open(path, flags, mode, dir_fd=dir_fd)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(os, "open", observe_open)
        status = diagnostic._symlink_status(
            alias,
            Path("bin/python"),
            environment,
            base,
            "0" * 64,
            {"python", "python3", "python3.12"},
        )
    assert status == ("outside_environment_unapproved", False)
    assert not opened


@_LINUX
def test_configuration_fifo_is_rejected_without_waiting_for_writer(
    tmp_path: Path,
) -> None:
    _run_bounded_child(
        """
import os, sys
from pathlib import Path
from tests import dependency_environment_diagnostics as d
root = Path(sys.argv[1])
fifo = root / 'pyvenv.cfg'
os.mkfifo(fifo)
try:
    d._read_environment_configuration(fifo, environment=root)
except d._DiagnosticReadError as exc:
    assert exc.reason == 'entry_is_not_regular_file'
    print('PASS')
else:
    raise AssertionError('FIFO configuration was accepted')
""",
        tmp_path,
    )


@_LINUX
def test_fifo_replacement_after_lstat_is_nonblocking_and_closes_descriptor(
    tmp_path: Path,
) -> None:
    _run_bounded_child(
        """
import errno, os, sys
from pathlib import Path
from tests import dependency_environment_diagnostics as d
root = Path(sys.argv[1])
target = root / 'target'
target.write_bytes(b'initial regular file')
original_open = os.open
descriptors = []
def replace_then_open(path, flags, *args, **kwargs):
    if Path(path) == target:
        target.unlink()
        os.mkfifo(target)
        descriptor = original_open(path, flags, *args, **kwargs)
        descriptors.append(descriptor)
        return descriptor
    return original_open(path, flags, *args, **kwargs)
os.open = replace_then_open
try:
    try:
        d._read_diagnostic_file(target, allowed_root=root, max_bytes=64)
    except d._DiagnosticReadError as exc:
        assert exc.reason == 'opened_entry_is_not_regular_file'
    else:
        raise AssertionError('replacement FIFO was accepted')
finally:
    os.open = original_open
assert len(descriptors) == 1
try:
    os.fstat(descriptors[0])
except OSError as exc:
    assert exc.errno == errno.EBADF
else:
    raise AssertionError('rejected FIFO descriptor remained open')
print('PASS')
""",
        tmp_path,
    )


@_LINUX
def test_regular_file_replacement_after_lstat_is_rejected(tmp_path: Path) -> None:
    target = tmp_path / "target"
    held = tmp_path / "held-original"
    target.write_bytes(b"original")
    original_open = os.open
    descriptors: list[int] = []

    def replace_then_open(
        path: str | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        if Path(path) == target:
            target.replace(held)
            target.write_bytes(b"replacement")
        descriptor = original_open(path, flags, mode, dir_fd=dir_fd)
        descriptors.append(descriptor)
        return descriptor

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(os, "open", replace_then_open)
        with pytest.raises(diagnostic._DiagnosticReadError) as error:
            diagnostic._read_diagnostic_file(
                target, allowed_root=tmp_path, max_bytes=64
            )
    assert error.value.reason == "entry_identity_changed_during_open"
    assert len(descriptors) == 1
    with pytest.raises(OSError) as closed:
        os.fstat(descriptors[0])
    assert closed.value.errno == errno.EBADF


@_LINUX
def test_safe_read_rejects_unexpected_final_symlink(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.write_bytes(b"target")
    link = tmp_path / "link"
    link.symlink_to(target.name)
    with pytest.raises(diagnostic._DiagnosticReadError) as error:
        diagnostic._read_diagnostic_file(link, allowed_root=tmp_path, max_bytes=64)
    assert error.value.reason == "final_component_is_symlink"


@_LINUX
def test_configuration_read_rejects_oversized_file_without_partial_result(
    tmp_path: Path,
) -> None:
    config = tmp_path / "pyvenv.cfg"
    config.write_bytes(b"x" * (diagnostic._CONFIG_READ_LIMIT + 1))
    with pytest.raises(diagnostic._DiagnosticReadError) as error:
        diagnostic._read_environment_configuration(config, environment=tmp_path)
    assert error.value.reason == "file_exceeds_diagnostic_read_limit"


@_LINUX
def test_executable_fingerprint_limit_never_returns_partial_digest(
    tmp_path: Path,
) -> None:
    executable = tmp_path / "executable"
    executable.write_bytes(b"x" * 65)
    with pytest.raises(diagnostic._DiagnosticReadError) as error:
        diagnostic._fingerprint_diagnostic_file(
            executable, allowed_root=tmp_path, max_bytes=64
        )
    assert error.value.reason == "file_exceeds_diagnostic_fingerprint_limit"


@pytest.mark.parametrize("configuration_kind", ["missing", "directory"])
def test_inspection_emits_prior_findings_without_unavailable_config_fields(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    configuration_kind: str,
) -> None:
    environment = tmp_path / "environment"
    (environment / "bin").mkdir(parents=True)
    base = tmp_path / "base-python"
    base.write_bytes(b"synthetic base interpreter")
    (environment / "bin" / "python").write_bytes(base.read_bytes())
    (environment / "unrelated-entry").write_bytes(b"synthetic")
    config = environment / "pyvenv.cfg"
    if configuration_kind == "directory":
        config.mkdir()

    events: list[dict[str, object]] = []
    monkeypatch.setattr(
        diagnostic, "_effective_uid", lambda: environment.stat().st_uid + 1
    )
    monkeypatch.setattr(diagnostic, "_emit", events.append)
    monkeypatch.setattr(diagnostic, "_git_version", lambda: "synthetic")
    monkeypatch.setattr(diagnostic, "_linux_distribution", lambda: "synthetic")
    monkeypatch.setattr(diagnostic, "_parent_umask", lambda: None)
    monkeypatch.setattr(diagnostic, "_child_umask_from_implementation", lambda: None)
    monkeypatch.setattr(os, "access", lambda *_args: False)

    diagnostic._inspect_environment(
        environment,
        base,
        hashlib.sha256(base.read_bytes()).hexdigest(),
        (3, 12, 0),
        ("-m", "venv"),
    )

    emitted = [detail for detail in events if detail.get("event") == "violating_entry"]
    paths = {detail.get("relative_path") for detail in emitted}
    assert "." in paths
    assert "unrelated-entry" in paths
    config_detail = next(
        detail for detail in emitted if detail.get("relative_path") == "pyvenv.cfg"
    )
    predicates = config_detail.get("production_predicates")
    assert isinstance(predicates, list)
    if configuration_kind == "missing":
        assert "pyvenv_cfg_must_exist" in predicates
        assert "entry_type" not in config_detail
    else:
        assert config_detail.get("entry_type") == "directory"
        assert "pyvenv_cfg_must_be_regular_file" in predicates
    assert not any("field" in str(predicate) for predicate in predicates)
    summary = next(
        event for event in events if event.get("event") == "environment_summary"
    )
    assert summary["entry_diagnostic_result"] == "violations_found"


@pytest.mark.parametrize("validator_raises", [False, True])
def test_inspection_failure_preserves_original_validator_outcome(
    monkeypatch: pytest.MonkeyPatch, validator_raises: bool
) -> None:
    monkeypatch.setenv(diagnostic._OPT_IN, "1")

    def fail_inspection(*args: object, **kwargs: object) -> None:
        raise diagnostic._DiagnosticReadError("synthetic_diagnostic_read_rejection")

    marker = object()
    original_error = PreparationError("environment_path_unsafe")
    calls = 0

    def original_validator(*args: object, **kwargs: object) -> object:
        nonlocal calls
        calls += 1
        if validator_raises:
            raise original_error
        return marker

    original_run = deps._run
    monkeypatch.setattr(diagnostic, "_inspect_environment", fail_inspection)
    monkeypatch.setattr(deps, "_check_environment", original_validator)
    item = cast(pytest.Item, SimpleNamespace(nodeid=diagnostic._TARGET_NODE))
    hook = cast(Generator[None, None, None], diagnostic.pytest_runtest_call(item))
    next(hook)
    try:
        arguments: tuple[
            Path,
            Path,
            str,
            dict[str, object],
            tuple[int, int, int],
            deps._WriterSupervisor,
        ] = (
            Path("environment"),
            Path("base"),
            "fingerprint",
            {},
            (3, 12, 0),
            cast(deps._WriterSupervisor, object()),
        )
        if validator_raises:
            with pytest.raises(PreparationError) as error:
                deps._check_environment(*arguments)
            assert error.value is original_error
        else:
            result = deps._check_environment(*arguments)
            assert result is marker
    finally:
        hook.close()
    assert calls == 1
    assert deps._check_environment is original_validator
    assert deps._run is original_run
