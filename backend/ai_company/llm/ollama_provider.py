"""Ollama provider — local/self-hosted models over HTTP (no API cost).

Talks to an Ollama server's /api/chat endpoint (e.g. the shared `ollama`
container on the VPS at http://ollama:11434, model llama3.2:3b). Uses httpx
(already a dependency) so there's no extra SDK. Token counts come from Ollama's
prompt_eval_count / eval_count when present."""

from __future__ import annotations

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from .base import LLMProvider, LLMResult

DEFAULT_MODEL = "llama3.2:3b"
DEFAULT_URL = "http://localhost:11434"


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, url: str = "", model: str = "", temperature: float = 0.2) -> None:
        super().__init__(model or DEFAULT_MODEL, temperature)
        self.url = (url or DEFAULT_URL).rstrip("/")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10), reraise=True)
    async def complete(self, system: str, user: str) -> LLMResult:
        payload = {
            "model": self.model,
            "stream": False,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "options": {"temperature": self.temperature},
        }
        # Local models can be slow on CPU; allow a generous read timeout.
        async with httpx.AsyncClient(timeout=httpx.Timeout(600.0, connect=10.0)) as client:
            resp = await client.post(f"{self.url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()
        return LLMResult(
            text=data.get("message", {}).get("content", ""),
            model=self.model,
            input_tokens=int(data.get("prompt_eval_count", 0) or 0),
            output_tokens=int(data.get("eval_count", 0) or 0),
        )
