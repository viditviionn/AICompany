"""Human-in-the-loop approval gate: pause, resolve, and timeout fallback."""

import asyncio

from ai_company.memory.db import get_session, init_db
from ai_company.memory.repository import Repository
from ai_company.orchestration.approvals import ApprovalRegistry, Decision, approvals
from ai_company.orchestration.runner import run_project


async def test_registry_resolve_releases_waiter():
    reg = ApprovalRegistry()

    async def waiter():
        return await reg.request(1, timeout=5, fallback=Decision("reject", "", "timeout"))

    task = asyncio.create_task(waiter())
    await asyncio.sleep(0.05)
    assert reg.is_pending(1)
    assert reg.resolve(1, "approve", "ship it") is True

    result = await task
    assert result.decision == "approve" and result.source == "human"


async def test_registry_timeout_uses_fallback():
    reg = ApprovalRegistry()
    result = await reg.request(2, timeout=0.05,
                               fallback=Decision("approve", "auto", "timeout"))
    assert result.decision == "approve" and result.source == "timeout"


async def test_human_approval_in_full_run(monkeypatch):
    monkeypatch.setenv("HUMAN_APPROVAL", "1")
    # Generous timeout: the full pipeline (incl. QA shelling out to pytest) can
    # take tens of seconds under load; a short timeout makes the gate fall back
    # before the resolver fires, which would test timeout-fallback, not the human
    # path. The resolver below still responds within ~2s of the gate opening.
    monkeypatch.setenv("APPROVAL_TIMEOUT_SECONDS", "120")
    await init_db()

    # Resolve the approval as soon as the project starts waiting.
    async def resolver(pid: int):
        # Poll until the gate opens (the run may take tens of seconds to reach it).
        for _ in range(6000):
            if approvals.is_pending(pid):
                approvals.resolve(pid, "approve", "looks good")
                return
            await asyncio.sleep(0.02)

    async def on_start(pid: int):
        asyncio.create_task(resolver(pid))

    result = await run_project("Build a slugify utility", on_start=on_start)
    assert result["qa_passed"] is True

    async with get_session() as session:
        events = await Repository(session).events(result["project_id"])
        agents = {e.agent for e in events}
        assert "HUMAN" in agents  # the human decision was recorded on the feed
