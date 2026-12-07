"""Platform-independent validation for exact commit identifiers."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts import prepare_release as release_module
from scripts.prepare_release import (
    PreparationError,
    _canonical_sha,
    _git,
    _manifest_fingerprint,
    _read_runtime_manifest_blob,
    _tree_entries,
    _write_tree,
)
from tests.git_fixture import (
    configure_promisor,
    git,
    remove_loose_object,
    snapshot_repository,
)


@pytest.mark.parametrize(
    "invalid_sha",
    [
        "",
        "a" * 39,
        "a" * 41,
        "main",
        "HEAD",
        "../" + "a" * 40,
        "a" * 39 + "g",
        " " + "a" * 40,
    ],
)
def test_rejects_non_full_or_expression_commit_identifiers(invalid_sha: str) -> None:
    with pytest.raises(PreparationError, match="invalid_full_commit_sha"):
        _canonical_sha(invalid_sha)


def test_uppercase_full_sha_is_canonicalized_to_lowercase() -> None:
    expected = "a" * 40

    assert _canonical_sha(expected.upper()) == expected


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is required.")
def test_git_object_materialization_uses_commit_files_only(tmp_path: Path) -> None:
    repository = tmp_path / "source"
    repository.mkdir()

    git(repository, "init", "--quiet", "--template=")
    git(repository, "config", "user.name", "Synthetic Test")
    git(repository, "config", "user.email", "synthetic@example.invalid")
    tracked = repository / "tracked file.txt"
    tracked.write_text("committed value\n", encoding="utf-8")
    git(repository, "add", "--", "tracked file.txt")
    git(repository, "commit", "--quiet", "-m", "synthetic source")
    commit_sha = git(repository, "rev-parse", "HEAD")
    tracked.write_text("uncommitted value\n", encoding="utf-8")
    (repository / "untracked.txt").write_text("not committed\n", encoding="utf-8")
    status_before = git(repository, "status", "--porcelain")

    candidate = tmp_path / "candidate"
    candidate.mkdir()
    entries = _tree_entries(repository, commit_sha)
    _write_tree(repository, entries, candidate)

    assert (candidate / "tracked file.txt").read_text() == "committed value\n"
    assert not (candidate / "untracked.txt").exists()
    assert git(repository, "status", "--porcelain") == status_before


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is required.")
@pytest.mark.parametrize("kind", ["blob", "tree", "commit"])
def test_missing_promised_object_fails_locally(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    repository = tmp_path / "source"
    repository.mkdir()
    git(repository, "init", "--quiet", "--template=")
    git(repository, "config", "user.name", "Synthetic Test")
    git(repository, "config", "user.email", "synthetic@example.invalid")
    (repository / "tracked").write_bytes(b"synthetic")
    git(repository, "add", "--", "tracked")
    git(repository, "commit", "-qm", "fixture")
    oid = git(
        repository,
        "rev-parse",
        {"blob": "HEAD:tracked", "tree": "HEAD^{tree}", "commit": "HEAD"}[kind],
    )
    configure_promisor(repository)
    assert _git(repository, "cat-file", "-t", oid).strip() == kind.encode()
    remove_loose_object(repository, oid)
    before = snapshot_repository(repository)

    # Negative control. The only allowed transport invokes a local Git command.
    trace = tmp_path / "negative.trace"
    environment = {
        k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")
    }
    environment.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_ALLOW_PROTOCOL="ext",
        GIT_TERMINAL_PROMPT="0",
        GIT_TRACE=str(trace),
    )
    result = subprocess.run(
        ["git", "-C", str(repository), "cat-file", "-t", oid],
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=15,
        check=False,
    )
    assert result.returncode != 0
    marker = tmp_path / "synthetic-secret-marker"
    assert (marker / "HEAD").is_file()
    marker.rename(tmp_path / "negative-control-marker")
    assert snapshot_repository(repository) == before

    protected_trace = tmp_path / "protected.trace"
    overrides = {
        "GIT_NO_LAZY_FETCH": "0",
        "GIT_ALLOW_PROTOCOL": "ext",
        "GIT_TERMINAL_PROMPT": "1",
        "GIT_TRACE": str(protected_trace),
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "protocol.ext.allow",
        "GIT_CONFIG_VALUE_0": "always",
    }
    for key, value in overrides.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(PreparationError, match="^git_operation_failed$") as error:
        _git(repository, "cat-file", "-t", oid)
    assert "synthetic-secret" not in str(error.value)
    if kind == "blob":
        with pytest.raises(
            PreparationError, match="^runtime_manifest_object_unavailable$"
        ):
            _read_runtime_manifest_blob(repository, oid)
    assert not protected_trace.exists()
    assert not marker.exists()
    assert snapshot_repository(repository) == before
    assert all(os.environ[key] == value for key, value in overrides.items())


def test_bounded_runtime_blob_preserves_bytes_and_fingerprint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = b"requests==2.34.2\n"
    object_id = "a" * 40
    calls: list[tuple[str, ...]] = []

    def fake_git(_repository: Path, *arguments: str) -> bytes:
        calls.append(arguments)
        if arguments[1:3] == ("-t", object_id):
            return b"blob\n"
        if arguments[1:3] == ("-s", object_id):
            return f"{len(content)}\n".encode("ascii")
        if arguments[1:3] == ("blob", object_id):
            return content
        raise AssertionError("Unexpected Git command")

    monkeypatch.setattr(release_module, "_git", fake_git)
    assert _read_runtime_manifest_blob(tmp_path, object_id) == content
    entry = release_module._TreeEntry("100644", "blob", object_id, "requirements.txt")
    digest = hashlib.sha256()
    digest.update(b"requirements.txt\0")
    digest.update(content)
    digest.update(b"\0")
    assert _manifest_fingerprint(tmp_path, [entry]) == digest.hexdigest()
    assert calls.count(("cat-file", "blob", object_id)) == 2


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is required.")
def test_runtime_manifest_blob_reads_exact_committed_git_object(
    tmp_path: Path,
) -> None:
    repository = tmp_path / "source"
    repository.mkdir()
    git(repository, "init", "--quiet", "--template=")
    git(repository, "config", "user.name", "Synthetic Test")
    git(repository, "config", "user.email", "synthetic@example.invalid")
    expected = b"requests==2.34.2\n"
    (repository / "requirements.txt").write_bytes(expected)
    git(repository, "add", "--", "requirements.txt")
    git(repository, "commit", "-qm", "runtime manifest")
    object_id = git(repository, "rev-parse", "HEAD:requirements.txt")
    entries = _tree_entries(repository, git(repository, "rev-parse", "HEAD"))

    assert _read_runtime_manifest_blob(repository, object_id) == expected
    assert (
        _manifest_fingerprint(repository, entries)
        == hashlib.sha256(b"requirements.txt\0" + expected + b"\0").hexdigest()
    )
    destination = tmp_path / "candidate"
    destination.mkdir()
    _write_tree(repository, entries, destination)
    release_module._verify_materialized_source(repository, destination, entries)
    assert (destination / "requirements.txt").read_bytes() == expected


def test_runtime_blob_at_size_limit_is_read_in_full(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = b"x" * release_module._RUNTIME_MANIFEST_LIMIT
    object_id = "b" * 40

    def fake_git(_repository: Path, *arguments: str) -> bytes:
        if arguments[1:3] == ("-t", object_id):
            return b"blob\n"
        if arguments[1:3] == ("-s", object_id):
            return f"{len(content)}\n".encode("ascii")
        if arguments[1:3] == ("blob", object_id):
            return content
        raise AssertionError("Unexpected Git command")

    monkeypatch.setattr(release_module, "_git", fake_git)
    assert _read_runtime_manifest_blob(tmp_path, object_id) == content


def test_oversized_runtime_blob_is_rejected_before_content_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    object_id = "c" * 40
    calls: list[tuple[str, ...]] = []

    def fake_git(_repository: Path, *arguments: str) -> bytes:
        calls.append(arguments)
        if arguments[1:3] == ("-t", object_id):
            return b"blob\n"
        if arguments[1:3] == ("-s", object_id):
            return f"{release_module._RUNTIME_MANIFEST_LIMIT + 1}\n".encode()
        raise AssertionError("Oversized content retrieval must not run")

    monkeypatch.setattr(release_module, "_git", fake_git)
    with pytest.raises(PreparationError, match="^runtime_manifest_oversized$"):
        _read_runtime_manifest_blob(tmp_path, object_id)
    assert calls == [("cat-file", "-t", object_id), ("cat-file", "-s", object_id)]


def test_runtime_blob_rejects_oversized_size_metadata_without_integer_conversion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    object_id = "2" * 40

    def fake_git(_repository: Path, *arguments: str) -> bytes:
        if arguments[1:3] == ("-t", object_id):
            return b"blob\n"
        if arguments[1:3] == ("-s", object_id):
            return b"9" * 5000 + b"\n"
        raise AssertionError("Oversized content retrieval must not run")

    monkeypatch.setattr(release_module, "_git", fake_git)
    with pytest.raises(PreparationError, match="^runtime_manifest_oversized$"):
        _read_runtime_manifest_blob(tmp_path, object_id)


def test_runtime_blob_rejects_invalid_object_id(tmp_path: Path) -> None:
    with pytest.raises(PreparationError, match="^runtime_manifest_object_invalid$"):
        _read_runtime_manifest_blob(tmp_path, "HEAD:requirements.txt")


def test_runtime_blob_rejects_non_blob_object_type(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    object_id = "d" * 40
    calls: list[tuple[str, ...]] = []

    def fake_git(_repository: Path, *arguments: str) -> bytes:
        calls.append(arguments)
        return b"tree\n"

    monkeypatch.setattr(release_module, "_git", fake_git)
    with pytest.raises(
        PreparationError, match="^runtime_manifest_object_type_invalid$"
    ):
        _read_runtime_manifest_blob(tmp_path, object_id)
    assert calls == [("cat-file", "-t", object_id)]


@pytest.mark.parametrize("size_output", [b"", b"-1\n", b"01\n", b"1 \n"])
def test_runtime_blob_rejects_malformed_size_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, size_output: bytes
) -> None:
    object_id = "e" * 40

    def fake_git(_repository: Path, *arguments: str) -> bytes:
        if arguments[1:3] == ("-t", object_id):
            return b"blob\n"
        if arguments[1:3] == ("-s", object_id):
            return size_output
        raise AssertionError("Content must not be retrieved for malformed size")

    monkeypatch.setattr(release_module, "_git", fake_git)
    with pytest.raises(
        PreparationError, match="^runtime_manifest_object_size_invalid$"
    ):
        _read_runtime_manifest_blob(tmp_path, object_id)


def test_runtime_blob_rejects_declared_actual_length_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    object_id = "f" * 40

    def fake_git(_repository: Path, *arguments: str) -> bytes:
        if arguments[1:3] == ("-t", object_id):
            return b"blob\n"
        if arguments[1:3] == ("-s", object_id):
            return b"4\n"
        if arguments[1:3] == ("blob", object_id):
            return b"abc"
        raise AssertionError("Unexpected Git command")

    monkeypatch.setattr(release_module, "_git", fake_git)
    with pytest.raises(
        PreparationError, match="^runtime_manifest_object_size_mismatch$"
    ):
        _read_runtime_manifest_blob(tmp_path, object_id)


@pytest.mark.parametrize("failed_stage", ["type", "size", "content"])
def test_runtime_blob_sanitizes_git_command_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failed_stage: str
) -> None:
    object_id = "1" * 40

    def fake_git(_repository: Path, *arguments: str) -> bytes:
        if (
            failed_stage == "type"
            or (failed_stage == "size" and arguments[1] == "-s")
            or (failed_stage == "content" and arguments[1] == "blob")
        ):
            raise PreparationError("synthetic_git_error_with_private_path")
        if arguments[1] == "-t":
            return b"blob\n"
        if arguments[1] == "-s":
            return b"1\n"
        return b"x"

    monkeypatch.setattr(release_module, "_git", fake_git)
    with pytest.raises(
        PreparationError, match="^runtime_manifest_object_unavailable$"
    ) as error:
        _read_runtime_manifest_blob(tmp_path, object_id)
    assert "private_path" not in str(error.value)
