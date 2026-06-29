"""CEO Agent: plans the project, runs the approve/reject gate, writes the report."""

from __future__ import annotations

from ..memory.models import Project
from ..orchestration.state import PipelineState
from .base import Agent

PLAN_SYSTEM = (
    "You are the CEO Agent of an AI software company. Break a software requirement "
    "into an execution plan. Respond with JSON only: "
    '{"project_title": str, "tasks": [{"id": int, "title": str, "owner": str}]}. '
    "owner is one of: frontend, backend, database, devops, ai, docs."
)
REVIEW_SYSTEM = (
    "You are the CEO Agent reviewing a deliverable. Based on the QA result, decide "
    'whether to approve or reject. Respond with JSON only: {"decision": "approve"|"reject", "notes": str}.'
)
REPORT_SYSTEM = (
    "You are the CEO Agent. Write a concise (4-6 sentence) executive report "
    "summarizing the delivered work for a non-technical stakeholder."
)


class CEOAgent(Agent):
    name = "ceo"

    async def plan(self, state: PipelineState) -> dict:
        context = await self.recall(state["requirement"])
        user = f"REQUIREMENT: {state['requirement']}"
        if context:
            user += f"\n\nRelevant prior knowledge:\n{context}"
        plan = await self.complete_json(PLAN_SYSTEM, user,
                                        default={"project_title": "New Feature", "tasks": []})
        title = plan.get("project_title", "New Feature")
        tasks = plan.get("tasks", [])

        project: Project = self.ctx.project
        await self.ctx.repo.update_project(project, title=title, status="in_progress")
        await self.ctx.repo.add_tasks(project, tasks)
        await self.emit(f"Planned '{title}' into {len(tasks)} task(s).")
        for t in tasks:
            await self.emit(f"  #{t.get('id')} [{t.get('owner', 'backend')}] {t.get('title')}")
        await self.remember(f"Project '{title}' for requirement: {state['requirement']}",
                            {"project_id": project.id})
        return {"title": title, "tasks": tasks}

    async def review(self, state: PipelineState) -> dict:
        user = f"QA_PASSED={state.get('qa_passed')}\nQA_REPORT:\n{state.get('qa_report', '')}"
        result = await self.complete_json(REVIEW_SYSTEM, user,
                                          default={"decision": "reject", "notes": "Unparseable QA."})
        decision = result.get("decision", "reject")
        notes = result.get("notes", "")
        await self.ctx.repo.update_project(self.ctx.project, decision=decision)
        await self.emit(f"Review: {decision.upper()} — {notes}")
        return {"decision": decision, "review_notes": notes}

    async def report(self, state: PipelineState) -> dict:
        body = await self.complete(REPORT_SYSTEM,
                                   f"PROJECT: {state.get('title')}\nPR: {state.get('pr_url')}")
        files = ", ".join(state.get("artifacts", {}).keys()) or "none"
        docs = ", ".join(state.get("docs", {}).keys()) or "none"
        report = (
            f"{body}\n\n"
            f"- Project: {state.get('title')}\n"
            f"- Files delivered: {files}\n"
            f"- Documentation: {docs}\n"
            f"- QA: {'PASSED' if state.get('qa_passed') else 'FAILED'} "
            f"after {state.get('revision', 0)} revision(s)\n"
            f"- Pull request: {state.get('pr_url') or 'n/a'}\n"
            f"- LLM cost: ${self.ctx.cost.cost_usd:.6f} over {self.ctx.cost.calls} call(s)\n"
        )
        if state.get("plan_decision") == "reject":
            status = "rejected"  # human rejected the plan before any work began
        elif state.get("qa_passed"):
            status = "completed"
        else:
            status = "failed"
        await self.ctx.repo.update_project(self.ctx.project, final_report=report,
                                           status=status, cost_usd=self.ctx.cost.cost_usd)
        await self.emit("Final executive report generated.")
        return {"final_report": report}

    async def run(self, state: PipelineState) -> dict:  # not used; CEO has phase methods
        return {}
