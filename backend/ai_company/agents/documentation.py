"""Documentation Agent: produces project docs from the delivered artifacts.

Runs after QA approves, before the executive report. Generates a README, API
reference, and changelog, and persists them into the workspace (as docs/ files)
and the artifact store so they ride along in the pull request."""

from __future__ import annotations

from ..orchestration.state import PipelineState
from .base import Agent

DOCS_SYSTEM = (
    "You are the Documentation Agent of an AI software company. Given a project "
    "and its source artifacts, produce documentation. Respond with JSON only: a "
    "mapping of filename -> markdown contents, including README.md, API.md, and "
    "CHANGELOG.md."
)


class DocumentationAgent(Agent):
    name = "docs"
    role = "docs"

    async def run(self, state: PipelineState) -> dict:
        files = ", ".join(state.get("artifacts", {}).keys()) or "none"
        user = (
            f"PROJECT: {state.get('title')}\n"
            f"REQUIREMENT: {state['requirement']}\n"
            f"SOURCE FILES: {files}"
        )
        docs = await self.complete_json(DOCS_SYSTEM, user, default={})

        # Persist docs under docs/ in the workspace (scope: fs.write).
        self.ctx.workspace.mkdir(parents=True, exist_ok=True)
        for fname, content in docs.items():
            rel = f"docs/{fname}"
            if self.ctx.tools is not None:
                await self.ctx.tools.call(
                    self.role, "fs_write",
                    {"workspace": str(self.ctx.workspace), "path": rel, "content": content},
                )
            else:
                target = self.ctx.workspace / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content)
        if docs:
            await self.ctx.repo.save_artifacts(
                self.ctx.project, {f"docs/{k}": v for k, v in docs.items()},
                state.get("revision", 0),
            )

        await self.emit(f"Documentation generated: {', '.join(docs) or 'none'}.")
        return {"docs": docs}
