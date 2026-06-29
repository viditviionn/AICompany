"""QA Agent: runs the test suite and produces a QA report.

Executes tests through the permission-scoped tool gateway (scope: test.run),
demonstrating least-privilege tool access. The actual runner (pytest, or a
built-in fallback) lives in tools/testrunner.py and is shared with the
`run_tests` MCP tool.

To avoid "self-graded" QA — where the engineer writes both the code and the
tests, so a lenient test can rubber-stamp buggy code — QA also generates an
INDEPENDENT acceptance-test file from the requirement (not from the engineer's
tests) and runs it alongside. Derived expectations come from the requirement, so
real bugs (e.g. mishandled edge cases) get caught even if the engineer's own
tests don't probe them."""

from __future__ import annotations

import os
from pathlib import Path

from ..orchestration.state import PipelineState
from ..tools.testrunner import run_test_suite
from .base import Agent

ACCEPTANCE_SYSTEM = (
    "You are an INDEPENDENT QA engineer — not the author of the code. Given a "
    "REQUIREMENT and the delivered source files, write a pytest file that verifies "
    "the requirement is actually met, focusing on correctness and tricky edge "
    "cases (e.g. consecutive capitals, empty input, numbers, unicode, boundaries). "
    "Derive every expected output from the REQUIREMENT itself — do NOT assume the "
    "provided implementation is correct; it may be buggy. Import the delivered "
    "modules by filename without the .py extension. Respond with JSON only: "
    '{"test_acceptance.py": "<full pytest source>"}.'
)


class QAAgent(Agent):
    name = "qa"

    async def run(self, state: PipelineState) -> dict:
        # Demo hook: force one failure to exercise the revision loop.
        if os.environ.get("FORCE_QA_FAIL") == "1" and state.get("revision", 0) == 0:
            await self.emit("FAILED (forced demo failure).")
            return {"qa_passed": False, "qa_report": "FORCED FAILURE: test_basic assertion."}

        await self._ensure_acceptance_tests(state)
        passed, report = await self._run(state)
        last = report.strip().splitlines()[-1] if report.strip() else ""
        await self.emit(f"{'PASSED' if passed else 'FAILED'}. {last}")
        if not passed:
            await self.remember(f"QA failure pattern: {last}", {"kind": "qa_failure"})
        return {"qa_passed": passed, "qa_report": report}

    async def _ensure_acceptance_tests(self, state: PipelineState) -> None:
        """Generate independent, requirement-derived acceptance tests once.

        Generated on the first cycle and kept stable across revisions (so the
        engineer fixes against a fixed bar). Skipped silently when there is no
        Python source to test or the provider returns nothing (e.g. mock), which
        keeps the deterministic test path unchanged."""
        path = Path(self.ctx.workspace) / "test_acceptance.py"
        if path.exists():
            return  # already generated; keep the bar stable across revisions

        artifacts = state.get("artifacts", {})
        sources = {
            k: v for k, v in artifacts.items()
            if k.endswith(".py") and not Path(k).name.startswith("test_")
        }
        if not sources:
            return

        files_blob = "\n\n".join(f"--- {k} ---\n{v}" for k, v in sources.items())
        user = f"REQUIREMENT: {state.get('requirement', '')}\n\nDELIVERED FILES:\n{files_blob}"
        generated = await self.complete_json(ACCEPTANCE_SYSTEM, user, default={})
        content = generated.get("test_acceptance.py")
        if not content or not str(content).strip():
            return  # provider produced nothing usable (e.g. mock) — skip cleanly

        self.ctx.workspace.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        await self.emit("Generated independent acceptance tests (test_acceptance.py).")

    async def _run(self, state: PipelineState) -> tuple[bool, str]:
        gateway = getattr(self.ctx, "tools", None)
        if gateway is not None:
            result = await gateway.call("qa", "run_tests",
                                        {"workspace": str(self.ctx.workspace)})
            return result["passed"], result["report"]
        # No gateway wired (e.g. a bare unit test) — call the runner directly.
        return await run_test_suite(Path(self.ctx.workspace))
