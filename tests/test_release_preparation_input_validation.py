"""Platform-independent validation for exact commit identifiers."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.prepare_release import (
    PreparationError,
    _canonical_sha,
    _git,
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
    assert not protected_trace.exists()
    assert not marker.exists()
    assert snapshot_repository(repository) == before
    assert all(os.environ[key] == value for key, value in overrides.items())
