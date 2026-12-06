"""Offline tests for exact-SHA source preparation."""

from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from scripts.prepare_release import PreparationError, prepare_release
from tests.git_fixture import (
    configure_promisor,
    remove_loose_object,
    snapshot_repository,
)
from tests.git_fixture import git as _git

GIT_AVAILABLE = shutil.which("git") is not None
LINUX_FLOCK_AVAILABLE = sys.platform == "linux"
pytestmark = pytest.mark.skipif(
    not LINUX_FLOCK_AVAILABLE,
    reason="Release filesystem publication requires Linux flock and atomic renameat2.",
)


@pytest.fixture
def synthetic_repository(tmp_path: Path) -> tuple[Path, str, str]:
    repository = tmp_path / "synthetic-source"
    repository.mkdir()
    if os.name == "posix":
        repository.chmod(0o700)
    _git(repository, "init", "--quiet", "--template=")
    _git(repository, "config", "user.name", "Synthetic Test")
    _git(repository, "config", "user.email", "synthetic@example.invalid")
    (repository / "app").mkdir()
    (repository / "app" / "main.py").write_text(
        "print('synthetic')\n", encoding="utf-8"
    )
    (repository / "requirements.txt").write_text("requests==2.34.2\n", encoding="utf-8")
    _git(repository, "add", "--", "app/main.py", "requirements.txt")
    _git(repository, "commit", "--quiet", "-m", "initial source")
    first_sha = _git(repository, "rev-parse", "HEAD")
    (repository / "app" / "main.py").write_text("print('newer')\n", encoding="utf-8")
    _git(repository, "add", "--", "app/main.py")
    _git(repository, "commit", "--quiet", "-m", "newer source")
    latest_sha = _git(repository, "rev-parse", "HEAD")
    return repository, first_sha, latest_sha


@pytest.fixture
def deployment_root(tmp_path: Path) -> Path:
    root = tmp_path / "d"
    root.mkdir(mode=0o700)
    if os.name == "posix":
        root.chmod(0o700)
    return root


def _prepare(
    root: Path,
    repository: Path,
    sha: str,
    *,
    lock_wait_seconds: float = 0.2,
) -> Any:
    return prepare_release(
        root,
        repository,
        sha,
        lock_wait_seconds=lock_wait_seconds,
    )


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
def test_prepares_exact_commit_to_sha_release_and_records_source_state(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, older_sha, newer_sha = synthetic_repository

    result = _prepare(deployment_root, repository, older_sha)

    assert result.commit_sha == older_sha
    assert result.release_path == deployment_root / "releases" / older_sha
    assert result.state == "source_prepared"
    assert result.reused is False
    assert (
        result.release_path / "app" / "main.py"
    ).read_text() == "print('synthetic')\n"
    assert (
        result.release_path / "requirements.txt"
    ).read_text() == "requests==2.34.2\n"
    metadata = json.loads((result.release_path / ".release.json").read_text())
    assert metadata["schema_version"] == 1
    assert metadata["commit_sha"] == older_sha
    assert metadata["source_status"] == "source_prepared"
    assert metadata["lifecycle_state"] == "source_prepared"
    assert metadata["dependency_status"] == "not_installed"
    assert metadata["validation_status"] == "not_run"
    assert metadata["activation_status"] == "inactive"
    assert metadata["source_tree_sha"]
    assert metadata["dependency_manifest_sha256"]
    assert newer_sha != older_sha
    assert not (result.release_path / ".venv").exists()


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
def test_prepares_older_commit_without_following_newer_branch_head(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, older_sha, newer_sha = synthetic_repository

    result = _prepare(deployment_root, repository, older_sha)

    assert _git(repository, "rev-parse", "HEAD") == newer_sha
    assert (
        result.release_path / "app" / "main.py"
    ).read_text() == "print('synthetic')\n"


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
def test_uncommitted_and_untracked_source_never_enters_candidate_or_changes_source(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, _, latest_sha = synthetic_repository
    dirty = repository / "app" / "main.py"
    dirty.write_text("uncommitted secret-marker\n", encoding="utf-8")
    untracked = repository / "untracked-marker.txt"
    untracked.write_text("synthetic untracked content\n", encoding="utf-8")
    before_status = _git(repository, "status", "--porcelain")

    result = _prepare(deployment_root, repository, latest_sha)

    assert (result.release_path / "app" / "main.py").read_text() == "print('newer')\n"
    assert not (result.release_path / "untracked-marker.txt").exists()
    assert (
        "uncommitted secret-marker"
        not in (result.release_path / "app" / "main.py").read_text()
    )
    assert _git(repository, "status", "--porcelain") == before_status
    assert dirty.read_text() == "uncommitted secret-marker\n"
    assert untracked.read_text() == "synthetic untracked content\n"


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
def test_rejects_tree_object_even_when_it_has_a_full_hex_identifier(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, _, latest_sha = synthetic_repository
    tree_sha = _git(repository, "rev-parse", f"{latest_sha}^{{tree}}")

    with pytest.raises(PreparationError, match="requested_object_is_not_commit"):
        _prepare(deployment_root, repository, tree_sha)


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
@pytest.mark.parametrize("entry_mode", ["120000", "160000"])
def test_rejects_symlink_and_submodule_tree_entries(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
    entry_mode: str,
) -> None:
    repository, _, latest_sha = synthetic_repository
    if entry_mode == "120000":
        object_id = _git(
            repository, "hash-object", "-w", "--stdin", stdin="../../outside"
        )
        path = "unsafe-link"
    else:
        object_id = latest_sha
        path = "nested-submodule"
    _git(
        repository,
        "update-index",
        "--add",
        "--cacheinfo",
        f"{entry_mode},{object_id},{path}",
    )
    _git(repository, "commit", "--quiet", "-m", f"add unsupported {entry_mode} entry")
    commit_sha = _git(repository, "rev-parse", "HEAD")

    with pytest.raises(
        PreparationError, match="git_symlinks_or_submodules_unsupported"
    ):
        _prepare(deployment_root, repository, commit_sha)

    assert not (deployment_root / "releases").exists()


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
def test_missing_commit_and_invalid_repository_fail_without_candidate(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
    tmp_path: Path,
) -> None:
    repository, _, _ = synthetic_repository
    missing_sha = "f" * 40
    with pytest.raises(PreparationError, match="git_operation_failed"):
        _prepare(deployment_root, repository, missing_sha)
    with pytest.raises(PreparationError, match="source_repository_unavailable"):
        _prepare(deployment_root, tmp_path / "not-a-repository", missing_sha)
    assert not (deployment_root / "releases").exists()


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
def test_same_source_sha_is_idempotently_reused_without_replacement(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, _, latest_sha = synthetic_repository
    first = _prepare(deployment_root, repository, latest_sha)
    metadata_before = (first.release_path / ".release.json").read_bytes()
    source_before = (first.release_path / "app" / "main.py").read_bytes()

    second = _prepare(deployment_root, repository, latest_sha)

    assert second.reused is True
    assert second.release_path == first.release_path
    assert (second.release_path / ".release.json").read_bytes() == metadata_before
    assert (second.release_path / "app" / "main.py").read_bytes() == source_before


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
def test_existing_inconsistent_release_is_rejected_and_preserved(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, _, latest_sha = synthetic_repository
    releases = deployment_root / "releases"
    release = releases / latest_sha
    unrelated = releases / "unrelated"
    for directory in (releases, release, unrelated):
        directory.mkdir(mode=0o700)
        directory.chmod(0o700)
    sentinel = release / "unknown-state.txt"
    sentinel.write_text("preserve", encoding="utf-8")
    sentinel.chmod(0o600)
    unrelated_sentinel = unrelated / "keep.txt"
    unrelated_sentinel.write_bytes(b"unrelated")
    unrelated_sentinel.chmod(0o600)
    before = snapshot_repository(releases)

    with pytest.raises(PreparationError, match="^existing_release_metadata_invalid$"):
        _prepare(deployment_root, repository, latest_sha)

    assert snapshot_repository(releases) == before
    assert not (release / ".release.json").exists()
    assert set(releases.iterdir()) == {release, unrelated}
    assert list((deployment_root / "staging").iterdir()) == []


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
def test_existing_source_prepared_release_with_changed_content_is_rejected(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, _, latest_sha = synthetic_repository
    prepared = _prepare(deployment_root, repository, latest_sha)
    source_file = prepared.release_path / "app" / "main.py"
    source_file.write_text("changed after preparation\n", encoding="utf-8")

    with pytest.raises(PreparationError, match="candidate_source_mismatch"):
        _prepare(deployment_root, repository, latest_sha)

    assert source_file.read_text() == "changed after preparation\n"


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
@pytest.mark.parametrize("release_state", ["active", "previous"])
def test_existing_active_or_previous_release_is_never_rewritten(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
    release_state: str,
) -> None:
    repository, _, latest_sha = synthetic_repository
    prepared = _prepare(deployment_root, repository, latest_sha)
    release = prepared.release_path
    metadata_path = release / ".release.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata["lifecycle_state"] = release_state
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    sentinel = release / "keep.txt"
    sentinel.write_text("do not replace", encoding="utf-8")
    pointer = deployment_root / ("current" if release_state == "active" else "previous")
    pointer.symlink_to(release, target_is_directory=True)

    with pytest.raises(
        PreparationError, match="existing_release_is_active_or_previous"
    ):
        _prepare(deployment_root, repository, latest_sha)

    assert sentinel.read_text() == "do not replace"
    assert pointer.resolve() == release.resolve()


def test_rejects_relative_deployment_root(
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, _, latest_sha = synthetic_repository

    with pytest.raises(
        PreparationError, match="deployment_root_must_be_absolute_and_normalized"
    ):
        prepare_release("relative-release-root", repository, latest_sha)


def test_rejects_non_directory_deployment_root(
    tmp_path: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, _, latest_sha = synthetic_repository
    root_file = tmp_path / "root-file"
    root_file.write_text("preserve", encoding="utf-8")

    with pytest.raises(
        PreparationError, match="deployment_root_must_be_real_directory"
    ):
        prepare_release(root_file, repository, latest_sha)

    assert root_file.read_text() == "preserve"


@pytest.mark.skipif(os.name != "posix", reason="POSIX symlink validation test.")
def test_rejects_symlinked_deployment_root(
    tmp_path: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, _, latest_sha = synthetic_repository
    target = tmp_path / "actual-root"
    target.mkdir(mode=0o700)
    target.chmod(0o700)
    root_link = tmp_path / "root-link"
    root_link.symlink_to(target, target_is_directory=True)

    with pytest.raises(
        PreparationError, match="deployment_root_must_be_real_directory"
    ):
        prepare_release(root_link, repository, latest_sha)

    assert list(target.iterdir()) == []


def test_rejects_source_and_deployment_root_overlap(
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, _, latest_sha = synthetic_repository

    with pytest.raises(PreparationError, match="source_and_deployment_roots_overlap"):
        prepare_release(repository, repository, latest_sha)


@pytest.mark.skipif(
    os.name != "posix",
    reason="POSIX ownership and mode checks are Linux/Unix-specific.",
)
def test_rejects_existing_broad_deployment_root_permissions(
    tmp_path: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, _, latest_sha = synthetic_repository
    root = tmp_path / "broad-root"
    root.mkdir(mode=0o755)
    root.chmod(0o755)

    with pytest.raises(PreparationError, match="^operational_directory_permissions$"):
        prepare_release(root, repository, latest_sha)
    assert root.stat().st_mode & 0o777 == 0o755
    assert list(root.iterdir()) == []


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
def test_failed_source_write_cleans_only_owned_temporary_candidate(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import scripts.prepare_release as preparation

    repository, _, latest_sha = synthetic_repository

    def fail_after_partial_write(
        source: Path, entries: list[Any], destination: Path
    ) -> None:
        (destination / "partial-marker").write_text("partial", encoding="utf-8")
        raise PreparationError("candidate_source_write_failed")

    monkeypatch.setattr(preparation, "_write_tree", fail_after_partial_write)
    with pytest.raises(PreparationError, match="candidate_source_write_failed"):
        _prepare(deployment_root, repository, latest_sha)

    staging = deployment_root / "staging"
    assert list(staging.iterdir()) == []
    assert not (deployment_root / "releases" / latest_sha).exists()


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
def test_source_repository_state_is_unchanged_on_success_and_failure(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import scripts.prepare_release as preparation

    repository, _, latest_sha = synthetic_repository
    before_head = _git(repository, "rev-parse", "HEAD")
    before_status = _git(repository, "status", "--porcelain")
    _prepare(deployment_root, repository, latest_sha)
    assert _git(repository, "rev-parse", "HEAD") == before_head
    assert _git(repository, "status", "--porcelain") == before_status

    def fail_metadata(*_args: object) -> None:
        raise PreparationError("metadata_write_failed")

    monkeypatch.setattr(preparation, "_atomic_write_metadata", fail_metadata)
    other_root = deployment_root.parent / "failure-root"
    other_root.mkdir(mode=0o700)
    if os.name == "posix":
        other_root.chmod(0o700)
    with pytest.raises(PreparationError, match="metadata_write_failed"):
        _prepare(other_root, repository, latest_sha)
    assert _git(repository, "rev-parse", "HEAD") == before_head
    assert _git(repository, "status", "--porcelain") == before_status


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
@pytest.mark.skipif(
    not LINUX_FLOCK_AVAILABLE, reason="Concurrent flock semantics require Linux."
)
def test_concurrent_same_sha_preparation_publishes_once(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, _, latest_sha = synthetic_repository
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(_prepare, deployment_root, repository, latest_sha)
            for _ in range(2)
        ]
        results = [future.result(timeout=15) for future in futures]

    assert sorted(result.reused for result in results) == [False, True]
    assert len(list((deployment_root / "releases").iterdir())) == 1
    assert list((deployment_root / "staging").iterdir()) == []


@pytest.mark.skipif(
    not GIT_AVAILABLE, reason="Synthetic Git repository tests require Git."
)
@pytest.mark.skipif(
    not LINUX_FLOCK_AVAILABLE, reason="Lock contention behavior requires Linux flock."
)
def test_lock_contention_returns_sanitized_failure_and_cleans_candidate(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    fcntl: Any = importlib.import_module("fcntl")

    repository, _, latest_sha = synthetic_repository
    state = deployment_root / "shared" / "state"
    (deployment_root / "shared").mkdir(mode=0o700)
    state.mkdir(mode=0o700)
    lock_path = state / "operations.lock"
    with lock_path.open("a+b") as lock_stream:
        if os.name == "posix":
            lock_path.chmod(0o600)
        fcntl.flock(lock_stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            with pytest.raises(PreparationError, match="lock_contention"):
                _prepare(
                    deployment_root, repository, latest_sha, lock_wait_seconds=0.05
                )
        finally:
            fcntl.flock(lock_stream.fileno(), fcntl.LOCK_UN)

    assert list((deployment_root / "staging").iterdir()) == []
    assert not (deployment_root / "releases" / latest_sha).exists()


@pytest.mark.skipif(sys.platform != "linux", reason="The deployment CLI is Linux-only.")
def test_cli_reports_only_sanitized_failure_category(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, _, _ = synthetic_repository
    result = subprocess.run(
        [
            sys.executable,
            os.fspath(Path(__file__).parents[1] / "scripts" / "prepare_release.py"),
            "--deployment-root",
            os.fspath(deployment_root),
            "--source-repository",
            os.fspath(repository),
            "--commit-sha",
            "not-a-sha",
        ],
        check=False,
        capture_output=True,
        text=True,
        timeout=5,
    )

    assert result.returncode == 78
    assert "category=invalid_full_commit_sha" in result.stderr
    assert os.fspath(repository) not in result.stderr
    assert "synthetic@example.invalid" not in result.stderr


@pytest.mark.skipif(not GIT_AVAILABLE, reason="Synthetic Git tests require Git.")
def test_nested_candidate_is_private_under_conventional_umask(
    deployment_root: Path, synthetic_repository: tuple[Path, str, str]
) -> None:
    repository, _, _ = synthetic_repository
    names = (".github/ci/sitecustomize.py", ".github/ci/deep/a/b/value.txt")
    for name in names:
        path = repository / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name, encoding="utf-8")
    _git(repository, "add", "--", ".github")
    _git(repository, "commit", "-m", "nested source")
    sha = _git(repository, "rev-parse", "HEAD")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.prepare_release",
            "--deployment-root",
            str(deployment_root),
            "--source-repository",
            str(repository),
            "--commit-sha",
            sha,
        ],
        umask=0o022,
        timeout=45,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    release = deployment_root / "releases" / sha
    assert all((release / name).read_text() == name for name in names)
    assert all(
        path.stat().st_mode & 0o777 == 0o700
        for path in release.rglob("*")
        if path.is_dir()
    )


@pytest.mark.skipif(not GIT_AVAILABLE, reason="Synthetic Git tests require Git.")
@pytest.mark.parametrize("kind", ["broad", "link", "file"])
def test_tree_write_rejects_unsafe_existing_parents(
    tmp_path: Path,
    synthetic_repository: tuple[Path, str, str],
    kind: str,
) -> None:
    module = importlib.import_module("scripts.prepare_release")
    repository, _, sha = synthetic_repository
    candidate = tmp_path / "candidate"
    candidate.mkdir(mode=0o700)
    outside = tmp_path / "outside"
    outside.mkdir()
    sentinel = outside / "main.py"
    sentinel.write_bytes(b"outside")
    parent = candidate / "app"
    if kind == "link":
        parent.symlink_to(outside, target_is_directory=True)
    elif kind == "file":
        parent.write_bytes(b"existing")
    else:
        parent.mkdir(mode=0o700)
        parent.chmod(0o755)
    before = parent.lstat()
    with pytest.raises(
        PreparationError, match="operational_(directory_permissions|path_not_directory)"
    ):
        module._write_tree(repository, module._tree_entries(repository, sha), candidate)
    assert parent.lstat() == before
    assert sentinel.read_bytes() == b"outside"


@pytest.mark.skipif(not GIT_AVAILABLE, reason="Synthetic Git tests require Git.")
def test_destination_appearing_at_rename_is_preserved(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = importlib.import_module("scripts.prepare_release")
    repository, first_sha, sha = synthetic_repository
    previous = _prepare(deployment_root, repository, first_sha).release_path
    protected = {
        deployment_root / "shared/config": b"synthetic config",
        deployment_root / "shared/logs": b"synthetic logs",
        deployment_root / "shared/state/operations.lock": b"synthetic lock",
        deployment_root / "staging/unrelated": b"synthetic staging",
    }
    for path, payload in protected.items():
        path.write_bytes(payload)
    pointers = [deployment_root / name for name in ("current", "previous")]
    for pointer in pointers:
        pointer.symlink_to(previous, target_is_directory=True)
    status_before = _git(repository, "status", "--porcelain")
    rename = module._rename_directory_noreplace

    def interpose(source: Path, destination: Path) -> None:
        assert not destination.exists()
        destination.mkdir(mode=0o700)
        (destination / ".release.json").write_bytes(b"existing metadata")
        (destination / "keep").write_bytes(b"existing content")
        rename(source, destination)

    monkeypatch.setattr(module, "_rename_directory_noreplace", interpose)
    with pytest.raises(PreparationError, match="release_path_collision"):
        _prepare(deployment_root, repository, sha)
    destination = deployment_root / "releases" / sha
    assert {p.name: p.read_bytes() for p in destination.iterdir()} == {
        ".release.json": b"existing metadata",
        "keep": b"existing content",
    }
    assert list((deployment_root / "staging").iterdir()) == [
        deployment_root / "staging/unrelated"
    ]
    assert all(path.read_bytes() == payload for path, payload in protected.items())
    assert all(pointer.readlink() == previous for pointer in pointers)
    assert _git(repository, "status", "--porcelain") == status_before
    assert _git(repository, "rev-parse", "HEAD") == sha


@pytest.mark.skipif(not GIT_AVAILABLE, reason="Synthetic Git tests require Git.")
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("prepared_at", "2026-01-01T00:00:00"),
        ("prepared_at", "2026-01-01T00:00:00+01:00"),
        ("prepared_at", "not a timestamp"),
        ("prepared_at", 1),
        ("schema_version", True),
        ("schema_version", 1.0),
        ("schema_version", 2),
        ("commit_sha", "a" * 40),
        ("dependency_manifest_sha256", None),
        ("source_verification_method", "unexpected"),
        ("lifecycle_state", "active"),
        ("unknown_field", None),
    ],
)
def test_rejects_invalid_metadata_without_modifying_release(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
    field: str,
    value: object,
) -> None:
    repository, _, sha = synthetic_repository
    release = _prepare(deployment_root, repository, sha).release_path
    metadata_file = release / ".release.json"
    metadata = json.loads(metadata_file.read_bytes())
    metadata[field] = value
    payload = json.dumps(metadata).encode()
    metadata_file.write_bytes(payload)
    with pytest.raises(PreparationError, match="existing_release_metadata_"):
        _prepare(deployment_root, repository, sha)
    assert metadata_file.read_bytes() == payload
    assert list((deployment_root / "staging").iterdir()) == []


@pytest.mark.skipif(not GIT_AVAILABLE, reason="Synthetic Git tests require Git.")
def test_promisor_preparation_preserves_existing_release_on_missing_blob(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
) -> None:
    repository, first_sha, latest_sha = synthetic_repository
    configure_promisor(repository)
    result = _prepare(deployment_root, repository, first_sha)
    assert result.release_path == deployment_root / "releases" / first_sha
    for name in ("current", "previous"):
        (deployment_root / name).symlink_to(
            result.release_path, target_is_directory=True
        )
    (deployment_root / "shared" / "config").write_bytes(b"synthetic")
    (deployment_root / "shared" / "logs").write_bytes(b"synthetic")
    oid = _git(repository, "rev-parse", "HEAD:app/main.py")
    remove_loose_object(repository, oid)
    source_before = snapshot_repository(repository)
    deployment_before = snapshot_repository(deployment_root)
    with pytest.raises(PreparationError, match="^git_operation_failed$"):
        _prepare(deployment_root, repository, latest_sha)
    assert snapshot_repository(repository) == source_before
    assert snapshot_repository(deployment_root) == deployment_before
    assert not (deployment_root / "releases" / latest_sha).exists()
    assert list((deployment_root / "staging").iterdir()) == []
    for name in ("current", "previous"):
        assert (deployment_root / name).readlink() == result.release_path


@pytest.mark.skipif(not GIT_AVAILABLE, reason="Synthetic Git tests require Git.")
@pytest.mark.parametrize(
    ("fault", "category"),
    [
        ("symlink-lock", "operational_lock_unavailable"),
        ("directory-lock", "operational_lock_unavailable"),
        ("broad-lock", "operational_lock_permissions"),
        ("flock-error", "operational_lock_failed"),
        ("rename-error", "candidate_publication_failed"),
        ("regular-pointer", "release_pointer_not_symlink"),
        ("outside-pointer", "release_pointer_target_invalid"),
        ("broken-pointer", "release_pointer_broken"),
        ("tampered-mode", "existing_release_permissions"),
        ("cleanup-error", "temporary_cleanup_failed"),
    ],
)
def test_candidate_failure_preserves_operational_state(
    deployment_root: Path,
    synthetic_repository: tuple[Path, str, str],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    category: str,
) -> None:
    import ctypes
    import errno
    from types import SimpleNamespace

    repository, first_sha, sha = synthetic_repository
    root = deployment_root
    prior = root / "releases" / first_sha
    assert _prepare(root, repository, first_sha).release_path == prior
    for name in ("current", "previous"):
        (root / name).symlink_to(prior, target_is_directory=True)
    shared = root / "shared"
    lock = shared / "state" / "operations.lock"
    sentinel = shared / "unrelated"
    sentinel.write_bytes(b"preserve synthetic state")
    staging = root / "staging"
    stale = staging / "unrelated"
    stale.mkdir(mode=0o700)
    (stale / "keep").write_bytes(b"preserve unrelated staging")
    target_sha = sha
    tampered = prior / "app" / "main.py"
    cleanup_attempts: list[Path] = []
    acquired_descriptors: list[int] = []

    if fault == "symlink-lock":
        lock.unlink()
        lock.symlink_to(sentinel)
    elif fault == "directory-lock":
        lock.unlink()
        lock.mkdir(mode=0o700)
    elif fault == "broad-lock":
        lock.chmod(0o644)
    elif fault.startswith(("regular-", "outside-", "broken-")):
        pointer = root / "previous"
        pointer.unlink()
        if fault == "regular-pointer":
            pointer.write_bytes(b"unexpected pointer")
        elif fault == "outside-pointer":
            pointer.symlink_to(shared, target_is_directory=True)
        else:
            pointer.symlink_to(root / "releases" / ("a" * 40), target_is_directory=True)
    elif fault == "tampered-mode":
        (root / "current").unlink()
        (root / "previous").unlink()
        target_sha = first_sha
        tampered.chmod(0o644)

    def links() -> dict[str, Path]:
        return {
            path.name: path.readlink()
            for path in (root / "current", root / "previous", lock)
            if path.is_symlink()
        }

    before = snapshot_repository(root)
    before_links = links()
    lock_before = lock.lstat()
    with monkeypatch.context() as patch:
        if fault == "flock-error":
            fcntl = importlib.import_module("fcntl")

            def fail_flock(fd: int, operation: int) -> None:
                assert operation == fcntl.LOCK_EX | fcntl.LOCK_NB
                acquired_descriptors.append(fd)
                raise OSError(errno.EIO, "synthetic-private-diagnostic")

            patch.setattr(fcntl, "flock", fail_flock)
        elif fault in {"rename-error", "cleanup-error"}:

            def fail_rename(*args: object) -> int:
                ctypes.set_errno(errno.EIO)
                return -1

            patch.setattr(
                ctypes,
                "CDLL",
                lambda *args, **kwargs: SimpleNamespace(renameat2=fail_rename),
            )
            if fault == "cleanup-error":

                def fail_cleanup(path: Path) -> None:
                    cleanup_attempts.append(path)
                    raise OSError(errno.EACCES, "synthetic-private-diagnostic")

                patch.setattr(shutil, "rmtree", fail_cleanup)

        with pytest.raises(PreparationError, match=f"^{category}$") as failure:
            _prepare(root, repository, target_sha)

    assert "synthetic-private-diagnostic" not in str(failure.value)
    assert str(root) not in str(failure.value)
    assert links() == before_links
    assert lock.lstat().st_ino == lock_before.st_ino
    assert lock.lstat().st_mode == lock_before.st_mode
    if acquired_descriptors:
        assert len(acquired_descriptors) == 1
        with pytest.raises(OSError) as closed:
            os.fstat(acquired_descriptors[0])
        assert closed.value.errno == errno.EBADF
    if fault == "cleanup-error":
        assert len(cleanup_attempts) == 1
        owned = cleanup_attempts[0]
        assert owned.parent == staging and owned.name.startswith(".c-")
        assert owned.is_dir()
        shutil.rmtree(owned)
    assert snapshot_repository(root) == before
    assert set(staging.iterdir()) == {stale}
    assert set((root / "releases").iterdir()) == {prior}
    if fault == "tampered-mode":
        assert tampered.stat().st_mode & 0o777 == 0o644
