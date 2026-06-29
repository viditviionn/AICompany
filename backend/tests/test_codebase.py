"""Sprint 2: codebase ingestion, Q&A, and brownfield engineering."""

from pathlib import Path

import pytest

from ai_company.agents.codebase_qa import CodebaseQA
from ai_company.llm.factory import get_llm
from ai_company.memory.db import get_session, init_db
from ai_company.memory.repository import Repository
from ai_company.tools.ingest import ingest_codebase, search_code


def _make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "sample_repo"
    (repo / "src").mkdir(parents=True)
    (repo / "src" / "auth.py").write_text(
        "def login(user, password):\n"
        "    '''Authenticate a user against the credential store.'''\n"
        "    return check_credentials(user, password)\n"
    )
    (repo / "src" / "billing.py").write_text(
        "def charge(account, amount):\n"
        "    '''Charge an account a dollar amount via the payment gateway.'''\n"
        "    return gateway.charge(account, amount)\n"
    )
    (repo / "README.md").write_text("# Sample\nA tiny app with auth and billing.\n")
    # Things that must be skipped:
    (repo / "node_modules").mkdir()
    (repo / "node_modules" / "junk.js").write_text("module.exports = {}\n")
    (repo / ".aicompanyignore").write_text("billing.py\n")
    return repo


async def test_ingest_walks_filters_and_indexes(tmp_path):
    result = await ingest_codebase(str(_make_repo(tmp_path)), name="sample")
    paths = {f.path for f in result.files}
    assert "src/auth.py" in paths
    assert "README.md" in paths
    # .aicompanyignore excludes billing.py; node_modules is skipped.
    assert not any("billing" in p for p in paths)
    assert not any("node_modules" in p for p in paths)
    assert result.total_bytes > 0


async def test_search_code_retrieves_relevant_file(tmp_path):
    await ingest_codebase(str(_make_repo(tmp_path)), name="sample")
    hits = await search_code("how does user authentication work", codebase="sample")
    assert hits
    assert any("auth.py" in h["metadata"].get("path", "") for h in hits)


async def test_codebase_persisted(tmp_path):
    await init_db()
    result = await ingest_codebase(str(_make_repo(tmp_path)), name="sample")
    async with get_session() as session:
        repo = Repository(session)
        cb = await repo.create_codebase(result.name, result.source, result.files,
                                        result.total_bytes)
        assert cb.status == "ready" and cb.file_count == len(result.files)
        files = await repo.codebase_files(cb.id)
        assert any(f.path == "src/auth.py" for f in files)
        listed = await repo.list_codebases()
        assert any(c.name == "sample" for c in listed)


async def test_qa_returns_answer_with_citations(tmp_path):
    await ingest_codebase(str(_make_repo(tmp_path)), name="sample")
    qa = CodebaseQA(get_llm())
    result = await qa.ask("Where is authentication handled?", codebase="sample")
    assert "answer" in result
    assert any("auth.py" in c for c in result["citations"])


async def test_qa_no_codebase_is_graceful():
    qa = CodebaseQA(get_llm())
    result = await qa.ask("anything", codebase="does-not-exist")
    assert result["citations"] == []


async def test_brownfield_engineer_references_existing_code(tmp_path):
    from ai_company.orchestration.runner import run_project

    await init_db()
    await ingest_codebase(str(_make_repo(tmp_path)), name="sample")

    seen: list[tuple[str, str]] = []

    async def emit(agent: str, message: str) -> None:
        seen.append((agent, message))

    result = await run_project("Add password reset to the auth module",
                               emit=emit, codebase="sample")
    # The brownfield run completes...
    assert result["qa_passed"] is True
    # ...and an engineer announced it referenced existing files from the codebase.
    messages = " ".join(m.lower() for _, m in seen)
    assert "existing file" in messages


async def test_brownfield_context_injected_for_engineer(tmp_path):
    """Unit check: an engineer pulls existing-code context when a codebase is set."""
    from ai_company.agents.engineers import BackendEngineer
    from ai_company.orchestration.state import initial_state

    await init_db()
    await ingest_codebase(str(_make_repo(tmp_path)), name="sample")

    class _Ctx:  # minimal stand-in; only emit + name are exercised here
        def __init__(self):
            self.emitted: list[str] = []

        async def emit(self, agent, message):
            self.emitted.append(message)

    eng = BackendEngineer.__new__(BackendEngineer)
    eng.ctx = _Ctx()
    state = initial_state("Add password reset to the auth module", 1, 2,
                          codebase="sample")
    context = await eng._existing_code_context(state)
    assert "sample" in context
    assert "auth.py" in context
    assert any("existing file" in m.lower() for m in eng.ctx.emitted)
