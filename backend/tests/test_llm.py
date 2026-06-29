import json

from ai_company.llm.mock_provider import MockProvider
from ai_company.observability.metrics import CostTracker


async def test_mock_plan_returns_tasks():
    p = MockProvider()
    r = await p.complete("You are the CEO Agent. Break the requirement.", "REQUIREMENT: build x")
    data = json.loads(r.text)
    assert data["tasks"] and "project_title" in data
    assert r.input_tokens > 0 and r.output_tokens > 0


async def test_mock_dev_includes_tests():
    p = MockProvider()
    r = await p.complete("You are the Developer Agent.", "REQUIREMENT: x")
    files = json.loads(r.text)
    assert "solution.py" in files and "test_solution.py" in files


def test_cost_tracker_math():
    t = CostTracker()
    cost = t.record("gpt-4o-mini", 1_000_000, 1_000_000)
    assert round(cost, 2) == 0.75  # 0.15 in + 0.60 out
    assert t.calls == 1 and t.input_tokens == 1_000_000
