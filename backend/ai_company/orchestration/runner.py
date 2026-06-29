"""Top-level entry: run a full project through the agent pipeline.

Sets up the DB session, Project row, LLM provider, cost tracker, and workspace,
then drives the orchestration graph. This is what the API and CLI both call."""

from __future__ import annotations

from pathlib import Path
from typing import Awaitable, Callable, Optional

from ..config import get_settings
from ..llm.factory import get_llm
from ..memory.db import get_session
from ..memory.repository import Repository
from ..observability.logging import get_logger
from ..observability.metrics import CostTracker
from ..tools.registry import ToolGateway, build_default_registry
from .context import EmitFn, RunContext, _noop_emit
from .graph import execute
from .state import compose_requirement, initial_state

log = get_logger(__name__)


async def run_project(
    requirement: str = "",
    emit: EmitFn = _noop_emit,
    on_start: Optional[Callable[[int], Awaitable[None]]] = None,
    *,
    why: str = "",
    what: str = "",
    how: str = "",
    codebase: str = "",
) -> dict:
    """Run one project end-to-end; returns a serializable result summary.

    Accepts either a free-text `requirement` or a structured WHY/WHAT/HOW intake;
    the structured fields are folded into one requirement string for the agents.
    `codebase` (an ingested repo name) grounds brownfield work.

    on_start, if given, is called with the new project id right after it is
    persisted — letting a background caller return the id while the run proceeds.
    """
    settings = get_settings()
    requirement = compose_requirement(why, what, how, requirement)
    async with get_session() as session:
        repo = Repository(session)
        project = await repo.create_project(requirement)
        await session.commit()
        if on_start is not None:
            await on_start(project.id)

        workspace = Path(settings.workspace_dir) / f"project-{project.id}"

        # Tool gateway: agents invoke tools through this, gated by per-agent
        # permission scopes, with every call audited onto the activity feed.
        async def audit(role: str, message: str) -> None:
            await emit(role, message)

        gateway = ToolGateway(build_default_registry(), audit=audit)

        ctx = RunContext(
            session=session,
            repo=repo,
            project=project,
            llm=get_llm(),
            cost=CostTracker(),
            workspace=workspace,
            max_revisions=settings.max_revisions,
            emit_cb=emit,
            tools=gateway,
        )
        log.info("project_started", project_id=project.id, llm=ctx.llm.name)

        state = initial_state(requirement, project.id, settings.max_revisions,
                              why=why, what=what, how=how, codebase=codebase)
        final = await execute(ctx, state)

        return {
            "project_id": project.id,
            "title": final.get("title"),
            "qa_passed": final.get("qa_passed"),
            "revision": final.get("revision"),
            "pr_url": final.get("pr_url"),
            "docs": list(final.get("docs", {}).keys()),
            "final_report": final.get("final_report"),
            "cost": ctx.cost.summary(),
        }
