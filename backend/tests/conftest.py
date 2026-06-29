"""Test fixtures: force the zero-dependency dev path (mock LLM, SQLite, in-memory
vectors) and reset module singletons between tests."""

from __future__ import annotations

import pytest

from ai_company.config import get_settings


@pytest.fixture(autouse=True)
def _env(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    # Force the deterministic mock provider. Settings.resolved_provider() auto-
    # promotes to a real provider if an API key is present (even via a local
    # backend/.env), so blank the keys here to keep tests hermetic and offline.
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("VECTOR_BACKEND", "memory")
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{tmp_path}/test.db")
    monkeypatch.setenv("WORKSPACE_DIR", str(tmp_path / "workspace"))
    monkeypatch.delenv("FORCE_QA_FAIL", raising=False)
    monkeypatch.delenv("HUMAN_APPROVAL", raising=False)
    monkeypatch.delenv("PLAN_APPROVAL", raising=False)

    get_settings.cache_clear()
    import ai_company.memory.db as db
    db._engine = None
    db._sessionmaker = None
    import ai_company.memory.vector as vector
    vector._store = None
    import ai_company.queue.factory as qf
    qf.reset_bus()

    yield
    get_settings.cache_clear()
