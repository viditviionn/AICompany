"""GitHub tool: branch + commit artifacts + open a PR.

Real mode (OPEN_REAL_PR=1 with an authenticated `gh`): pushes a branch and opens
a pull request. Simulated mode (default): performs a real local git commit on a
feature branch and writes the PR body to the workspace, so the flow is fully
observable without a remote."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

from ..config import get_settings
from ..observability.logging import get_logger

log = get_logger(__name__)


async def create_pull_request(workspace: Path, title: str, requirement: str,
                              artifacts: dict, qa_passed: bool, qa_report: str,
                              revision: int) -> tuple[str, str]:
    """Returns (pr_url, branch)."""
    branch = "feature/" + (re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "change")
    body = _pr_body(title, requirement, artifacts, qa_passed, qa_report, revision)
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "PULL_REQUEST.md").write_text(body)

    settings = get_settings()
    if settings.open_real_pr and await _gh_ready():
        await _commit(workspace, branch)
        await _run("git", "push", "-u", settings.git_remote, branch, allow_fail=True)
        url = await _gh_pr(branch, title, body)
        return url, branch

    await _commit(workspace, branch)
    return (f"(simulated) PR on '{branch}'; body at {workspace/'PULL_REQUEST.md'}", branch)


def _pr_body(title, requirement, artifacts, qa_passed, qa_report, revision) -> str:
    files = "\n".join(f"- `{f}`" for f in artifacts) or "- (none)"
    return (
        f"# {title}\n\n**Requirement:** {requirement}\n\n## Files\n{files}\n\n"
        f"## QA\n{'PASSED' if qa_passed else 'FAILED'} after {revision} revision(s).\n\n"
        f"```\n{(qa_report or '')[:1200]}\n```\n\n"
        f"_Generated autonomously by the AI Company OS pipeline._\n"
    )


async def _gh_ready() -> bool:
    return await _run("gh", "auth", "status", allow_fail=True) == 0


async def _commit(workspace: Path, branch: str) -> None:
    git_dir = Path(".git")
    if not git_dir.exists():
        await _run("git", "init", "-q", allow_fail=True)
    await _run("git", "checkout", "-q", "-B", branch, allow_fail=True)
    await _run("git", "add", str(workspace), allow_fail=True)
    await _run("git", "-c", "user.email=ai@company.os", "-c", "user.name=AI Company OS",
               "commit", "-q", "-m", f"feat: {branch}", allow_fail=True)


async def _gh_pr(branch: str, title: str, body: str) -> str:
    code, out = await _run_capture("gh", "pr", "create", "--title", f"feat: {title}",
                                   "--body", body, "--head", branch)
    m = re.search(r"https?://\S+", out)
    return m.group(0) if m else (out.strip() or "PR created")


async def _run(*args: str, allow_fail: bool = False) -> int:
    code, _ = await _run_capture(*args)
    if code != 0 and not allow_fail:
        raise RuntimeError(f"command failed: {' '.join(args)}")
    return code


async def _run_capture(*args: str) -> tuple[int, str]:
    try:
        proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
        )
        out, _ = await proc.communicate()
        return proc.returncode or 0, out.decode()
    except FileNotFoundError:
        return 127, "command not found"
