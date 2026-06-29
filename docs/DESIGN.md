# AI Company OS — Design Decisions

> The *why* behind the architecture: key decisions, the alternatives considered,
> and the trade-offs accepted. Companion to [ARCHITECTURE.md](ARCHITECTURE.md)
> (the *what*). Last updated: 2026-06-15.

## Design principles

1. **Config over code** — behavior is driven by a single `Settings` object;
   defaults boot the whole system with **zero external services** (SQLite +
   in-memory vectors + mock LLM).
2. **Real implementations with graceful fallbacks** — every external dependency
   has an offline path (Postgres→SQLite, pgvector→memory, Redis→memory,
   LangGraph→built-in runner, real LLM→deterministic mock).
3. **The honest parts are code, not the LLM** — tests really run; PRs are real
   artifacts; cost is metered on every call. The LLM proposes; deterministic
   tools verify.
4. **Least privilege & auditability** — tools are permission-scoped per role and
   every call is logged to the activity feed.

---

## 1. Orchestration: LangGraph + a built-in fallback runner

**Decision.** Model the pipeline as a graph (nodes + shared state + conditional
edges) using LangGraph, but ship an equivalent built-in async runner so the
system has **no hard dependency** on it.

**Why.** The flow isn't linear — it branches (approve/reject/give-up) and
**loops** (revision retry). A graph expresses that declaratively; a DAG tool
can't express the cycle, and hand-rolled `if/while` gets unreadable as branches
grow. LangGraph also offers checkpointing, human-in-the-loop interrupts, and
streaming we can grow into.

**Alternatives considered.** CrewAI (higher-level roles, less control), AutoGen
(group-chat style), raw `asyncio` (no structure). LangGraph won on explicit
control flow + ecosystem fit.

**Trade-off.** Two runtimes can drift (the routing is encoded twice). We accept
that for zero-dependency portability and keep the node set identical between
them.

## 2. Serializable state vs. live services (the DI split)

**Decision.** `PipelineState` holds only JSON-serializable facts; all live
services (DB, LLM, emitter, tools) live in `RunContext` and reach nodes via
closures — never inside the state.

**Why.** LangGraph's superpowers (checkpoint, resume, replay, streaming) require
serializable state — you can't pickle a DB connection. Drawing dependency
injection exactly along that boundary keeps those features available *and* makes
nodes/agents unit-testable. It's also why the fallback runner's
`{**state, **node(state)}` is an exact substitute for LangGraph's reducers.

**Trade-off.** A little ceremony (two objects instead of one God-context); worth
it for testability and checkpoint-readiness.

## 3. Repository pattern for persistence

**Decision.** A single `Repository` class is the only path to the database;
agents never touch SQLAlchemy.

**Why.** Keeps persistence out of agent logic, gives one place to change queries
/storage, and lets agents run against in-memory SQLite in tests.

## 4. Provider-abstracted LLM

**Decision.** Agents depend only on `LLMProvider` (a two-string `complete(system,
user)` contract returning `LLMResult` with token usage). A factory builds the
concrete provider from config, **auto-promoting** to a real provider when a key
is present.

**Why.** Swap OpenAI↔Anthropic↔Ollama↔mock with zero agent edits; metering and
JSON-with-safe-fallback parsing live in one chokepoint (`Agent.complete`), so
cost tracking can't be bypassed and malformed output degrades gracefully.

**Trade-off / gotcha.** Auto-promotion means a stray API key (e.g. a local
`.env`) can flip tests onto a real provider — so the test harness explicitly
blanks keys to stay hermetic.

## 5. Pluggable engineering backends (`llm` / `aider` / `openhands`)

**Decision.** The `engineering` node dispatches to one of three code-gen
backends behind a flag, each **falling back** to the built-in engineers if its
tool is missing. All return the same `{path: content}` artifact map.

**Why.** Different jobs need different tools: built-in `llm` is zero-dep and
deterministic for tests; **Aider** is repo-aware multi-file generation;
**OpenHands** is the autonomous "Devin-like" agent that runs and debugs its own
code. Making them interchangeable behind one boundary means CEO planning,
independent-QA, docs, PR, and the graph stay unchanged regardless of backend.

**Alternatives considered.** SWE-agent (great at issue→patch with a test loop,
but Docker-heavy and benchmark-oriented), full OpenHands Docker runtime (more
isolated, heavier). We use Aider (subprocess) and OpenHands' **local runtime**
(in-process tools, no Docker image pull) for embeddability.

**Trade-offs.** (a) External backends need their own interpreter/CLI (OpenHands
needs Python ≤3.13 → we shell out). (b) OpenHands makes its own internal LLM
calls our `CostTracker` doesn't see, so reported cost understates true spend.
(c) Both are OFF by default and not yet shipped to prod.

## 6. QA must not be self-graded

**Decision.** QA runs the engineer's tests **and** an independent
`test_acceptance.py` that QA generates from the *requirement* (told the code may
be buggy), kept stable across revisions.

**Why.** When the same agent writes both code and tests, a lenient test can
rubber-stamp a real bug (observed: a buggy `to_snake_case` "passed" because its
own test asserted the wrong output). An independent, requirement-derived bar
catches that and drives a real revision.

**Trade-off.** The independent tests are themselves LLM-generated and can be
over-strict on ambiguous specs (e.g. unicode/consecutive-caps edge cases), which
can cause honest give-ups. Acceptable: better to refuse buggy code than ship it.

## 7. The revision loop

**Decision.** On reject, route back to `engineering` with the QA failure injected
into the next prompt; bound retries by `max_revisions`; bump the revision counter
**once per cycle** (in the node), not per engineer.

**Why.** Targeted retries (the model sees the actual pytest failure) beat blind
ones. The per-cycle counter fixes a bug where multi-engineer cycles incremented
revision N× and burned the retry budget too fast.

## 8. Human-in-the-loop gates

**Decision.** Two optional gates — `plan_gate` (after planning) and `ceo_review`
(after QA) — pause for a human decision, falling back to an auto/recommended
decision on timeout. Off by default.

**Why.** Real teams approve plans and review deliverables. Implemented as async
approval registries today; the design is shaped to adopt LangGraph's native
`interrupt()` + a checkpointer so gates survive restarts (not yet done).

## 9. Security & access

**Decision.** App-level API-key auth (`X-API-Key`/Bearer); permission-scoped tool
gateway (least privilege per role); a cookie-based login gate at the edge
(nginx). Secrets live only on the server, never in the repo.

**Why.** Defense in depth: the outer gate hides the demo; the API key protects
the API; the tool scopes contain what each agent can do; WS auth uses a `?key=`
token because browsers can't set headers on a WebSocket.

## 10. Frontend theming

**Decision.** CSS-variable-driven theming (dark default + light toggle) with a
no-flash init script; components consume class names only.

**Why.** A reskin is CSS-only — no component churn — and the theme persists via
`localStorage` without a flash on load.

---

## Known limitations / next steps

- **Dual-runtime drift** — keep `plan_gate` and routing in sync across the
  LangGraph and fallback paths.
- **Execution sandbox** — QA runs tests in the backend's environment; projects
  with external dependencies (or non-Python stacks) need a dependency-isolated,
  containerized build/test step to be validated end-to-end.
- **Native LangGraph durability** — move the hand-rolled approval gates to a
  checkpointer + `interrupt()` so runs survive restarts and scale horizontally.
- **Backend cost accounting** — fold the Aider/OpenHands sub-agent LLM spend into
  the metering.
- **Prod enablement** of the Aider/OpenHands backends (ship their interpreters in
  the image).
