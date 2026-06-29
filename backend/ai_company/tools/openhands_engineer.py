"""OpenHands integration — the autonomous "Devin-like" engineer backend.

Unlike Aider (which edits files), OpenHands autonomously writes code AND runs/
debugs it in the workspace via its terminal + file-editor tools. We drive it
headless over a LOCAL workspace (in-process tool execution — no Docker needed).

Because openhands-ai requires Python <=3.13, we run it in its own interpreter
(settings.openhands_python) via the standalone _openhands_runner.py, then read
the resulting tree back as the artifact map the pipeline expects.

Safe-by-default: if openhands_python isn't configured/usable, callers fall back
to the built-in LLM engineers.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from ..config import get_settings
from ..observability.logging import get_logger
from .aider_engineer import _collect_artifacts, _ensure_git  # shared helpers

log = get_logger(__name__)

_RUNNER = Path(__file__).with_name("_openhands_runner.py")


def openhands_available() -> bool:
    """True if a Python interpreter with openhands-ai is configured and present."""
    py = get_settings().openhands_python
    return bool(py) and Path(py).exists()


async def run_openhands(workspace: Path, message: str) -> dict:
    """Run OpenHands headless on `workspace` with `message`; return changed files.

    Returns {"artifacts": {relpath: content}, "output": <tail>}.
    Raises FileNotFoundError if the interpreter is missing (caller falls back),
    TimeoutError if it exceeds openhands_timeout_seconds.
    """
    settings = get_settings()
    py = settings.openhands_python
    if not py or not Path(py).exists():
        raise FileNotFoundError(f"openhands python not found: {py!r}")

    workspace.mkdir(parents=True, exist_ok=True)
    await _ensure_git(workspace)

    task_file = workspace / ".oh_task.txt"
    task_file.write_text(message, encoding="utf-8")

    env = dict(os.environ)
    if settings.openai_api_key:
        env["OPENAI_API_KEY"] = settings.openai_api_key
    env["OH_MODEL"] = settings.openhands_model or "gpt-4o"
    env["OH_MAX_ITERS"] = str(settings.openhands_max_iters)
    env["OPENHANDS_SUPPRESS_BANNER"] = "1"

    log.info("openhands_start", workspace=str(workspace), model=env["OH_MODEL"])
    proc = await asyncio.create_subprocess_exec(
        py, str(_RUNNER), str(workspace), str(task_file), cwd=str(workspace), env=env,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )
    try:
        out, _ = await asyncio.wait_for(
            proc.communicate(), timeout=settings.openhands_timeout_seconds)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise TimeoutError(f"openhands timed out after {settings.openhands_timeout_seconds}s")
    finally:
        task_file.unlink(missing_ok=True)

    artifacts = _collect_artifacts(workspace)
    log.info("openhands_done", files=len(artifacts), returncode=proc.returncode)
    return {"artifacts": artifacts, "output": out.decode(errors="replace")[-1500:]}
