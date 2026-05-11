from __future__ import annotations

import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse


class GitError(RuntimeError):
    pass


def sanitize_repo_name(repo_url: str) -> str:
    parsed = urlparse(repo_url)
    path = parsed.path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]

    if not path:
        fallback = re.sub(r"[^A-Za-z0-9_.-]+", "_", repo_url).strip("_")
        return fallback or "repository"

    parts = [part for part in path.split("/") if part]
    if len(parts) >= 2:
        raw_name = f"{parts[-2]}__{parts[-1]}"
    else:
        raw_name = parts[-1]

    return re.sub(r"[^A-Za-z0-9_.-]+", "_", raw_name)


def run_git(args: list[str], cwd: Path | None = None) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        message = completed.stderr.strip() or completed.stdout.strip()
        raise GitError(message)
    return completed.stdout.strip()


def clone_repo(repo_url: str, repos_dir: Path) -> Path:
    repos_dir.mkdir(parents=True, exist_ok=True)
    target_dir = repos_dir / sanitize_repo_name(repo_url)

    if target_dir.exists():
        if (target_dir / ".git").exists():
            return target_dir
        raise GitError(f"Target path exists but is not a git repository: {target_dir}")

    run_git(["clone", "--depth", "1", repo_url, str(target_dir)])
    return target_dir


def get_commit(repo_path: Path) -> str:
    try:
        return run_git(["rev-parse", "--short", "HEAD"], cwd=repo_path)
    except GitError:
        return "unknown"


def get_remote_url(repo_path: Path) -> str:
    try:
        return run_git(["remote", "get-url", "origin"], cwd=repo_path)
    except GitError:
        return "unknown"

