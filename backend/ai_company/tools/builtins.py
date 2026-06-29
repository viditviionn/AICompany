"""Built-in tool handlers.

Thin async adapters that the registry exposes as permission-scoped tools. The
filesystem tools are sandboxed to a workspace root so an agent can't read or
write outside its project directory."""

from __future__ import annotations

from pathlib import Path

from .github import create_pull_request


def _safe_path(workspace: str, rel: str) -> Path:
    """Resolve `rel` under `workspace`, rejecting traversal outside the root."""
    root = Path(workspace).resolve()
    target = (root / rel).resolve()
    if root != target and root not in target.parents:
        raise ValueError(f"path '{rel}' escapes workspace sandbox")
    return target


async def filesystem_read(args: dict) -> dict:
    path = _safe_path(args["workspace"], args["path"])
    return {"content": path.read_text() if path.exists() else "", "exists": path.exists()}


async def filesystem_write(args: dict) -> dict:
    path = _safe_path(args["workspace"], args["path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(args["content"])
    return {"written": str(path), "bytes": len(args["content"])}


async def run_tests(args: dict) -> dict:
    from .testrunner import run_test_suite

    passed, report = await run_test_suite(Path(args["workspace"]))
    return {"passed": passed, "report": report}


async def github_pr(args: dict) -> dict:
    url, branch = await create_pull_request(
        Path(args["workspace"]), args["title"], args["requirement"],
        args.get("artifacts", {}), args.get("qa_passed", False),
        args.get("qa_report", ""), args.get("revision", 0),
    )
    return {"pr_url": url, "branch": branch}
