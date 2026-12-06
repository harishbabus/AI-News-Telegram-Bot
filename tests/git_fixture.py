"""Local Git commands for disposable test repositories."""

import os
import subprocess
from pathlib import Path


def git(repository: Path, *arguments: str, stdin: str | None = None) -> str:
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.upper().startswith("GIT_")
    }
    environment.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
    )
    try:
        result = subprocess.run(
            [
                "git",
                "-C",
                str(repository),
                "-c",
                "commit.gpgSign=false",
                "-c",
                "core.autocrlf=false",
                "-c",
                f"core.hooksPath={os.devnull}",
                "-c",
                "credential.helper=",
                "-c",
                "protocol.allow=never",
                *arguments,
            ],
            input=stdin,
            stdin=subprocess.DEVNULL if stdin is None else None,
            check=True,
            capture_output=True,
            text=True,
            env=environment,
            timeout=15,
        )
    except subprocess.TimeoutExpired:
        raise AssertionError(
            "Synthetic Git command timed out after 15 seconds"
        ) from None
    except subprocess.CalledProcessError as exc:
        raise AssertionError(
            f"Synthetic Git command failed (exit {exc.returncode})"
        ) from None
    return result.stdout.strip()


def configure_promisor(repository: Path) -> None:
    """Use a transport that can only create a marker repository in the fixture."""
    git(repository, "config", "remote.synthetic.promisor", "true")
    git(repository, "config", "remote.synthetic.partialclonefilter", "blob:none")
    marker = (repository.parent / "synthetic-secret-marker").as_posix()
    escaped = marker.replace("%", "%%").replace(" ", "% ")
    git(
        repository,
        "config",
        "remote.synthetic.url",
        f"ext::git init --bare --template= {escaped}",
    )
    git(repository, "config", "protocol.ext.allow", "always")


def remove_loose_object(repository: Path, oid: str) -> None:
    path = repository / ".git" / "objects" / oid[:2] / oid[2:]
    if os.name == "nt":
        path.chmod(0o600)
    path.unlink()


def snapshot_repository(repository: Path) -> dict[Path, bytes]:
    return {
        path.relative_to(repository): path.read_bytes()
        for path in repository.rglob("*")
        if path.is_file()
    }
