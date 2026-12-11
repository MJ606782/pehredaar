"""Deterministic changed-route discovery from git diff (Rule 8 / A4)."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from config import ROOT_DIR, settings

_ROUTE_FILE_RE = re.compile(r"^triplite/app(/api/.+)/route\.tsx?$")
_PARAM_SEGMENT_RE = re.compile(r"\[([^\]]+)\]")


def _file_to_api_route(rel_path: str) -> str | None:
    """Map `triplite/app/api/bookings/[id]/route.ts` -> `/api/bookings/:id`."""
    normalized = rel_path.replace("\\", "/").strip()
    match = _ROUTE_FILE_RE.match(normalized)
    if not match:
        return None
    raw_route = match.group(1)
    return _PARAM_SEGMENT_RE.sub(r":\1", raw_route)


def _run_git(args: list[str], cwd: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0:
            return None
        return proc.stdout
    except (OSError, subprocess.SubprocessError):
        return None


def compute_changed_routes(
    base_ref: str | None = None,
    head_ref: str | None = None,
    repo_root: Path = ROOT_DIR,
) -> list[str]:
    """Compute changed TripLite API routes deterministically from git diff."""
    head = head_ref or settings.GIT_DIFF_HEAD or "HEAD"
    base = base_ref if base_ref is not None else settings.GIT_DIFF_BASE

    files: list[str] = []
    if base:
        out = _run_git(["diff", "--name-only", base, head, "--", "triplite/app/api"], repo_root)
        if out:
            files = [line.strip() for line in out.splitlines() if line.strip()]
    else:
        # Try HEAD~1..HEAD first
        out = _run_git(["diff", "--name-only", "HEAD~1", head, "--", "triplite/app/api"], repo_root)
        if out:
            files = [line.strip() for line in out.splitlines() if line.strip()]

        # If recent commits only touched UI/docs, diff the latest commit that changed triplite/app/api
        if not files:
            commit_out = _run_git(
                ["log", "-n", "1", "--format=%H", "--", "triplite/app/api"], repo_root
            )
            commit_sha = (commit_out or "").strip()
            if commit_sha:
                diff_out = _run_git(
                    ["diff-tree", "--no-commit-id", "--name-only", "-r", commit_sha, "--", "triplite/app/api"],
                    repo_root,
                )
                if diff_out:
                    files = [line.strip() for line in diff_out.splitlines() if line.strip()]

    routes: list[str] = []
    seen: set[str] = set()
    for rel_path in sorted(files):
        route = _file_to_api_route(rel_path)
        if route and route not in seen:
            seen.add(route)
            routes.append(route)
    return routes
