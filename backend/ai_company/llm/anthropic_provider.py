"""Anthropic (Claude) provider (lazy SDK import + retry)."""

from __future__ import annotations

from tenacity import retry, stop_after_attempt, wait_exponential

from .base import LLMProvider, LLMResult

DEFAULT_MODEL = "claude-3-5-sonnet-20241022"


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str = "", temperature: float = 0.2) -> None:
        super().__init__(model or DEFAULT_MODEL, temperature)
        from anthropic import AsyncAnthropic  # lazy

        self._client = AsyncAnthropic(api_key=api_key)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10), reraise=True)
    async def complete(self, system: str, user: str) -> LLMResult:
        resp = await self._client.messages.create(
            model=self.model,
            temperature=self.temperature,
            max_tokens=4096,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(block.text for block in resp.content if block.type == "text")
        return LLMResult(
            text=text,
            model=self.model,
            input_tokens=resp.usage.input_tokens,
            output_tokens=resp.usage.output_tokens,
        )
