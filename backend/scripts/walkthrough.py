"""Narrated walkthrough of one project run.

Drives the REAL pipeline node-by-node (the same nodes the orchestrator uses),
using the deterministic mock LLM, in-memory SQLite, and an isolated workspace —
no API key, no services. Prints every prompt/response, every state delta, and
every activity-feed event so you can see prompts -> complete -> state -> flow.

Run:  cd backend && .venv/bin/python scripts/walkthrough.py
"""

from __future__ import annotations

import asyncio
import os
import tempfile
from pathlib import Path

# Load local secrets (e.g. OPENAI_API_KEY) from backend/.env if present.
_envfile = Path(__file__).resolve().parent.parent / ".env"
if _envfile.exists():
    for _line in _envfile.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())

# Local, isolated run. Provider defaults to mock; override with LLM_PROVIDER=openai.
os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("PLAN_APPROVAL", "0")
os.environ.setdefault("HUMAN_APPROVAL", "0")

from ai_company.llm.base import LLMProvider, LLMResult  # noqa: E402
from ai_company.llm.factory import get_llm  # noqa: E402
from ai_company.memory.db import get_session, init_db  # noqa: E402
from ai_company.memory.repository import Repository  # noqa: E402
from ai_company.observability.metrics import CostTracker  # noqa: E402
from ai_company.orchestration.context import RunContext  # noqa: E402
from ai_company.orchestration.graph import _build_nodes, _route, _route_plan  # noqa: E402
from ai_company.orchestration.state import initial_state  # noqa: E402

REQUIREMENT = os.environ.get("REQUIREMENT") or (
    "Build a Python function to_snake_case(s) that converts a camelCase or "
    "PascalCase string to snake_case. Include unit tests."
)

C = {"dim": "\033[2m", "b": "\033[1m", "cyan": "\033[36m", "yel": "\033[33m",
     "grn": "\033[32m", "mag": "\033[35m", "rst": "\033[0m"}


def hr(title: str) -> None:
    print(f"\n{C['b']}{C['cyan']}{'='*74}\n{title}\n{'='*74}{C['rst']}")


VERBOSE = os.environ.get("VERBOSE", "0") == "1"


def short(v, n=400):
    s = v if isinstance(v, str) else repr(v)
    if VERBOSE:
        return s
    s = s.replace("\n", "\\n")
    return s if len(s) <= n else s[:n] + f"…(+{len(s)-n} chars)"


def block(label: str, text: str) -> None:
    """Print a full multi-line block, indented, for verbose dumps."""
    print(f"  {C['mag']}{label}{C['rst']}")
    for line in (text or "").splitlines() or [""]:
        print(f"    {C['dim']}{line}{C['rst']}")


class TracingProvider(LLMProvider):
    """Wraps ANY provider and prints each system+user prompt and the response."""

    def __init__(self, inner: LLMProvider):
        super().__init__(inner.model, inner.temperature)
        self.inner = inner
        self.name = f"trace({inner.name})"
        self.n = 0

    async def complete(self, system: str, user: str) -> LLMResult:
        self.n += 1
        res = await self.inner.complete(system, user)
        print(f"\n  {C['mag']}┌─ LLM call #{self.n}{C['rst']}")
        if VERBOSE:
            block("│ SYSTEM PROMPT (full):", system)
            block("│ USER PROMPT (full):", user)
            block("│ →RESPONSE (full):", res.text)
        else:
            print(f"  {C['mag']}│ SYSTEM:{C['rst']} {C['dim']}{short(system, 220)}{C['rst']}")
            print(f"  {C['mag']}│ USER:  {C['rst']} {C['dim']}{short(user, 320)}{C['rst']}")
            print(f"  {C['mag']}│ →RESP: {C['rst']} {C['dim']}{short(res.text, 320)}{C['rst']}")
        print(f"  {C['mag']}└─ tokens in={res.input_tokens} out={res.output_tokens}{C['rst']}")
        return res


def diff_state(before: dict, after: dict) -> None:
    changed = {k: after[k] for k in after if before.get(k) != after.get(k)}
    if not changed:
        print(f"  {C['dim']}(no state change){C['rst']}")
        return
    for k, v in changed.items():
        print(f"  {C['grn']}Δ state[{k}]{C['rst']} = {C['dim']}{short(v, 220)}{C['rst']}")


async def main() -> None:
    await init_db()
    workspace_root = Path(tempfile.mkdtemp(prefix="walkthrough-"))

    async def emit(agent: str, message: str) -> None:
        print(f"  {C['yel']}● [{agent}]{C['rst']} {message}")

    async with get_session() as session:
        repo = Repository(session)
        project = await repo.create_project(REQUIREMENT)
        await session.commit()

        max_rev = int(os.environ.get("MAX_REVISIONS", "2"))
        llm = TracingProvider(get_llm())
        print(f"{C['b']}LLM provider: {llm.name} (model={llm.model}), "
              f"max_revisions={max_rev}{C['rst']}")
        ctx = RunContext(
            session=session, repo=repo, project=project,
            llm=llm, cost=CostTracker(),
            workspace=workspace_root / f"project-{project.id}",
            max_revisions=max_rev, emit_cb=emit, tools=None,
        )
        nodes = _build_nodes(ctx)
        state = initial_state(REQUIREMENT, project.id, max_rev)

        hr("INITIAL STATE")
        print(f"  requirement = {C['dim']}{short(REQUIREMENT, 200)}{C['rst']}")
        print(f"  project_id  = {project.id}")

        async def step(name: str):
            nonlocal state
            hr(f"NODE: {name}")
            before = dict(state)
            result = await nodes[name](state)
            state = {**state, **result}
            print(f"\n  {C['b']}returned:{C['rst']} {short(result, 200)}")
            diff_state(before, state)

        # ---- the pipeline, node by node (mirrors _run_fallback) -------------
        await step("research")
        await step("ceo_plan")
        await step("plan_gate")
        if _route_plan(state) == "reject":
            await step("ceo_report")
            return await _summary(state, ctx)

        revolution = 0
        while True:
            revolution += 1
            print(f"\n{C['b']}{C['cyan']}--- build/test/review cycle #{revolution} "
                  f"(revision so far: {state.get('revision', 0)}) ---{C['rst']}")
            await step("engineering")
            await step("qa")
            await step("ceo_review")
            route = _route(state)
            print(f"\n  {C['b']}ROUTE after review →{C['rst']} {C['yel']}{route}{C['rst']}"
                  f"  {C['dim']}(decision={state.get('decision')}, "
                  f"revision={state.get('revision')}, max={state.get('max_revisions')}){C['rst']}")
            if route == "approve":
                await step("docs")
                await step("create_pr")
                break
            if route == "give_up":
                break

        await step("ceo_report")
        await _summary(state, ctx)


async def _summary(state: dict, ctx: RunContext) -> None:
    hr("FINAL SUMMARY")
    print(f"  title       : {state.get('title')}")
    print(f"  qa_passed   : {state.get('qa_passed')}")
    print(f"  revision    : {state.get('revision')}")
    print(f"  artifacts   : {list(state.get('artifacts', {}).keys())}")
    print(f"  docs        : {list(state.get('docs', {}).keys())}")
    print(f"  pr_url      : {short(state.get('pr_url', ''), 120)}")
    print(f"  cost        : {ctx.cost.summary()}")
    print(f"\n{C['b']}FINAL REPORT:{C['rst']}\n{C['dim']}{state.get('final_report','')}{C['rst']}")

    # Dump the actual files the agents wrote to the workspace.
    hr("WORKSPACE FILES (what the agents actually wrote to disk)")
    ws = ctx.workspace
    if ws.exists():
        for path in sorted(ws.rglob("*")):
            if path.is_file():
                rel = path.relative_to(ws)
                try:
                    content = path.read_text()
                except Exception:
                    content = "<binary>"
                print(f"\n  {C['grn']}── {rel} ({len(content)} bytes) ──{C['rst']}")
                for line in content.splitlines():
                    print(f"    {C['dim']}{line}{C['rst']}")

    # Dump the complete final state (every key).
    hr("COMPLETE FINAL STATE (every PipelineState key)")
    for k in sorted(state):
        print(f"  {C['grn']}{k}{C['rst']} = {C['dim']}{short(state[k], 600)}{C['rst']}")


if __name__ == "__main__":
    asyncio.run(main())
