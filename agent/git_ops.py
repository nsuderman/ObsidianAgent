from __future__ import annotations

import subprocess
from pathlib import Path


def _run(repo: Path, command: str) -> str:
    completed = subprocess.run(
        command,
        cwd=repo,
        shell=True,
        check=True,
        text=True,
        capture_output=True,
    )
    return completed.stdout.strip()


def sync_repo(repo: Path) -> None:
    _run(repo, "git fetch --all --prune")
    # Use merge-based pull (not rebase) and prefer remote ('theirs')
    # when merge conflicts occur.
    pull = subprocess.run(
        "git pull --no-rebase -X theirs",
        cwd=repo,
        shell=True,
        check=False,
        text=True,
        capture_output=True,
    )
    if pull.returncode == 0:
        return

    combined = f"{pull.stdout}\n{pull.stderr}".lower()
    # If local tracked changes block merge, drop local tracked edits and retry.
    # This preserves untracked files in raw/ so newly ingested sources are kept.
    if (
        "would be overwritten by merge" in combined
        or "please commit your changes or stash" in combined
    ):
        _run(repo, "git restore --staged --worktree .")
        _run(repo, "git pull --no-rebase -X theirs")
        return

    raise subprocess.CalledProcessError(
        pull.returncode,
        "git pull --no-rebase -X theirs",
        output=pull.stdout,
        stderr=pull.stderr,
    )


def has_changes(repo: Path) -> bool:
    out = _run(repo, "git status --porcelain")
    return bool(out.strip())


def commit_and_push(repo: Path, message: str) -> str | None:
    _run(repo, "git add -A")
    # Keep runtime/mobile noise out of automated commits.
    subprocess.run(
        "git restore --staged outputs .obsidian",
        cwd=repo,
        shell=True,
        check=False,
        text=True,
        capture_output=True,
    )
    staged = _run(repo, "git diff --cached --name-only")
    if not staged.strip():
        return None
    _run(repo, f'git commit -m "{message}"')
    commit_hash = _run(repo, "git rev-parse --short HEAD")
    _run(repo, "git push")
    return commit_hash
