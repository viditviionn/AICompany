"""Research Agent: investigates the requirement before implementation.

Runs first in the pipeline. Produces a short findings brief (recommended
approach, edge cases, risks) that grounds the CEO's plan and the engineers'
implementation, and writes it into long-term RAG memory so future projects
benefit from accumulated knowledge."""

from __future__ import annotations

from ..orchestration.state import PipelineState
from .base import Agent

RESEARCH_SYSTEM = (
    "You are the Research Agent of an AI software company. Investigate a software "
    "requirement before implementation. Respond with JSON only: "
    '{"summary": str, "recommendations": [str], "risks": [str]}. '
    "Be concise and practical."
)


class ResearchAgent(Agent):
    name = "research"

    async def run(self, state: PipelineState) -> dict:
        prior = await self.recall(state["requirement"])
        user = f"REQUIREMENT: {state['requirement']}"
        if prior:
            user += f"\n\nRelevant prior knowledge:\n{prior}"

        result = await self.complete_json(
            RESEARCH_SYSTEM, user,
            default={"summary": "", "recommendations": [], "risks": []},
        )
        summary = result.get("summary", "")
        recs = result.get("recommendations", [])
        brief = summary + (
            ("\nRecommendations: " + "; ".join(recs)) if recs else ""
        )

        await self.emit(f"Research complete: {summary[:120] or 'no findings'}")
        if brief:
            # Persist findings so future projects can recall them (RAG).
            await self.remember(f"Research for '{state['requirement']}': {brief}",
                                {"kind": "research", "project_id": state.get("project_id")})
        return {"research": brief}
