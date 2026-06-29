"""Specialized engineer agents.

A single EngineerAgent base implements the generate/revise + persist behavior;
each specialization (Frontend, Backend, Database, DevOps, AI) differs only in its
domain prompt and its permission role. The CEO routes each task to the engineer
matching the task's `owner`, and the matched engineers collaborate to produce the
project's artifacts. The classic "Developer" is the Backend engineer.

All engineers write artifacts through the permission-scoped tool gateway
(scope: fs.write), with a direct-write fallback for bare unit tests."""

from __future__ import annotations

from ..orchestration.state import PipelineState
from ..tools.ingest import search_code
from .base import Agent

_BASE_SYSTEM = (
    "You are the {domain} Engineer of an AI software company. Generate "
    "production-ready code for the assigned tasks in your domain. Respond with "
    "JSON only: a mapping of filename -> file contents. Always include a pytest "
    "file named test_solution.py with meaningful assertions."
)


class EngineerAgent(Agent):
    """Base for all specialized engineers. Subclasses set `name`, `domain`, `role`."""

    domain: str = "Software"
    role: str = "backend"  # permission role used for tool calls

    async def run(self, state: PipelineState) -> dict:
        # The revision counter is bumped ONCE per build cycle by the engineering
        # node (not per engineer) — see graph.engineering. Engineers just read it.
        revision = state.get("revision", 0)
        feedback = ""
        if state.get("decision") == "reject":
            feedback = f"\n\nREVISION {revision}. Fix this QA failure:\n{state.get('qa_report', '')}"

        conventions = await self.recall("coding conventions and patterns")
        research = state.get("research", "")
        # Brownfield: when a codebase was ingested, ground the work in the most
        # relevant existing files so engineers extend the repo rather than
        # reinvent it. Greenfield runs simply get no code context.
        existing = await self._existing_code_context(state)
        user = (
            f"REQUIREMENT: {state['requirement']}\n"
            f"TASKS: {self._my_tasks(state)}"
            f"{chr(10) + 'Research:' + chr(10) + research if research else ''}"
            f"{chr(10) + 'Conventions:' + chr(10) + conventions if conventions else ''}"
            f"{existing}"
            f"{feedback}"
        )
        artifacts = await self.complete_json(
            _BASE_SYSTEM.format(domain=self.domain), user, default={}
        )

        self.ctx.workspace.mkdir(parents=True, exist_ok=True)
        for fname, content in artifacts.items():
            if self.ctx.tools is not None:
                await self.ctx.tools.call(
                    self.role, "fs_write",
                    {"workspace": str(self.ctx.workspace), "path": fname, "content": content},
                )
            else:
                (self.ctx.workspace / fname).write_text(content)
        await self.ctx.repo.save_artifacts(self.ctx.project, artifacts, revision)
        await self.ctx.repo.update_project(self.ctx.project, revision=revision)

        verb = "Revised" if feedback else "Implemented"
        await self.emit(f"{verb} {len(artifacts)} file(s): {', '.join(artifacts) or 'none'} "
                        f"(revision {revision}).")
        return {"artifacts": artifacts, "revision": revision}

    def _my_tasks(self, state: PipelineState) -> list:
        """Tasks routed to this engineer's domain (fall back to all tasks)."""
        tasks = state.get("tasks", [])
        mine = [t for t in tasks if t.get("owner") == self.role]
        return mine or tasks

    async def _existing_code_context(self, state: PipelineState) -> str:
        """Retrieve relevant existing-code excerpts for brownfield work."""
        codebase = state.get("codebase")
        if not codebase:
            return ""
        hits = await search_code(state.get("requirement", ""), codebase=codebase, k=4)
        if not hits:
            return ""
        await self.emit(f"Referencing {len(hits)} existing file(s) from '{codebase}'.")
        excerpts = "\n".join(
            f"--- {h['metadata'].get('path')} ---\n{h['text'][:600]}" for h in hits
        )
        return (f"{chr(10)}Existing codebase '{codebase}' — extend/modify these rather "
                f"than starting from scratch:{chr(10)}{excerpts}")


class FrontendEngineer(EngineerAgent):
    name = "frontend"
    domain = "Frontend"
    role = "frontend"


class BackendEngineer(EngineerAgent):
    name = "backend"
    domain = "Backend"
    role = "backend"


class DatabaseEngineer(EngineerAgent):
    name = "database"
    domain = "Database"
    role = "database"


class DevOpsEngineer(EngineerAgent):
    name = "devops-eng"
    domain = "DevOps"
    role = "devops"


class AIEngineer(EngineerAgent):
    name = "ai"
    domain = "AI"
    role = "ai"


# Map a task owner -> engineer class. Unknown owners route to Backend.
ENGINEERS: dict[str, type[EngineerAgent]] = {
    "frontend": FrontendEngineer,
    "backend": BackendEngineer,
    "database": DatabaseEngineer,
    "devops": DevOpsEngineer,
    "ai": AIEngineer,
}


async def run_aider_engineer(ctx, state: PipelineState, revision: int) -> dict:
    """Heavy-engineer backend: delegate the whole build to the Aider OSS agent.

    Aider edits the git workspace directly and produces a real multi-file,
    multi-language project; we read it back as the artifact map the pipeline
    expects. On a revision, the QA failure is fed into the instruction so Aider
    fixes the actual failures (same loop as the LLM engineers)."""
    from ..tools.aider_engineer import run_aider

    feedback = ""
    if state.get("decision") == "reject":
        feedback = (f"\n\nThe previous attempt FAILED QA. Fix these failures:\n"
                    f"{state.get('qa_report', '')}")
    tasks = state.get("tasks", [])
    task_lines = "\n".join(f"- [{t.get('owner', 'backend')}] {t.get('title')}"
                           for t in tasks) or "- Implement the requirement."
    message = (
        f"Requirement: {state['requirement']}\n\n"
        f"Build a complete, runnable, multi-file project. Plan:\n{task_lines}\n\n"
        f"Include tests (pytest for Python). Keep it minimal but correct.{feedback}"
    )
    result = await run_aider(ctx.workspace, message)
    artifacts = result["artifacts"]
    if artifacts:
        await ctx.repo.save_artifacts(ctx.project, artifacts, revision)
    await ctx.repo.update_project(ctx.project, revision=revision)
    preview = ", ".join(list(artifacts)[:8]) + ("…" if len(artifacts) > 8 else "")
    verb = "Revised" if feedback else "Produced"
    await ctx.emit("AIDER", f"{verb} {len(artifacts)} file(s): {preview or 'none'} "
                            f"(revision {revision}).")
    return artifacts


async def run_openhands_engineer(ctx, state: PipelineState, revision: int) -> dict:
    """Autonomous engineer backend: delegate the build to the OpenHands agent.

    OpenHands not only writes the multi-file project but RUNS and debugs it in the
    workspace itself (terminal + file-editor tools). We read the resulting tree
    back as the artifact map. On a revision the QA failure is fed in so it fixes
    the actual failures (same loop as the other backends)."""
    from ..tools.openhands_engineer import run_openhands

    feedback = ""
    if state.get("decision") == "reject":
        feedback = (f"\n\nThe previous attempt FAILED QA. Fix these failures:\n"
                    f"{state.get('qa_report', '')}")
    tasks = state.get("tasks", [])
    task_lines = "\n".join(f"- [{t.get('owner', 'backend')}] {t.get('title')}"
                           for t in tasks) or "- Implement the requirement."
    message = (
        f"Requirement: {state['requirement']}\n\n"
        f"Build a complete, runnable, multi-file project. Plan:\n{task_lines}\n\n"
        f"Write the code, then RUN the tests yourself and fix any failures until "
        f"they pass (use pytest for Python). Keep it minimal but correct.{feedback}"
    )
    result = await run_openhands(ctx.workspace, message)
    artifacts = result["artifacts"]
    if artifacts:
        await ctx.repo.save_artifacts(ctx.project, artifacts, revision)
    await ctx.repo.update_project(ctx.project, revision=revision)
    preview = ", ".join(list(artifacts)[:8]) + ("…" if len(artifacts) > 8 else "")
    verb = "Revised" if feedback else "Produced"
    await ctx.emit("OPENHANDS", f"{verb} {len(artifacts)} file(s): {preview or 'none'} "
                                f"(revision {revision}).")
    return artifacts


def engineers_for_tasks(tasks: list[dict]) -> list[type[EngineerAgent]]:
    """Distinct engineer classes needed for the planned tasks, Backend by default.

    Code-owning task owners only — non-engineering owners (docs, research) are
    handled by their own dedicated agents elsewhere in the pipeline."""
    NON_ENGINEER = {"docs", "research", "qa", "ceo"}
    owners = [t.get("owner", "backend") for t in tasks]
    code_owners = [o for o in owners if o not in NON_ENGINEER]
    seen: list[type[EngineerAgent]] = []
    for owner in code_owners:
        cls = ENGINEERS.get(owner, BackendEngineer)
        if cls not in seen:
            seen.append(cls)
    return seen or [BackendEngineer]
