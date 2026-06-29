"""Base class for all agents.

Provides metered LLM access (records token cost on every call), activity-feed
emission, and RAG memory recall. Concrete agents implement `run(state) -> dict`,
returning partial updates merged into the pipeline state."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from ..memory.vector import get_vector_store
from ..observability.logging import get_logger
from ..orchestration.state import PipelineState

if TYPE_CHECKING:  # avoid an import cycle: base <- context <- tools <- ... at runtime
    from ..orchestration.context import RunContext

log = get_logger(__name__)


class Agent(ABC):
    name: str = "agent"

    def __init__(self, ctx: RunContext) -> None:
        self.ctx = ctx

    @abstractmethod
    async def run(self, state: PipelineState) -> dict:
        ...

    async def emit(self, message: str) -> None:
        log.info("agent_event", agent=self.name, message=message)
        await self.ctx.emit(self.name.upper(), message)

    async def complete(self, system: str, user: str) -> str:
        result = await self.ctx.llm.complete(system, user)
        cost = self.ctx.cost.record(result.model, result.input_tokens, result.output_tokens)
        log.info("llm_call", agent=self.name, model=result.model,
                 in_tokens=result.input_tokens, out_tokens=result.output_tokens,
                 cost_usd=round(cost, 6))
        return result.text

    async def complete_json(self, system: str, user: str, default: dict) -> dict:
        from ..llm.base import LLMResult

        text = await self.complete(system, user)
        return LLMResult(text=text, model="").json(default)

    async def recall(self, query: str, k: int = 4) -> str:
        """Pull relevant long-term memory to ground a prompt (RAG)."""
        hits = await get_vector_store().search(query, k=k)
        if not hits:
            return ""
        return "\n".join(f"- {h['text']}" for h in hits)

    async def remember(self, text: str, metadata: dict | None = None) -> None:
        await get_vector_store().add(text, metadata)
