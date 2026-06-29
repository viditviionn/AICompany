"""Aider heavy-engineer backend: config default + safe fallback.

These stay hermetic — they never invoke the real aider binary. The end-to-end
behavior (real multi-file generation) is exercised manually via
scripts/walkthrough.py with ENGINEER_BACKEND=aider."""

from __future__ import annotations

import pytest

from ai_company.config import get_settings
from ai_company.tools.aider_engineer import aider_available, run_aider


def test_engineer_backend_defaults_to_llm():
    # Default must stay "llm" so existing behavior/tests are unaffected.
    assert get_settings().engineer_backend == "llm"


def test_aider_unavailable_when_binary_missing(monkeypatch):
    monkeypatch.setenv("AIDER_BIN", "definitely-not-a-real-binary-xyz123")
    get_settings.cache_clear()
    assert aider_available() is False


async def test_run_aider_raises_without_binary(monkeypatch, tmp_path):
    monkeypatch.setenv("AIDER_BIN", "definitely-not-a-real-binary-xyz123")
    get_settings.cache_clear()
    with pytest.raises(FileNotFoundError):
        await run_aider(tmp_path, "build something")


async def test_full_run_unaffected_when_aider_selected_but_missing(monkeypatch):
    """With ENGINEER_BACKEND=aider but no binary, the pipeline must fall back to
    the built-in LLM engineers and still complete."""
    monkeypatch.setenv("ENGINEER_BACKEND", "aider")
    monkeypatch.setenv("AIDER_BIN", "definitely-not-a-real-binary-xyz123")
    get_settings.cache_clear()
    from ai_company.memory.db import init_db
    from ai_company.orchestration.runner import run_project

    await init_db()
    result = await run_project("Build a slugify utility")
    assert result["qa_passed"] is True  # fell back to the LLM/mock engineers
