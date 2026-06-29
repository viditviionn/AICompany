"""RunContext: the live services an agent needs during a single project run.

Holds the DB session/repository, the (current) Project row, the LLM provider,
the cost tracker, and an async event emitter used to broadcast the activity feed
(e.g. over WebSocket). Agents receive a RunContext and never reach for globals."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Awaitable, Callable, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from ..llm.base import LLMProvider
from ..memory.models import Project
from ..memory.repository import Repository
from ..observability.metrics import CostTracker
from ..tools.registry import ToolGateway

EmitFn = Callable[[str, str], Awaitable[None]]


async def _noop_emit(agent: str, message: str) -> None:  # default sink
    return None


@dataclass
class RunContext:
    session: AsyncSession
    repo: Repository
    project: Project
    llm: LLMProvider
    cost: CostTracker
    workspace: Path
    max_revisions: int
    emit_cb: EmitFn = _noop_emit
    # Permission-scoped tool gateway (set by the runner). Agents call tools
    # through this so every tool use is authorized and audited.
    tools: Optional[ToolGateway] = None

    async def emit(self, agent: str, message: str) -> None:
        """Persist an activity-feed event and push it to live subscribers."""
        await self.repo.log_event(self.project, agent, message)
        await self.session.commit()
        await self.emit_cb(agent, message)
