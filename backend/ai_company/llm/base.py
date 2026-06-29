"""Provider-agnostic LLM interface.

All agents depend only on LLMProvider — swapping OpenAI <-> Anthropic <-> mock
changes nothing in agent code. Providers return an LLMResult carrying the text
plus token usage so the caller can meter cost."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class LLMMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class LLMResult:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0

    def json(self, default: Optional[dict] = None) -> dict:
        """Best-effort extraction of a JSON object from the response."""
        try:
            start, end = self.text.find("{"), self.text.rfind("}")
            if start != -1 and end != -1:
                return json.loads(self.text[start : end + 1])
        except Exception:
            pass
        return default if default is not None else {}


class LLMProvider(ABC):
    name: str = "base"

    def __init__(self, model: str, temperature: float = 0.2) -> None:
        self.model = model
        self.temperature = temperature

    @abstractmethod
    async def complete(self, system: str, user: str) -> LLMResult:
        """Return a completion for a system+user prompt."""

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """Rough token estimate (~4 chars/token) for providers that omit usage."""
        return max(1, len(re.findall(r"\S+", text)) * 4 // 3)
