"""Regression: the revision counter is bumped once per build cycle, not once per
engineer. Previously each engineer incremented it, so multi-engineer projects
burned through max_revisions N× too fast."""

from __future__ import annotations

from ai_company.agents.engineers import AIEngineer, BackendEngineer
from ai_company.llm.factory import get_llm
from ai_company.memory.db import get_session, init_db
from ai_company.memory.repository import Repository
from ai_company.observability.metrics import CostTracker
from ai_company.orchestration.context import RunContext


async def test_engineers_do_not_each_bump_revision(tmp_path):
    await init_db()
    async with get_session() as session:
        repo = Repository(session)
        project = await repo.create_project("Build a utility")
        await session.commit()
        ctx = RunContext(
            session=session, repo=repo, project=project,
            llm=get_llm(), cost=CostTracker(),
            workspace=tmp_path / "ws", max_revisions=4, tools=None,
        )
        # Simulate a rejected cycle whose revision was already bumped to 2 by the
        # engineering node. Two engineers run; neither should bump it further.
        state = {"requirement": "r", "tasks": [], "decision": "reject",
                 "revision": 2, "qa_report": "boom"}

        r1 = await BackendEngineer(ctx).run(state)
        r2 = await AIEngineer(ctx).run({**state, **r1})

        assert r1["revision"] == 2
        assert r2["revision"] == 2
