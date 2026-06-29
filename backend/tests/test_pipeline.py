from ai_company.memory.db import get_session, init_db
from ai_company.memory.repository import Repository
from ai_company.orchestration.runner import run_project


async def test_full_run_passes_and_persists():
    await init_db()
    result = await run_project("Build a slugify utility")

    assert result["qa_passed"] is True
    assert result["pr_url"]
    assert result["final_report"]
    assert result["cost"]["calls"] >= 3  # plan + dev + review + report

    # State + activity feed are persisted.
    async with get_session() as session:
        repo = Repository(session)
        project = await repo.get_project(result["project_id"])
        assert project is not None and project.status == "completed"
        events = await repo.events(project.id)
        agents = {e.agent for e in events}
        assert {"CEO", "BACKEND", "QA", "DEVOPS"} <= agents  # Developer == Backend engineer


async def test_revision_loop_recovers(monkeypatch):
    monkeypatch.setenv("FORCE_QA_FAIL", "1")  # fail once, then pass
    await init_db()
    result = await run_project("Build a slugify utility")

    assert result["revision"] == 1
    assert result["qa_passed"] is True


async def test_live_events_are_emitted():
    await init_db()
    seen = []

    async def emit(agent: str, message: str) -> None:
        seen.append((agent, message))

    await run_project("Build a slugify utility", emit=emit)
    assert any(a == "CEO" for a, _ in seen)
    assert any(a == "DEVOPS" for a, _ in seen)
