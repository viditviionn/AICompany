"""Stage 3: specialized engineer routing, documentation, and research."""

from ai_company.agents.engineers import (
    BackendEngineer,
    DatabaseEngineer,
    FrontendEngineer,
    engineers_for_tasks,
)
from ai_company.memory.db import get_session, init_db
from ai_company.memory.repository import Repository
from ai_company.memory.vector import get_vector_store
from ai_company.orchestration.runner import run_project


def test_routing_picks_distinct_engineers():
    tasks = [
        {"id": 1, "owner": "frontend", "title": "UI"},
        {"id": 2, "owner": "database", "title": "schema"},
        {"id": 3, "owner": "frontend", "title": "more UI"},
        {"id": 4, "owner": "docs", "title": "docs"},  # non-engineer, excluded
    ]
    classes = engineers_for_tasks(tasks)
    assert FrontendEngineer in classes and DatabaseEngineer in classes
    assert len(classes) == 2  # deduped, docs excluded


def test_routing_defaults_to_backend():
    assert engineers_for_tasks([]) == [BackendEngineer]
    assert engineers_for_tasks([{"id": 1, "owner": "docs", "title": "x"}]) == [BackendEngineer]


async def test_full_run_includes_research_and_docs():
    await init_db()
    result = await run_project("Build a slugify utility")

    assert result["qa_passed"] is True
    # Documentation agent produced docs that ride along in the PR.
    assert "README.md" in result["docs"]

    async with get_session() as session:
        events = await Repository(session).events(result["project_id"])
        agents = {e.agent for e in events}
        # Research runs first, docs after approval, backend engineer implements.
        assert {"RESEARCH", "DOCS", "BACKEND", "QA", "DEVOPS", "CEO"} <= agents


async def test_research_is_remembered_for_future_projects():
    await init_db()
    await run_project("Build a unique-token generator")
    hits = await get_vector_store().search("unique-token generator", k=5)
    assert any(h["metadata"].get("kind") == "research" for h in hits)
