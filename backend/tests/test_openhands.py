"""OpenHands autonomous engineer backend: config + safe fallback.

Hermetic — never invokes the real OpenHands SDK. The end-to-end behavior
(autonomous multi-file build + self-run tests) is exercised manually via
scripts/walkthrough.py with ENGINEER_BACKEND=openhands."""

from __future__ import annotations

import pytest

from ai_company.config import get_settings
from ai_company.tools.openhands_engineer import openhands_available, run_openhands


def test_engineer_backend_supports_openhands():
    # The literal accepts "openhands"; default stays "llm".
    assert get_settings().engineer_backend == "llm"


def test_openhands_unavailable_when_unconfigured():
    get_settings.cache_clear()
    assert openhands_available() is False  # openhands_python defaults to ""


def test_openhands_unavailable_when_path_missing(monkeypatch):
    monkeypatch.setenv("OPENHANDS_PYTHON", "/no/such/python-xyz123")
    get_settings.cache_clear()
    assert openhands_available() is False


async def test_run_openhands_raises_without_interpreter(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENHANDS_PYTHON", "/no/such/python-xyz123")
    get_settings.cache_clear()
    with pytest.raises(FileNotFoundError):
        await run_openhands(tmp_path, "build something")


async def test_full_run_falls_back_when_openhands_missing(monkeypatch):
    """ENGINEER_BACKEND=openhands but no interpreter -> fall back to LLM engineers
    and still complete."""
    monkeypatch.setenv("ENGINEER_BACKEND", "openhands")
    monkeypatch.setenv("OPENHANDS_PYTHON", "")
    get_settings.cache_clear()
    from ai_company.memory.db import init_db
    from ai_company.orchestration.runner import run_project

    await init_db()
    result = await run_project("Build a slugify utility")
    assert result["qa_passed"] is True
