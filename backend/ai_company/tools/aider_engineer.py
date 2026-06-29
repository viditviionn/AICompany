"""Aider integration — delegate code-writing to the Aider OSS coding agent.

Aider (https://aider.chat) is a repo-aware, multi-file, diff-based coding agent.
We drive it headless on the project's git workspace; it creates/edits files
directly, in any language. We then read the resulting tree back as the artifact
map the rest of the pipeline already expects, so QA, docs, and PR work unchanged.

This is the "heavy engineer" backend: enable it with ENGINEER_BACKEND=aider.
Safe-by-default — if the aider binary isn't on PATH, callers fall back to the
built-in LLM engineers.
"""

from __future__ import annotations

import asyncio
import os
import shutil
from pathlib import Path

from ..config import get_settings
from ..observability.logging import get_logger

log = get_logger(__name__)

# Tooling noise to exclude when reading the project back as artifacts.
_IGNORE_DIRS = {".git", ".aider.tags.cache.v4", "__pycache__", ".pytest_cache",
                ".venv", "venv", ".projvenv", "node_modules", "dist", "build"}
_IGNORE_FILES = {".aider.chat.history.md", ".aider.input.history"}


def aider_available() -> bool:
    """True if the configured aider binary is on PATH."""
    return shutil.which(get_settings().aider_bin) is not None


async def run_aider(workspace: Path, message: str) -> dict:
    """Run Aider headless on `workspace` with `message`; return changed files.

    Returns {"artifacts": {relpath: content}, "output": <tail of aider output>}.
    Raises FileNotFoundError if the binary is missing (caller falls back),
    TimeoutError if it exceeds aider_timeout_seconds.
    """
    settings = get_settings()
    bin_path = shutil.which(settings.aider_bin)
    if not bin_path:
        raise FileNotFoundError(f"aider binary not found: {settings.aider_bin}")

    workspace.mkdir(parents=True, exist_ok=True)
    await _ensure_git(workspace)

    env = dict(os.environ)
    if settings.openai_api_key:
        env["OPENAI_API_KEY"] = settings.openai_api_key

    args = [
        bin_path,
        "--model", settings.aider_model or "gpt-4o",
        "--yes", "--no-stream", "--no-analytics", "--no-check-update",
        "--no-auto-commits",            # we capture the files ourselves
        "--message", message,
    ]
    log.info("aider_start", workspace=str(workspace), model=args[2])
    proc = await asyncio.create_subprocess_exec(
        *args, cwd=str(workspace), env=env,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    try:
        out, _ = await asyncio.wait_for(
            proc.communicate(), timeout=settings.aider_timeout_seconds)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise TimeoutError(f"aider timed out after {settings.aider_timeout_seconds}s")

    artifacts = _collect_artifacts(workspace)
    log.info("aider_done", files=len(artifacts), returncode=proc.returncode)
    return {"artifacts": artifacts, "output": out.decode(errors="replace")[-1500:]}


async def _ensure_git(workspace: Path) -> None:
    """Aider requires a git repo; initialize one if the workspace isn't tracked."""
    if (workspace / ".git").exists():
        return
    for cmd in (
        ["git", "init", "-q"],
        ["git", "config", "user.email", "agent@aicompany.local"],
        ["git", "config", "user.name", "AI Company Agent"],
    ):
        p = await asyncio.create_subprocess_exec(
            *cmd, cwd=str(workspace),
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        await p.communicate()


def _collect_artifacts(workspace: Path, max_bytes: int = 100_000) -> dict:
    """Read the project tree back into a {relpath: content} map, skipping noise."""
    artifacts: dict = {}
    for path in sorted(workspace.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(workspace)
        if any(part in _IGNORE_DIRS for part in rel.parts):
            continue
        if rel.name in _IGNORE_FILES:
            continue
        try:
            content = path.read_text()
        except (UnicodeDecodeError, OSError):
            continue  # skip binaries / unreadable files
        if len(content) <= max_bytes:
            artifacts[str(rel)] = content
    return artifacts
