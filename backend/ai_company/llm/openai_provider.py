"""OpenAI provider (lazy SDK import + retry)."""

from __future__ import annotations

from tenacity import retry, stop_after_attempt, wait_exponential

from .base import LLMProvider, LLMResult

DEFAULT_MODEL = "gpt-4o-mini"


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(self, api_key: str, model: str = "", temperature: float = 0.2) -> None:
        super().__init__(model or DEFAULT_MODEL, temperature)
        from openai import AsyncOpenAI  # lazy: only needed on the real path

        self._client = AsyncOpenAI(api_key=api_key)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10), reraise=True)
    async def complete(self, system: str, user: str) -> LLMResult:
        resp = await self._client.chat.completions.create(
            model=self.model,
            temperature=self.temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        usage = resp.usage
        return LLMResult(
            text=resp.choices[0].message.content or "",
            model=self.model,
            input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            output_tokens=getattr(usage, "completion_tokens", 0) or 0,
        )
