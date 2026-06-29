"""Token / cost metering for LLM usage.

Per-provider/model pricing (USD per 1M tokens). A CostTracker accumulates usage
across a run so the CEO report and dashboard can show spend. Unknown models are
metered at zero cost but still counted in tokens (logged as a warning upstream)."""

from __future__ import annotations

from dataclasses import dataclass, field

# USD per 1M tokens (input, output). Approximate; update as pricing changes.
PRICING: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "claude-3-5-haiku": (0.80, 4.00),
    "claude-3-5-sonnet": (3.00, 15.00),
    "mock": (0.0, 0.0),
}


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class CostTracker:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    by_model: dict[str, Usage] = field(default_factory=dict)

    def record(self, model: str, input_tokens: int, output_tokens: int) -> float:
        in_rate, out_rate = PRICING.get(model, PRICING.get(_family(model), (0.0, 0.0)))
        cost = input_tokens / 1_000_000 * in_rate + output_tokens / 1_000_000 * out_rate
        self.calls += 1
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.cost_usd += cost
        u = self.by_model.setdefault(model, Usage())
        u.input_tokens += input_tokens
        u.output_tokens += output_tokens
        return cost

    def summary(self) -> dict:
        return {
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cost_usd": round(self.cost_usd, 6),
        }


def _family(model: str) -> str:
    """Map a versioned model id to a pricing family key."""
    for key in PRICING:
        if model.startswith(key):
            return key
    return model
