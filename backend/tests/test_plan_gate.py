"""Sprint 1: structured WHY/WHAT/HOW intake + plan-approval gate."""

import asyncio

from ai_company.memory.db import get_session, init_db
from ai_company.memory.repository import Repository
from ai_company.orchestration.approvals import plan_approvals
from ai_company.orchestration.runner import run_project
from ai_company.orchestration.state import compose_requirement


def test_compose_requirement_structured():
    out = compose_requirement(why="ship fast", what="a slugify fn", how="stdlib only")
    assert "WHY" in out and "WHAT" in out and "HOW" in out
    assert "slugify" in out


def test_compose_requirement_falls_back_to_raw():
    assert compose_requirement(requirement="just this") == "just this"


async def test_structured_intake_runs():
    await init_db()
    result = await run_project(why="Make titles URL-safe",
                               what="A slugify utility", how="No dependencies")
    assert result["qa_passed"] is True


async def test_plan_gate_disabled_by_default_runs_straight_through():
    await init_db()
    result = await run_project("Build a slugify utility")
    assert result["qa_passed"] is True  # no gate => completes


async def test_plan_gate_approve_with_edits(monkeypatch):
    monkeypatch.setenv("PLAN_APPROVAL", "1")
    monkeypatch.setenv("APPROVAL_TIMEOUT_SECONDS", "5")
    await init_db()

    edited = [{"title": "Implement slugify", "owner": "backend"},
              {"title": "Write tests", "owner": "backend"}]

    async def approver(pid: int):
        for _ in range(100):
            if plan_approvals.is_pending(pid):
                plan_approvals.resolve(pid, "approve", "looks good",
                                       {"tasks": edited})
                return
            await asyncio.sleep(0.02)

    async def on_start(pid: int):
        asyncio.create_task(approver(pid))

    result = await run_project("Build a slugify utility", on_start=on_start)
    assert result["qa_passed"] is True

    async with get_session() as session:
        repo = Repository(session)
        tasks = await repo.list_tasks(result["project_id"])
        # The human-edited task list replaced the CEO's original plan.
        assert [t.title for t in tasks] == [t["title"] for t in edited]
        events = await repo.events(result["project_id"])
        assert any(e.agent == "HUMAN" and "edited" in e.message.lower() for e in events)


async def test_plan_gate_reject_stops_before_engineering(monkeypatch):
    monkeypatch.setenv("PLAN_APPROVAL", "1")
    monkeypatch.setenv("APPROVAL_TIMEOUT_SECONDS", "5")
    await init_db()

    async def rejecter(pid: int):
        for _ in range(100):
            if plan_approvals.is_pending(pid):
                plan_approvals.resolve(pid, "reject", "not what we want")
                return
            await asyncio.sleep(0.02)

    async def on_start(pid: int):
        asyncio.create_task(rejecter(pid))

    result = await run_project("Build a slugify utility", on_start=on_start)
    assert result["qa_passed"] is not True  # never reached QA

    async with get_session() as session:
        repo = Repository(session)
        project = await repo.get_project(result["project_id"])
        assert project.status == "rejected"
        events = await repo.events(result["project_id"])
        agents = {e.agent for e in events}
        # Engineering never ran.
        assert "BACKEND" not in agents
