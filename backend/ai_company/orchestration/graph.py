"""The orchestration graph.

Nodes are async closures over a RunContext operating on the serializable
PipelineState. Runs on LangGraph when installed (real StateGraph with a
conditional edge on the CEO review gate); otherwise an equivalent built-in async
runner executes the same nodes and routing — so the system runs with zero extra
dependencies and scales to the real framework unchanged.

    START -> research -> ceo_plan -> engineering -> qa -> ceo_review
        review --approve--> docs -> create_pr -> ceo_report -> END
        review --reject---> engineering          (bounded revision loop)
        review --give_up--> ceo_report -> END

`engineering` routes each task to the specialized engineer matching its owner
(frontend/backend/database/devops/ai); `research` runs first to ground the plan,
and `docs` generates documentation once the work is approved.
"""

from __future__ import annotations

from ..agents.ceo import CEOAgent
from ..agents.documentation import DocumentationAgent
from ..agents.engineers import (
    engineers_for_tasks,
    run_aider_engineer,
    run_openhands_engineer,
)
from ..agents.qa import QAAgent
from ..agents.research import ResearchAgent
from ..config import get_settings
from ..observability.logging import get_logger
from ..tools.github import create_pull_request
from .approvals import Decision, approvals, plan_approvals
from .context import RunContext
from .state import PipelineState

log = get_logger(__name__)


def _build_nodes(ctx: RunContext):
    ceo, qa = CEOAgent(ctx), QAAgent(ctx)
    research, docs = ResearchAgent(ctx), DocumentationAgent(ctx)
    settings = get_settings()

    async def research_node(state: PipelineState) -> dict:
        return await research.run(state)

    async def ceo_plan(state: PipelineState) -> dict:
        return await ceo.plan(state)

    async def plan_gate(state: PipelineState) -> dict:
        """Plan-approval gate: pause after planning so a human can review, edit, or
        reject the task breakdown before any engineering work begins (mirrors the
        'Agent Action Plan' / Interactive Planning pattern). No-op when disabled."""
        if not settings.plan_approval:
            return {"plan_decision": "approve"}

        await ctx.repo.update_project(ctx.project, status="awaiting_plan_approval")
        await ctx.session.commit()
        await ctx.emit("CEO", f"Awaiting plan approval for {len(state.get('tasks', []))} "
                              f"task(s).")
        outcome = await plan_approvals.request(
            ctx.project.id,
            timeout=settings.approval_timeout_seconds,
            fallback=Decision("approve", "auto-approved (timeout)", "timeout"),
        )
        tasks = state.get("tasks", [])
        # The human may return an edited task list with the approval.
        if outcome.payload and isinstance(outcome.payload.get("tasks"), list):
            tasks = outcome.payload["tasks"]
            await ctx.repo.replace_tasks(ctx.project, tasks)
            await ctx.session.commit()
            await ctx.emit("HUMAN", f"Plan edited: {len(tasks)} task(s).")

        await ctx.repo.update_project(ctx.project, status="in_progress")
        await ctx.session.commit()
        actor = "HUMAN" if outcome.source == "human" else "CEO"
        await ctx.emit(actor, f"Plan {outcome.decision.upper()}"
                              f"{' — ' + outcome.notes if outcome.notes else ''}.")
        return {"plan_decision": outcome.decision, "tasks": tasks}

    async def engineering(state: PipelineState) -> dict:
        """Route tasks to the specialized engineers their owners require.

        The revision counter is bumped ONCE here, per build cycle — not once per
        engineer. Otherwise a multi-engineer project would burn through
        max_revisions N× too fast (e.g. two engineers => revision +2 each cycle,
        hitting the cap after half the intended retries)."""
        revision = state.get("revision", 0) + (1 if state.get("decision") == "reject" else 0)
        state = {**state, "revision": revision}

        # Heavy-engineer backends: delegate the whole build to an OSS code agent.
        # Each falls back to the built-in engineers if its tool isn't available,
        # so these are safe to leave enabled.
        if settings.engineer_backend == "openhands":
            from ..tools.openhands_engineer import openhands_available
            if openhands_available():
                artifacts = await run_openhands_engineer(ctx, state, revision)
                return {"artifacts": artifacts, "revision": revision}
            log.warning("openhands_unavailable_falling_back", py=settings.openhands_python)
        elif settings.engineer_backend == "aider":
            from ..tools.aider_engineer import aider_available
            if aider_available():
                artifacts = await run_aider_engineer(ctx, state, revision)
                return {"artifacts": artifacts, "revision": revision}
            log.warning("aider_unavailable_falling_back", bin=settings.aider_bin)

        classes = engineers_for_tasks(state.get("tasks", []))
        if len(classes) > 1:
            await ctx.emit("CEO",
                           "Assigning " + ", ".join(c.__name__ for c in classes) + ".")
        # Each engineer's artifacts accumulate (merged by filename); they share
        # the single per-cycle revision.
        artifacts: dict = {}
        for cls in classes:
            result = await cls(ctx).run(state)
            artifacts.update(result.get("artifacts", {}))
            state = {**state, **result, "artifacts": artifacts}
        return {"artifacts": artifacts, "revision": revision}

    async def docs_node(state: PipelineState) -> dict:
        return await docs.run(state)

    async def qa_node(state: PipelineState) -> dict:
        return await qa.run(state)

    async def ceo_review(state: PipelineState) -> dict:
        # The CEO always forms a recommendation from the QA result.
        rec = await ceo.review(state)
        if not settings.human_approval:
            return rec

        # Human-in-the-loop: pause and wait for an explicit decision, falling
        # back to the CEO's recommendation if no human responds in time.
        await ctx.repo.update_project(ctx.project, status="awaiting_approval")
        await ctx.session.commit()
        await ctx.emit("CEO", f"Awaiting human approval (recommended: {rec['decision']}).")
        outcome = await approvals.request(
            ctx.project.id,
            timeout=settings.approval_timeout_seconds,
            fallback=Decision(rec["decision"], rec.get("review_notes", ""), "timeout"),
        )
        await ctx.repo.update_project(ctx.project, decision=outcome.decision,
                                      status="in_progress")
        await ctx.session.commit()
        actor = "HUMAN" if outcome.source == "human" else "CEO"
        await ctx.emit(actor, f"Decision: {outcome.decision.upper()} — "
                              f"{outcome.notes or '(' + outcome.source + ')'}")
        return {"decision": outcome.decision, "review_notes": outcome.notes}

    async def create_pr(state: PipelineState) -> dict:
        args = {
            "workspace": str(ctx.workspace),
            "title": state.get("title", ""),
            "requirement": state["requirement"],
            "artifacts": state.get("artifacts", {}),
            "qa_passed": state.get("qa_passed", False),
            "qa_report": state.get("qa_report", ""),
            "revision": state.get("revision", 0),
        }
        if ctx.tools is not None:
            # Routed through the gateway: only devops holds the github.pr scope.
            result = await ctx.tools.call("devops", "github_pr", args)
            url, branch = result["pr_url"], result["branch"]
        else:
            url, branch = await create_pull_request(
                ctx.workspace, args["title"], args["requirement"], args["artifacts"],
                args["qa_passed"], args["qa_report"], args["revision"],
            )
        await ctx.repo.update_project(ctx.project, pr_url=url)
        await ctx.emit("DEVOPS", f"Pull request ready: {url}")
        return {"pr_url": url, "pr_branch": branch}

    async def ceo_report(state: PipelineState) -> dict:
        return await ceo.report(state)

    return {
        "research": research_node, "ceo_plan": ceo_plan, "plan_gate": plan_gate,
        "engineering": engineering, "qa": qa_node, "ceo_review": ceo_review,
        "docs": docs_node, "create_pr": create_pr, "ceo_report": ceo_report,
    }


def _route_plan(state: PipelineState) -> str:
    """After the plan gate: proceed to engineering, or end if the plan was rejected."""
    return "approve" if state.get("plan_decision", "approve") == "approve" else "reject"


def _route(state: PipelineState) -> str:
    if state.get("decision") == "approve":
        return "approve"
    if state.get("revision", 0) >= state.get("max_revisions", 2):
        return "give_up"
    return "reject"


async def execute(ctx: RunContext, state: PipelineState) -> PipelineState:
    nodes = _build_nodes(ctx)
    try:
        import langgraph  # noqa: F401

        return await _run_langgraph(nodes, state)
    except ImportError:
        return await _run_fallback(nodes, state)


async def _run_langgraph(nodes: dict, state: PipelineState) -> PipelineState:
    from langgraph.graph import END, START, StateGraph

    g = StateGraph(PipelineState)
    for name, fn in nodes.items():
        g.add_node(name, fn)
    g.add_edge(START, "research")
    g.add_edge("research", "ceo_plan")
    g.add_edge("ceo_plan", "engineering")
    g.add_edge("engineering", "qa")
    g.add_edge("qa", "ceo_review")
    g.add_conditional_edges("ceo_review", _route,
                            {"approve": "docs", "reject": "engineering", "give_up": "ceo_report"})
    g.add_edge("docs", "create_pr")
    g.add_edge("create_pr", "ceo_report")
    g.add_edge("ceo_report", END)
    log.info("orchestrator_backend", backend="langgraph")
    app = g.compile()
    return await app.ainvoke(state, config={"recursion_limit": 50})


async def _run_fallback(nodes: dict, state: PipelineState) -> PipelineState:
    log.info("orchestrator_backend", backend="builtin")
    state = {**state, **await nodes["research"](state)}
    state = {**state, **await nodes["ceo_plan"](state)}
    state = {**state, **await nodes["plan_gate"](state)}
    if _route_plan(state) == "reject":
        # Plan rejected by the human — skip engineering and report.
        return {**state, **await nodes["ceo_report"](state)}
    while True:
        state = {**state, **await nodes["engineering"](state)}
        state = {**state, **await nodes["qa"](state)}
        state = {**state, **await nodes["ceo_review"](state)}
        route = _route(state)
        if route == "approve":
            state = {**state, **await nodes["docs"](state)}
            state = {**state, **await nodes["create_pr"](state)}
            break
        if route == "give_up":
            break
    state = {**state, **await nodes["ceo_report"](state)}
    return state
