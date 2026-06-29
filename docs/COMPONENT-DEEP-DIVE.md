# AI Company OS — Component Deep Dive

A code-level walkthrough of each component, built from the **actual source**. For
each: its job, the real interface, an annotated walkthrough of the key code, *why*
it's designed that way, how data flows through it, and likely interview questions.

Read this alongside `INTERVIEW-PREP.md` (which has the big picture + Python concepts).

**Mental model:** a project run is a clipboard (`PipelineState`) moving down an
assembly line (`graph`). Each station is an **agent** that gets a toolbox
(`RunContext`), does work, and writes results back on the clipboard. Everything an
agent touches — the model, the database, files, memory — is reached through an
**abstraction** so it can be swapped by config.

---

## 1. `config.py` — Settings (the single source of truth)

**Job:** turn environment variables / `.env` into one validated, typed object the
whole app reads.

```python
class Settings(BaseSettings):
    llm_provider: Literal["openai","anthropic","ollama","mock"] = "mock"
    database_url: str = "sqlite+aiosqlite:///./aico.db"
    vector_backend: Literal["pgvector","memory"] = "memory"
    redis_url: str = ""
    human_approval: bool = False          # final gate after QA
    plan_approval: bool = False           # gate after planning
    api_key: str = ""                     # "" => auth disabled
    ...
    def resolved_provider(self) -> str:
        if self.llm_provider != "mock": return self.llm_provider
        if self.openai_api_key:        return "openai"     # auto-promote if a key exists
        if self.anthropic_api_key:     return "anthropic"
        return "mock"

@lru_cache
def get_settings() -> Settings: return Settings()
```

**Why this way**
- **Defaults are the zero-dependency dev mode** (mock + SQLite + in-memory). New
  dev clones and runs with no setup; prod overrides via env.
- **`Literal[...]`** means an invalid `LLM_PROVIDER` is rejected at startup, not
  discovered at runtime.
- **`@lru_cache`** makes `get_settings()` a process-wide singleton — built once,
  read everywhere. (Tests call `get_settings.cache_clear()` to re-read env.)

**Interview Qs**
- *Why a single Settings object?* One source of truth; behaviour is config-driven,
  not code-driven; trivially testable.
- *How does it run offline but scale to prod?* Same code, different env values; the
  factories below pick concrete implementations from these settings.

---

## 2. `llm/` — provider abstraction (Strategy + Factory)

**Job:** give every agent one way to call a model, regardless of vendor, and meter
tokens.

### The interface (`llm/base.py`)
```python
@dataclass
class LLMResult:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    def json(self, default=None) -> dict:
        # pull the first {...} object out of the model's text, tolerant of prose
        start, end = self.text.find("{"), self.text.rfind("}")
        if start != -1 and end != -1:
            try: return json.loads(self.text[start:end+1])
            except Exception: pass
        return default if default is not None else {}

class LLMProvider(ABC):
    @abstractmethod
    async def complete(self, system: str, user: str) -> LLMResult: ...
```

### A concrete provider (`llm/openai_provider.py`)
```python
class OpenAIProvider(LLMProvider):
    name = "openai"
    def __init__(self, api_key, model="", temperature=0.2):
        from openai import AsyncOpenAI          # lazy import: only on the real path
        self._client = AsyncOpenAI(api_key=api_key)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=10))
    async def complete(self, system, user) -> LLMResult:
        resp = await self._client.chat.completions.create(...)
        u = resp.usage
        return LLMResult(text=..., model=self.model,
                         input_tokens=u.prompt_tokens, output_tokens=u.completion_tokens)
```

### The factory (`llm/factory.py`)
```python
def get_llm() -> LLMProvider:
    s = get_settings(); provider = s.resolved_provider()
    try:
        if provider == "openai":    return OpenAIProvider(...)
        if provider == "anthropic": return AnthropicProvider(...)
        if provider == "ollama":    return OllamaProvider(...)
    except Exception as exc:
        log.warning("llm_provider_init_failed", error=str(exc))
    return MockProvider(...)        # graceful degradation: never hard-crash
```

**Why this way**
- **ABC = one shape, many plugs.** Agents call `complete()` and never know the
  vendor → swapping is a config change (Strategy pattern).
- **Factory** centralizes the "which one?" decision (`get_llm`).
- **Lazy SDK imports** keep the base install light and let the app boot even if the
  OpenAI/Anthropic SDK isn't installed.
- **`tenacity` retry** rides out transient API errors with exponential backoff.
- **MockProvider** is rule-based (deterministic per agent role) — it returns *valid*
  structured outputs, so the whole pipeline runs offline and tests are repeatable.
- **`LLMResult.json()`** is defensive: LLMs wrap JSON in prose, so we extract the
  object rather than trust `json.loads(whole_response)`.

**Interview Qs**
- *What if the SDK/key is missing?* Factory catches it and returns the mock — the
  app degrades, never dies.
- *How do you meter cost?* `LLMResult` carries token counts; the `Agent` base feeds
  them to `CostTracker` on every call (next section).
- *How do you get reliable JSON from an LLM?* A tolerant extractor + a `default`
  fallback, so a malformed response can't crash a node.

---

## 3. `agents/` — the staff

### 3.1 `Agent` base (`agents/base.py`) — shared superpowers
```python
class Agent(ABC):
    name: str = "agent"
    def __init__(self, ctx: RunContext) -> None:
        self.ctx = ctx                       # dependency injection: everything via ctx

    @abstractmethod
    async def run(self, state: PipelineState) -> dict: ...

    async def emit(self, message: str) -> None:
        log.info("agent_event", agent=self.name, message=message)
        await self.ctx.emit(self.name.upper(), message)   # persist + live-broadcast

    async def complete(self, system, user) -> str:
        result = await self.ctx.llm.complete(system, user)
        cost = self.ctx.cost.record(result.model, result.input_tokens, result.output_tokens)
        log.info("llm_call", agent=self.name, model=result.model, cost_usd=round(cost,6))
        return result.text

    async def complete_json(self, system, user, default) -> dict:
        text = await self.complete(system, user)
        return LLMResult(text=text, model="").json(default)

    async def recall(self, query, k=4) -> str:           # RAG read
        hits = await get_vector_store().search(query, k=k)
        return "\n".join(f"- {h['text']}" for h in hits) if hits else ""

    async def remember(self, text, metadata=None) -> None:  # RAG write
        await get_vector_store().add(text, metadata)
```

**Why this way**
- Every agent inherits 4 superpowers: **metered LLM access** (cost recorded
  automatically — you literally can't make an unmetered call), **feed emission**
  (one call logs + persists + broadcasts), and **RAG recall/remember**.
- Agents hold a `RunContext` and **never import globals** → trivially unit-testable
  with a fake context.

### 3.2 CEOAgent (`agents/ceo.py`) — the one agent with phases
The CEO doesn't implement `run()`; it has **three phase methods** because it acts
at three different points on the assembly line:

```python
async def plan(self, state):
    context = await self.recall(state["requirement"])          # RAG: have we done this before?
    plan = await self.complete_json(PLAN_SYSTEM, user, default={"project_title":"New Feature","tasks":[]})
    await self.ctx.repo.update_project(project, title=..., status="in_progress")
    await self.ctx.repo.add_tasks(project, tasks)              # persist the plan
    await self.remember(f"Project '{title}' for: {requirement}", {...})  # RAG write
    return {"title": title, "tasks": tasks}                    # written back onto the clipboard

async def review(self, state):     # QA_PASSED -> approve/reject (+notes)
async def report(self, state):     # writes the executive summary, sets final status + cost
```

**Why this way**
- The CEO's prompts force **JSON-only** output (`PLAN_SYSTEM`), so the code can
  parse a structured plan rather than free text.
- `plan()` both **recalls** prior knowledge (so the company learns) and
  **remembers** the new project.
- `report()` computes final `status` from the run outcome: `rejected` (human killed
  the plan) / `completed` (QA passed) / `failed`.

### 3.3 Engineers (`agents/engineers.py`) — one base, five specialties + routing
```python
class EngineerAgent(Agent):
    domain = "Backend"; role = "backend"
    async def run(self, state):
        existing = await self._existing_code_context(state)    # brownfield: pull real files (RAG)
        artifacts = await self.complete_json(SYSTEM.format(domain=self.domain), user, {})
        for fname, content in artifacts.items():
            await self.ctx.tools.call(self.role, "fs_write", {...})  # write via the gateway (scoped+audited)
        await self.ctx.repo.save_artifacts(...)
        return {"artifacts": artifacts, "revision": revision}

def engineers_for_tasks(tasks) -> list[type[EngineerAgent]]:
    # distinct engineer classes the plan needs, by task "owner"; Backend if none
```

**Why this way**
- FE/BE/DB/DevOps/AI differ only by a **domain prompt** + **permission role** — DRY.
- **Routing** (`engineers_for_tasks`) picks which specialists run from the plan's
  task owners; on a revision the failure feedback is fed back in.
- Engineers write files **only through the tool gateway** (scope `fs.write`,
  sandboxed) — never directly — so every write is authorized + audited.

**Interview Qs**
- *Why does the CEO have `plan/review/report` instead of `run`?* It participates at
  three graph stations with different inputs/outputs; one `run()` wouldn't fit.
- *How do you add a "Mobile" engineer?* Subclass `EngineerAgent` (domain+role), add
  to `ENGINEERS`, grant scopes — zero changes elsewhere.

---

## 4. `orchestration/` — the engine

### 4.1 `RunContext` (`context.py`) — the per-run toolbox (DI container)
```python
@dataclass
class RunContext:
    session: AsyncSession      # DB transaction
    repo: Repository           # structured persistence
    project: Project           # the row being worked on
    llm: LLMProvider           # the chosen model
    cost: CostTracker          # token/$ meter
    workspace: Path            # the project's sandboxed folder
    max_revisions: int
    emit_cb: EmitFn = _noop_emit
    tools: Optional[ToolGateway] = None

    async def emit(self, agent, message):
        await self.repo.log_event(self.project, agent, message)  # 1. persist
        await self.session.commit()                              # 2. durable
        await self.emit_cb(agent, message)                       # 3. live broadcast
```

**Why this way**
- This is **hand-rolled dependency injection**: instead of agents importing the DB
  or model, they're *handed* a context. Tests pass a fake; prod passes the real one.
- `emit()` does the **persist-then-broadcast** in one place: the feed is both a
  durable audit log (DB) *and* a live stream (WebSocket) — they can't drift.

### 4.2 The graph (`graph.py`) — nodes, edges, and two runners

**Nodes are async closures over the context** (so each node already "has" the
toolbox):
```python
def _build_nodes(ctx):
    ceo, qa = CEOAgent(ctx), QAAgent(ctx)
    research, docs = ResearchAgent(ctx), DocumentationAgent(ctx)
    async def research_node(state): return await research.run(state)
    async def engineering(state):
        classes = engineers_for_tasks(state.get("tasks", []))
        result = {}
        for cls in classes:
            result = await cls(ctx).run(state)
            state = {**state, **result}          # accumulate each engineer's output
        return result
    ...
    return {"research": research_node, "ceo_plan": ceo_plan, "plan_gate": plan_gate,
            "engineering": engineering, "qa": qa_node, "ceo_review": ceo_review,
            "docs": docs_node, "create_pr": create_pr, "ceo_report": ceo_report}
```

**Routing functions decide the branches:**
```python
def _route(state):                       # after QA review
    if state.get("decision") == "approve": return "approve"
    if state.get("revision",0) >= state.get("max_revisions",2): return "give_up"
    return "reject"                      # loop back to engineering
```

**Two runners, identical behaviour:**
```python
async def execute(ctx, state):
    try:
        import langgraph                 # use the real framework if installed
        return await _run_langgraph(nodes, state)
    except ImportError:
        return await _run_fallback(nodes, state)   # else a plain async loop
```
LangGraph builds a `StateGraph` with `add_conditional_edges("ceo_review", _route, {...})`.
The fallback is a literal `while True:` loop doing engineering → qa → review →
(approve/reject/give_up). Because `PipelineState` is a plain dict, both produce the
same result.

**Why this way**
- **Conditional edges** model the human gates + the **bounded revision loop**
  cleanly (`reject` → back to engineering, capped by `max_revisions` → `give_up`).
- **Closures-over-context** mean nodes are tiny and the context isn't threaded
  through every call signature.
- **The fallback runner removes a hard dependency**: the system runs with zero
  extra packages, and you can reason about the flow as ordinary Python.

### 4.3 Human gates (`approvals.py`) — pausing an async run safely
```python
class ApprovalRegistry:
    def __init__(self): self._pending: dict[int, asyncio.Future[Decision]] = {}
    async def request(self, project_id, *, timeout, fallback) -> Decision:
        fut = loop.create_future(); self._pending[project_id] = fut
        try:
            return await asyncio.wait_for(asyncio.shield(fut), timeout=timeout)
        except asyncio.TimeoutError:
            return fallback                       # never hang forever
        finally:
            self._pending.pop(project_id, None)
    def resolve(self, project_id, decision, notes="", payload=None) -> bool:
        fut = self._pending.get(project_id)
        if not fut or fut.done(): return False
        fut.set_result(Decision(decision, notes, "human", payload)); return True

approvals = ApprovalRegistry()        # final gate
plan_approvals = ApprovalRegistry()   # plan gate (separate, so they never collide)
```

**The flow:** the `plan_gate`/`ceo_review` node sets status `awaiting_*`, then
`await approvals.request(...)` — **the whole run pauses on a Future**. The API's
decision endpoint calls `resolve()` from a *different* HTTP request, which fills the
Future and the run resumes. `wait_for(timeout=...)` guarantees a stuck approval
falls back to the CEO's recommendation.

**Interview Qs**
- *How does one HTTP request unblock a background run?* Shared `ApprovalRegistry`
  holding an `asyncio.Future`; the run awaits it, the decision endpoint resolves it.
- *Why two registries?* A project sits at only one gate at a time; separate
  registries keep the plan vs final endpoints unambiguous.
- *Why does it never hang?* `asyncio.wait_for` + a timeout fallback.

---

## 5. `tools/` — the gateway (least-privilege + audit)

```python
@dataclass
class ToolSpec:
    name: str; description: str; scope: str; input_schema: dict; handler: ToolHandler

class ToolGateway:
    async def call(self, role: str, name: str, args: dict) -> Any:
        spec = self.registry.get(name)
        if spec is None: raise KeyError(f"unknown tool '{name}'")
        permissions.check(role, spec.scope)         # raises PermissionError if denied
        log.info("tool_call", role=role, tool=name, scope=spec.scope)
        if self._audit: await self._audit(role.upper(), f"tool:{name}")  # onto the feed
        return await spec.handler(args)
```

Scopes (`permissions.py`): `ROLE_SCOPES` maps each role to allowed scopes —
deny-by-default for unknown roles. E.g. only `devops` has `github.pr`; only
engineers have `fs.write`; only `qa` has `test.run`.

**Why this way**
- **One choke point** for every side-effect (file write, test run, PR). Authorization
  + audit happen in exactly one place — impossible to bypass.
- **Least privilege**: a compromised/confused engineer agent literally cannot open a
  PR or run shell beyond its scope.
- The **same registry is exposed over MCP** (`mcp/server.py`), so external clients
  get the identical permission-scoped tool surface.
- Built-in tools (`builtins.py`): `fs_read`, `fs_write` (path-sandboxed to the
  workspace — blocks `../` traversal), `run_tests`, `github_pr`.

**Interview Qs**
- *How do you stop an agent doing something dangerous?* It can only act through the
  gateway, which checks its role's scope and audits the call; fs tools are sandboxed.
- *Where would you add rate-limiting / approval-per-tool?* In `ToolGateway.call` —
  the single mediation point.

---

## 6. `memory/` — two kinds of memory

### 6.1 Repository (`memory/repository.py`) — the only DB door
Agents never touch SQLAlchemy; they go through `Repository`:
```python
class Repository:
    async def create_project(self, requirement) -> Project: ...
    async def add_tasks / replace_tasks / save_artifacts / log_event / events
    async def create_codebase / codebase_files / codebase_edges
    async def save_wiki / wiki_pages
    async def metrics(self) -> dict      # counts, status breakdown, total cost
```
**Why:** the **Repository pattern** isolates persistence. Swap SQLite↔Postgres with
no agent changes; one place to optimize queries; agents stay unit-testable.

### 6.2 Vector store (`memory/vector.py`) — semantic (RAG) memory
```python
class VectorStore:
    async def add(self, text, metadata=None): ...
    async def search(self, query, k=4, where: Predicate|None=None) -> list[dict]: ...

class InMemoryVectorStore(VectorStore):
    async def search(self, query, k=4, where=None):
        candidates = [r for r in self.records if where is None or where(r.metadata)]
        q = await embed(query)
        scored = sorted(((_cosine(q, r.embedding), r) for r in candidates),
                        key=lambda x: x[0], reverse=True)
        return [...][:k]
```

**Why this way**
- Search by **meaning, not keywords**: text → vector (`embed`), rank by cosine
  similarity. Dev uses a deterministic hash embedder (offline); prod uses OpenAI
  embeddings + pgvector.
- The **`where` predicate runs *before* the top-k cutoff** — a subtle but real bug
  fix: a scoped search (e.g. "only code chunks") must filter first, or higher-ranked
  off-kind records eat the top-k and you get nothing back.
- This is what lets the company **accumulate knowledge across projects** and lets
  brownfield engineers retrieve relevant existing code.

**Interview Qs**
- *What is RAG here?* Before prompting, fetch semantically relevant snippets
  (prior decisions / existing code) and fold them into the prompt to ground output.
- *Why filter before top-k?* Otherwise the k best overall may all be the wrong kind
  and the scoped result is empty (the real bug we fixed).

---

## 7. `queue/` — the durable A2A bus

```python
class MessageBus(ABC):
    # backends implement: publish/_read/_ack/_requeue/_dead_letter/read_dlq
    async def process(self, stream, group, consumer, handler, *, max_attempts=3, ...):
        messages = await self._read(...)
        for msg in messages:
            try:
                await handler(msg); await self._ack(...)        # success
            except Exception as exc:
                await self._ack(...)
                if msg.attempts >= max_attempts:
                    await self._dead_letter(msg, str(exc))      # give up safely
                else:
                    await self._requeue(msg)                    # retry later
```

**Why this way**
- **At-least-once delivery**: a transient failure is retried; a *poison* message is
  dead-lettered after `max_attempts` so it can't block the stream forever.
- **Template-method pattern**: the shared `process()` loop defines the reliability
  policy once; backends only implement the primitives. Redis Streams (prod) and an
  asyncio in-memory bus (dev) behave identically.

**Interview Qs**
- *What's a dead-letter queue and why?* A side tray for messages that keep failing,
  so one bad message doesn't wedge the whole pipeline.
- *At-least-once vs exactly-once?* We choose at-least-once (retry) + idempotent
  handlers; exactly-once is much harder and usually unnecessary here.

---

## 8. `api/` — the front desk

- FastAPI app; **app-wide auth dependency** `Depends(require_api_key)`.
- `require_api_key` takes a Starlette **`HTTPConnection`** (base of both `Request`
  and `WebSocket`) so it can guard every route without crashing the WS route; it
  **skips websocket scope** (browsers can't set WS headers).
- The `/ws` endpoint authenticates via a **`?key=` query token** and `close(1008)`
  on a bad key. The `FeedHub` fans out events to all connected dashboards.
- Routes (all real): `/healthz`, `/metrics`, `/projects` (GET/POST), `/projects/{id}`,
  `/projects/{id}/plan` (+ `/plan/decision`), `/projects/{id}/decision`,
  `/codebases` (+ `/files`, `/graph`, `/wiki`), `/ask`, `/ws`.

**Interview Q**
- *Why did the WebSocket return 500 under auth, and how did you fix it?* The auth
  dependency originally required a `Request`, which FastAPI can't inject into a WS
  route → `TypeError` → 500. Fixed by accepting `HTTPConnection` and skipping WS
  scope; the feed authenticates with a query token instead. (Great real-bug story.)

---

## 9. Full end-to-end trace (the clipboard's whole journey)

This is the single most important section to be able to narrate cold. We follow
one run of *"Build a function that reverses words in a sentence"* and watch the
**`PipelineState` clipboard** fill up field by field. At every step name four
things: **read** (what the agent takes off the clipboard), **write** (what it puts
back), **persist** (what hits the database), **emit** (what shows on the live feed).

### 9.0 The clipboard's birth — `initial_state(...)`
Before any node runs, `run_project()` creates the empty clipboard. Every field
starts blank so later steps only *fill in*, never *invent* keys:
```python
PipelineState(
    requirement="Build a function that reverses words in a sentence",
    why="", what="", how="", project_id=2, codebase="",
    title="", tasks=[], research="", plan_decision="",
    artifacts={}, qa_passed=False, qa_report="",
    decision="", review_notes="", revision=0, max_revisions=2,
    pr_url="", pr_branch="", docs={}, final_report="",
)
```
Created once alongside it: the **`RunContext`** (llm, repo, cost tracker, the
sandboxed `workspace` folder `workspace/project-2/`, the tool gateway with an audit
callback) and the DB **`Project`** row (status `planning`).

### 9.1 Step-by-step (greenfield, happy path)

| # | Node | Reads from state | Calls / does | Writes back | Persists (DB) | Emits (feed) |
|---|---|---|---|---|---|---|
| 1 | `research` | `requirement` | `recall()` (RAG) + LLM brief + `remember()` | `research` | event row | `RESEARCH Research complete: …` |
| 2 | `ceo_plan` | `requirement`, recalled context | LLM (JSON) -> title+tasks; `update_project`; `add_tasks`; `remember` | `title`, `tasks` | title/status, Task rows | `CEO Planned '…' into N task(s)` + a line per task |
| 3 | `plan_gate` | `tasks` | off -> pass; on -> set awaiting, `await plan_approvals.request`; maybe `replace_tasks` | `plan_decision`, maybe `tasks` | status, maybe Task rows | `CEO Awaiting plan approval…` / `HUMAN Plan edited…` |
| 4 | `engineering` | `tasks`, `research`, `decision`, `revision` | `engineers_for_tasks` -> run each; `fs_write` via gateway; `save_artifacts` | `artifacts`, `revision` | Artifact rows, revision | `BACKEND Implemented 2 file(s)…` |
| 5 | `qa` | the files on disk (`workspace`) | `tools.call("qa","run_tests")` -> pytest/fallback | `qa_passed`, `qa_report` | — | `QA PASSED. 3 passed` |
| 6 | `ceo_review` | `qa_passed`, `qa_report` | LLM -> approve/reject; if `HUMAN_APPROVAL`, pause on `approvals.request` | `decision`, `review_notes` | decision | `CEO Review: APPROVE — …` |
| 7 | `docs` (approve) | `title`, `requirement`, `artifacts` | LLM -> README/API/CHANGELOG; `fs_write` | `docs` | Artifact rows | `DOCS Documentation generated: …` |
| 8 | `create_pr` (approve) | `workspace`, `title`, `artifacts`, `qa_*` | `tools.call("devops","github_pr")` (only devops has scope) | `pr_url`, `pr_branch` | pr_url | `DEVOPS Pull request ready: …` |
| 9 | `ceo_report` | everything | LLM summary; compute final `status` | `final_report` | final_report, status, cost | `CEO Final executive report generated.` |

### 9.2 The clipboard after each step (cumulative)
```
after research   : + research="A small dependency-free implementation is standard…"
after ceo_plan   : + title="Reverse Words…"  tasks=[{id:1,owner:backend,…}, …]  (status->in_progress)
after plan_gate  : + plan_decision="approve"            (tasks unchanged unless edited)
after engineering: + artifacts={"reverse_words.py":…, "test_solution.py":…}  revision=0
after qa         : + qa_passed=True  qa_report="3 passed in 0.03s"
after ceo_review : + decision="approve"  review_notes="Tests pass and meets the requirement."
after docs       : + docs={"README.md":…, "API.md":…, "CHANGELOG.md":…}
after create_pr  : + pr_url="(…)feature/reverse-words…"  pr_branch="feature/reverse-words…"
after ceo_report : + final_report="…"                    (status->completed, cost_usd set)
```
Each node returns only a **small dict of updates**; the runner merges it with
`state = {**state, **updates}`. Nodes never mutate the whole clipboard — they
contribute their piece. That's what makes the flow identical under LangGraph and
the fallback runner.

### 9.3 Inside one engineer step (the most detailed zoom)
`engineering` is where most happens. For the Backend engineer (`role="backend"`):
```python
async def run(self, state):
    revision = state.get("revision", 0)
    feedback = ""
    if state.get("decision") == "reject":          # here because QA failed before
        revision += 1
        feedback = f"REVISION {revision}. Fix this QA failure:\n{state['qa_report']}"
    conventions = await self.recall("coding conventions and patterns")  # RAG read
    research    = state.get("research", "")                              # from step 1
    existing    = await self._existing_code_context(state)               # brownfield only
    # ONE prompt = requirement + my tasks + research + conventions + (existing) + feedback
    artifacts = await self.complete_json(SYSTEM.format(domain="Backend"), user, default={})
    for fname, content in artifacts.items():
        await self.ctx.tools.call("backend", "fs_write",                 # scoped+audited+sandboxed
                                  {"workspace": str(self.ctx.workspace), "path": fname, "content": content})
    await self.ctx.repo.save_artifacts(self.ctx.project, artifacts, revision)  # DB
    await self.ctx.repo.update_project(self.ctx.project, revision=revision)
    await self.emit(f"Implemented {len(artifacts)} file(s): {', '.join(artifacts)} (revision {revision}).")
    return {"artifacts": artifacts, "revision": revision}
```
Observations:
- `_my_tasks(state)` filters the plan to **this engineer's** tasks (`owner == role`),
  falling back to all tasks — each specialist sees its slice.
- The prompt is **assembled from many state fields** (requirement + research +
  conventions + brownfield excerpts + revision feedback) — RAG + memory in action,
  not a bare "write code" call.
- Files are written **only through `tools.call(..., "fs_write", ...)`** — never a raw
  `open()` in production — so the write is permission-checked, audited onto the feed,
  and sandboxed to `workspace/project-2/`.

### 9.4 The revision loop (what happens when QA fails)
If step 5 sets `qa_passed=False`, step 6's `_route(state)` returns `"reject"`
(`decision != "approve"` and `revision < max_revisions`). The graph loops **back to
`engineering`**:
```
engineering(rev 0) -> qa FAIL -> ceo_review REJECT -> _route="reject"
  -> engineering(rev 1, feedback=qa_report) -> qa -> ceo_review …
  -> engineering(rev 2) -> qa -> ceo_review …
  -> still failing? _route="give_up" (revision >= max_revisions=2) -> ceo_report (status="failed")
```
- On each loop the engineer sees `decision=="reject"`, **increments `revision`**, and
  folds the previous `qa_report` into its prompt as `feedback` — it's told *what
  failed* and tries to fix it.
- The loop is **bounded** by `max_revisions`; `_route` sends it to `give_up` rather
  than looping forever. (This is exactly why the real "Reverse Words" project showed
  `revision: 3` / `status: failed` when pytest was missing — every attempt hit the
  same wall, then it gave up honestly.)

### 9.5 The human-gate variant (what "pause" really means)
With `PLAN_APPROVAL=1`, step 3 doesn't return immediately:
```python
await ctx.repo.update_project(ctx.project, status="awaiting_plan_approval")  # dashboard shows this
outcome = await plan_approvals.request(project_id, timeout=300,
                                       fallback=Decision("approve", …, "timeout"))
```
The **entire background run is now parked on an `asyncio.Future`** inside
`plan_approvals`. Separately, an HTTP request arrives —
`POST /projects/2/plan/decision {decision:"approve", tasks:[…edited…]}` — whose
handler calls `plan_approvals.resolve(2, "approve", payload={"tasks":[…]})`. That
`set_result(...)` fills the Future, `request()` returns, the parked run wakes up,
applies the edited tasks (`replace_tasks`), and continues. If nobody answers within
`timeout`, `asyncio.wait_for` raises `TimeoutError` and the fallback decision is
used — the run never hangs.

### 9.6 The brownfield variant (one extra read)
If started with `codebase="myrepo"`, the only difference is in the engineer step:
`_existing_code_context()` calls `search_code("…requirement…", codebase="myrepo",
k=4)`, pulls the 4 most semantically-relevant existing files from the **vector
store**, and prepends them with "extend/modify these rather than starting from
scratch." Everything else is identical — that single RAG read turns greenfield
codegen into brownfield editing.

### 9.7 The one-sentence through-line
**Agents read/write the small clipboard (`PipelineState`); the graph routes between
them with conditional edges; the `RunContext` hands each agent its tools; the
`Repository` persists structured state; the `ToolGateway` guards every side-effect;
`emit()` makes every step both a durable audit row and a live feed event; and the
whole thing is bounded (revision cap) and pausable (approval Futures).**

---

## 10. Rapid-fire component recap (memorize)
| Component | One sentence |
|---|---|
| `config` | One typed Settings object; defaults = offline dev, env = prod. |
| `llm` | ABC + factory; swap vendor by config; degrade to mock; meter tokens. |
| `agents` | A base giving metered LLM + feed + RAG; CEO has phases; engineers share one base. |
| `RunContext` | Per-run DI toolbox; `emit()` persists + broadcasts in one step. |
| `graph` | Async nodes + conditional edges; LangGraph or built-in loop; bounded revision. |
| `approvals` | Pause a run on an `asyncio.Future`; an HTTP call resolves it; timeout fallback. |
| `tools` | Single gateway enforcing per-role scopes + audit; sandboxed fs. |
| `Repository` | The only DB door (repository pattern); SQLite↔Postgres swap. |
| `vector` | Semantic memory; filter-before-top-k; offline hash / prod pgvector. |
| `queue` | At-least-once bus; shared retry/DLQ loop; Redis or in-memory. |
| `api` | FastAPI; app-wide key auth; WS via query token; live feed hub. |
