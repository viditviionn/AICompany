"""Ollama provider: response parsing and factory routing (HTTP mocked)."""

import httpx

from ai_company import config
from ai_company.llm.factory import get_llm
from ai_company.llm.ollama_provider import OllamaProvider


class _FakeResp:
    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict:
        return {"message": {"content": "hello from llama"},
                "prompt_eval_count": 7, "eval_count": 4}


async def test_ollama_parses_chat_response(monkeypatch):
    async def fake_post(self, url, json=None):
        assert url.endswith("/api/chat")
        assert json["model"] == "llama3.2:3b"
        return _FakeResp()

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    p = OllamaProvider(url="http://ollama:11434", model="llama3.2:3b")
    r = await p.complete("system prompt", "user prompt")
    assert r.text == "hello from llama"
    assert r.input_tokens == 7 and r.output_tokens == 4
    assert r.model == "llama3.2:3b" and p.name == "ollama"


def test_factory_routes_to_ollama(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_URL", "http://ollama:11434")
    config.get_settings.cache_clear()
    try:
        assert get_llm().name == "ollama"
    finally:
        config.get_settings.cache_clear()
