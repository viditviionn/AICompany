# AI Company OS — Interview Study Guide

A complete walkthrough of the system: what it does, how it's built, the
end-to-end flow, the Python concepts behind it, and likely interview questions
with answers. Read top to bottom once, then use §10 to self-test.

> **One-line pitch:** *AI Company OS is a self-hosted, multi-agent platform where
> specialized AI agents (CEO, Research, specialized Engineers, QA, Documentation)
> collaborate to take a software requirement from intake → plan → code → test →
> documentation → pull request → executive report, with human-in-the-loop
> approval and full governance — owned and run by the customer, not a hosted SaaS.*

---

## 1. What it is & the problem it solves

- **Problem:** building software is slow and needs a whole team (PM, devs, QA,
  docs). Existing AI coding tools are mostly *single-agent assistants* that make
  one developer faster, or hosted black-box platforms.
- **Our approach:** model an entire **software organization** as collaborating
  agents, each with a role, that run an autonomous SDLC and produce a reviewed
  pull request. It is **owned and self-hosted** (no per-seat SaaS), **governed**
  (human approval, least-privilege tool access, full audit), and
  **provider-agnostic** (OpenAI / Anthropic / local Ollama / a deterministic mock).
- **Runs anywhere:** zero external services for dev (SQLite + in-memory vectors +
  mock LLM); scales to Postgres+pgvector + Redis + a real LLM in production with
  **no code changes** — just configuration.

**The agent roster**

| Agent | Responsibility |
|---|---|
| **CEO** | Plans the requirement into tasks, routes work, runs the approve/reject gate, writes the executive report |
| **Research** | Investigates the requirement first (approach, edge cases, risks); stores findings in long-term memory |
| **Engineers** | Frontend / Backend / Database / DevOps / AI specialists generate & revise code |
| **QA** | Runs the generated test suite; gates delivery on the result |
| **Documentation** | Generates README / API reference / changelog |
| **DevOps (tool)** | Branches, commits, opens the GitHub pull request |

---

## 2. Requirements

### Functional (FR)
- **FR-1** Accept a free-text requirement (or structured WHY/WHAT/HOW) and start an autonomous run.
- **FR-2** Decompose the requirement into owner-tagged tasks (CEO plan).
- **FR-3** Route each task to the specialized engineer matching its owner.
- **FR-4** Run the generated test suite and gate delivery on the result (QA).
- **FR-5** Loop QA failures back to engineering for **bounded** revisions.
- **FR-6** Generate documentation and open a (real or simulated) pull request.
- **FR-7** Stream every agent action to a live activity feed (WebSocket).
- **FR-8** Optionally pause for **human plan approval** and/or **human final approval**.
- **FR-9** Persist all project state, artifacts, and events; expose metrics.
- **FR-10** Ingest an existing repo (brownfield): index it, answer cited questions,
  build a dependency knowledge graph, and auto-generate a wiki.

### Non-functional (NFR)
| Quality | How it's met |
|---|---|
| **Portability** | Runs with zero external services (SQLite, in-memory vectors, mock LLM); scales to prod by config |
| **Reliability** | At-least-once A2A message bus with retries + dead-letter queue; bounded revision loop; approval timeout |
| **Security** | API-key auth; least-privilege per-agent tool scopes; workspace sandboxing |
| **Observability** | Structured logging, persisted activity feed, token/cost metering, metrics endpoint |
| **Maintainability** | Provider abstraction, repository pattern, typed state, Alembic migrations, CI |
| **Extensibility** | New agents/tools plug into a registry + graph without touching existing agents |

---

## 3. Tech stack

| Layer | Tech | Why |
|---|---|---|
| Orchestration | **LangGraph** (+ built-in async fallback runner) | Stateful graph with a conditional edge for the review gate; fallback removes the hard dependency |
| API | **FastAPI** + WebSockets | Async-native, typed request/response (Pydantic), first-class WS for the live feed |
| LLM | OpenAI / Anthropic / **Ollama** / mock behind one interface | Swap by config; mock makes it run offline & makes tests deterministic |
| Persistence | **SQLAlchemy (async)**; SQLite dev / **Postgres** prod | One ORM, two backends |
| Vector memory (RAG) | in-process cosine (dev) / **pgvector** (prod) | Long-term memory + brownfield code retrieval |
| Cache / A2A bus | **Redis Streams** (prod) / in-memory (dev) | Durable agent-to-agent messaging |
| Migrations | **Alembic** | Versioned schema in prod |
| Frontend | **Next.js / React / TypeScript** | Dashboard: intake, live feed, project detail, Knowledge Base |
| Packaging / deploy | **Docker**, docker-compose, **nginx + certbot**, GitHub Actions | Containerized; HTTPS via Let's Encrypt; CI |

---

## 4. Architecture

### 4.1 Layered view (dependencies point inward)

```
  Browser ── Next.js dashboard (frontend/)
                │  REST + WebSocket
                ▼
  FastAPI app (api/)  ── auth, routes, WS hub
                │  calls
                ▼
  Orchestration (orchestration/)  ── runner → graph → nodes
                │  each node drives an Agent
                ▼
  Agents (agents/)  ── CEO, Research, Engineers, QA, Docs
                │  depend ONLY on RunContext + abstractions
        ┌───────┼───────────────┬───────────────┐
        ▼       ▼               ▼               ▼
   LLM (llm/)  Tools (tools/)  Memory (memory/)  Queue (queue/)
   provider    gateway+scopes  repo + vectors    A2A bus
```

**Key principle:** agents never reach for globals or concrete services. They
receive a **`RunContext`** (LLM provider, repository, cost tracker, tool gateway,
event emitter, workspace) and depend only on *abstractions*. That's what makes
every backend swappable by config.

### 4.2 The orchestration graph

```
START → research → ceo_plan → plan_gate ─(approve)→ engineering → qa → ceo_review
                                  │(reject)                              │
                                  ▼                          ┌──reject───┤ (≤ MAX_REVISIONS)
                              ceo_report ◄───────────────────┘           │ approve
                                  ▲                                       ▼
                                  └──── give_up ◄── (retries exhausted)  docs → create_pr → ceo_report → END
```

- `plan_gate` and `ceo_review` are **conditional edges** (human-in-the-loop gates).
- The revision loop (`qa → ceo_review → engineering`) is **bounded** by
  `MAX_REVISIONS`; when exhausted it routes to `give_up` → honest failure report.
- The same graph runs on **LangGraph** if installed, else a **built-in async
  runner** that executes the identical nodes/edges. The pipeline state is a plain
  serializable `TypedDict`, so it behaves identically on both.

### 4.3 Repository map (backend/ai_company/)

| Module | Responsibility |
|---|---|
| `config.py` | One Pydantic `Settings` object, env-driven; the single source of config |
| `llm/` | `LLMProvider` ABC + openai / anthropic / ollama / mock + `get_llm()` factory |
| `memory/` | SQLAlchemy models, async engine, `Repository`, vector store, embeddings |
| `agents/` | `Agent` base + ceo, research, engineers, qa, documentation, codebase_qa, wiki |
| `orchestration/` | `graph.py` (nodes/edges), `state.py` (PipelineState), `context.py` (RunContext), `runner.py` (entry), `approvals.py` (gates) |
| `tools/` | `registry.py` (ToolGateway + scopes), `permissions.py`, `builtins.py`, `github.py`, `ingest.py`, `graph.py` (knowledge graph), `testrunner.py` |
| `queue/` | A2A message bus: `base.py` (interface), `redis_bus.py`, `memory_bus.py`, `factory.py` |
| `mcp/` | MCP server exposing the tool registry over the Model Context Protocol |
| `observability/` | structured logging + token/cost metering |
| `api/` | FastAPI app, schemas (Pydantic), security (auth), WebSocket hub |
| `migrations/` | Alembic env + versioned migrations (0001→0004) |

---

## 5. Component deep dive

### 5.1 LLM abstraction (`llm/`)
- **`LLMProvider` (ABC)** with `async complete(system, user) -> LLMResult`.
  `LLMResult` carries `text`, `model`, `input_tokens`, `output_tokens` so cost is
  metered uniformly. `LLMResult.json()` extracts a JSON object from model text.
- Concrete providers: **OpenAI**, **Anthropic** (lazy SDK import + `tenacity`
  retry), **Ollama** (local models over HTTP via `httpx`, no SDK), **Mock**
  (rule-based, deterministic — returns valid structured outputs per agent role).
- **`get_llm()` factory** picks the provider from `Settings` and **degrades to
  mock** on any init failure (missing SDK / bad key) — so the app never hard-crashes.
- **Interview point:** this is the *Strategy pattern* + *graceful degradation*.
  Agents call one interface; swapping providers changes no agent code.

### 5.2 Agents (`agents/`)
- **`Agent` (ABC base)** gives every agent: metered `complete()` /
  `complete_json()` (records token cost on each call), `emit()` (log + persist +
  broadcast an activity event), and RAG memory `recall()` / `remember()`.
- **CEO** has phase methods `plan()`, `review()`, `report()` (not a single `run()`)
  because it acts at three different points in the graph.
- **EngineerAgent** is one base; FE/BE/DB/DevOps/AI subclasses differ only by a
  `domain` prompt and a permission `role`. `engineers_for_tasks()` routes the plan
  to the distinct engineers its task owners require (defaults to Backend).
- **Brownfield:** an engineer calls `search_code()` to pull relevant *existing*
  files into its prompt when a `codebase` is set — so it extends the repo instead
  of starting fresh.

### 5.3 Orchestration (`orchestration/`)
- **`RunContext` (dataclass):** the live services for one run — session, repo,
  project, llm, cost tracker, workspace, max_revisions, emit callback, tool gateway.
- **`PipelineState` (TypedDict, total=False):** the serializable state threaded
  through nodes (requirement, tasks, research, artifacts, qa_passed, decision,
  revision, docs, final_report, codebase…). No live objects → works under both runners.
- **`run_project()`:** top-level entry the API/CLI call. Opens a DB session,
  creates the `Project`, builds the `RunContext` (incl. the tool gateway with an
  audit callback), runs the graph, returns a result summary.
- **`approvals.py`:** two `ApprovalRegistry` singletons (plan gate + final gate).
  `request()` blocks on an `asyncio.Future` with a timeout fallback; `resolve()`
  (called by the API decision endpoint) completes the future to release the run.

### 5.4 Tools, permissions & MCP (`tools/`, `mcp/`)
- **`ToolGateway.call(role, name, args)`** is the *single* path agents use to run a
  tool. It looks up the tool, **enforces the role's permission scope**, audits the
  call onto the feed, then runs the handler.
- **Least-privilege scopes** (`permissions.py`): e.g. only `devops` has
  `github.pr`, only `dev`/engineers have `fs.write`, only `qa` has `test.run`.
  Deny-by-default for unknown roles.
- Built-in tools: `fs_read`, `fs_write` (sandboxed to the workspace — path
  traversal blocked), `run_tests`, `github_pr`.
- **MCP server** publishes the same registry over the Model Context Protocol,
  role-scoped, so external clients see only their allowed tools.

### 5.5 Memory (`memory/`)
- **Structured (relational):** `Repository` is the only read/write path to
  SQLAlchemy — agents never touch the ORM directly. Tables: Project, Task,
  Artifact, Event, Codebase, CodeFile, CodeEdge, WikiPage.
- **Long-term semantic (RAG):** `VectorStore.add/search` + `embed()`. Dev = an
  in-process cosine index with a deterministic hash embedder; prod = pgvector +
  OpenAI embeddings. Agents `remember()` decisions/research and `recall()` them on
  future projects — the company "learns".
- **Brownfield knowledge graph:** `tools/graph.py` parses imports (Python `ast`
  for absolute + relative imports; regex for JS/TS) into file→file dependency
  edges; hub files = the architectural core.

### 5.6 A2A message bus (`queue/`)
- **`MessageBus` (ABC)** with consumer-group semantics + a shared `process()` loop
  that acks on success, **requeues on failure up to `max_attempts`, then
  dead-letters**. Redis Streams in prod; an asyncio in-memory bus with identical
  semantics for dev/test.

### 5.7 API (`api/`)
- FastAPI app with an **app-wide auth dependency**; routes for projects, plan
  decision, final decision, codebases (ingest/files/graph/wiki), `/ask`, metrics,
  health, and the `/ws` WebSocket feed.
- **WebSocket auth:** browsers can't set headers on a WS, so the feed authenticates
  via a `?key=` query token (a real bug we fixed: the HTTP auth dependency must
  accept a Starlette `HTTPConnection`, the base of both `Request` and `WebSocket`,
  and skip WS scope).

---

## 6. End-to-end flow (study this cold)

Requirement: *"Build a function that reverses words in a sentence."*

1. **Intake** — client submits via dashboard / `POST /projects` / CLI. API
   authenticates, makes a WS-bound event emitter, and calls `run_project()` as a
   background task, returning the new `project_id` immediately.
2. **Run setup** — `run_project()` opens a DB session, persists a `Project`
   (status `planning`), builds the `RunContext` (LLM, cost tracker, tool gateway,
   per-project workspace).
3. **Research** — Research agent recalls related prior knowledge (RAG), produces a
   findings brief, emits `RESEARCH`, stores the brief in long-term memory. State
   gains `research`.
4. **Plan** — CEO asks the LLM for a plan, persists owner-tagged tasks; status →
   `in_progress`. State gains `title`, `tasks`.
5. **Plan gate** *(if `PLAN_APPROVAL=1`)* — pauses; status `awaiting_plan_approval`;
   waits on the plan `ApprovalRegistry`; human can approve / edit tasks / reject;
   times out to "approve" after `APPROVAL_TIMEOUT_SECONDS`.
6. **Engineering** — `engineers_for_tasks()` routes to the matching engineers; each
   generates files, writing them via the gateway (`fs.write`); artifacts persisted.
7. **QA** — QA runs the suite via the gateway (`test.run`) → pytest (or built-in
   fallback). Sets `qa_passed`, `qa_report`.
8. **Review gate** — CEO turns the QA result into approve/reject. If failed and
   retries remain → loop back to Engineering with the failure as feedback
   (revision+1). If `HUMAN_APPROVAL=1`, pause for a human decision here.
9. **Documentation** — on approval, Docs agent generates README/API/CHANGELOG.
10. **Pull request** — DevOps tool (`github.pr`) branches, commits, opens a real
    PR (`OPEN_REAL_PR=1` + authenticated gh) or a simulated one.
11. **Executive report** — CEO writes the summary (files, docs, QA, PR, cost); sets
    status `completed`; `run_project()` returns the summary.
12. **Throughout** — every step `emit()`s a feed event (persisted + streamed live);
    every LLM call is cost-metered; every tool call is scope-checked and audited.

**State evolution:** research → (title, tasks) → artifacts/revision → (qa_passed,
qa_report) → decision → docs → (pr_url) → final_report.

---

## 7. Key Python concepts used (interview gold — know *where* each appears)

### 7.1 `async`/`await` & asyncio
- The whole backend is async: FastAPI handlers, agent `complete()`, DB I/O,
  subprocess calls (`asyncio.create_subprocess_exec` for pytest), HTTP (`httpx`).
- **Why:** the workload is I/O-bound (LLM calls, DB, network). Async lets one
  process handle many concurrent runs without threads.
- **`asyncio.Future`** powers the human-approval gates: the run `await`s a future;
  the API endpoint resolves it from a different request. `asyncio.wait_for(...)`
  gives the timeout fallback. `asyncio.create_task()` runs a project in the
  background so the POST returns immediately.

### 7.2 Abstract base classes (ABC) & polymorphism
- `LLMProvider`, `Agent`, `MessageBus`, `VectorStore` are ABCs with `@abstractmethod`.
- Concrete subclasses are interchangeable (Strategy pattern). Agents/graph code
  work against the base type, never the concrete class.

### 7.3 Type hints, `TypedDict`, `dataclass`, `Literal`
- **`TypedDict(total=False)`** for `PipelineState` — a typed but plain dict that's
  JSON-serializable (works across LangGraph and the fallback runner).
- **`@dataclass`** for `RunContext`, `LLMResult`, `GraphEdge`, `Decision` — concise
  value objects.
- **`Literal["openai","anthropic","ollama","mock"]`** in Settings constrains valid
  values; Pydantic validates them.

### 7.4 Pydantic / pydantic-settings
- **`Settings(BaseSettings)`** loads config from env / `.env`, type-validated, one
  source of truth. `@lru_cache` makes `get_settings()` a singleton.
- API request/response models are Pydantic `BaseModel`s → automatic validation,
  serialization, and OpenAPI docs.

### 7.5 Decorators
- `@app.get/post/websocket(...)` (FastAPI routing), `@abstractmethod`,
  `@dataclass`, `@lru_cache`, `@retry(...)` (tenacity exponential backoff on LLM
  calls). Understand that a decorator wraps/registers a function.

### 7.6 Context managers (`async with`)
- `get_session()` is an **`@asynccontextmanager`** that yields a DB session and
  commits on success / rolls back on exception — guarantees cleanup.
- FastAPI `lifespan` is an async context manager for startup/shutdown (init DB).

### 7.7 Dependency injection
- FastAPI `Depends(require_api_key)` injects the auth check into every route.
- Our own hand-rolled DI: agents receive a `RunContext` instead of importing
  globals — easy to test with fakes.

### 7.8 Generators / iterators
- `_iter_files()` and `_chunk()` in ingestion yield lazily (memory-efficient over
  large repos). `select(...).scalars()` iteration in the repository.

### 7.9 The `ast` module (metaprogramming)
- The knowledge graph parses source with `ast.parse` + `ast.walk` to extract
  `Import` / `ImportFrom` nodes (incl. relative-import levels) — real static
  analysis without running the code.

### 7.10 Concurrency safety & resource handling
- `tempfile.TemporaryDirectory` for git clones (auto-cleanup), `hmac.compare_digest`
  for constant-time key comparison (avoids timing attacks), subprocess piping.

### 7.11 Design patterns present (name them in the interview)
- **Strategy** (LLM providers, bus backends, vector stores)
- **Factory** (`get_llm`, `get_bus`, `get_vector_store`)
- **Repository** (DB access isolated behind `Repository`)
- **Dependency injection** (RunContext)
- **Gateway / facade** (`ToolGateway` mediating + authorizing tool calls)
- **Graceful degradation / null-object** (mock LLM, in-memory fallbacks)
- **Observer / pub-sub** (WebSocket hub broadcasting the feed)

---

## 8. Data model (relational)

```
Project 1──* Task          (owner drives engineer routing; status)
Project 1──* Artifact      (filename, content, revision — source + docs)
Project 1──* Event         (agent, message, created_at — the activity feed)
Codebase 1──* CodeFile     (path, language, size, summary)
Codebase 1──* CodeEdge     (src→dst import edge — the knowledge graph)
Codebase 1──* WikiPage     (slug, title, content — auto-wiki)
```
Long-term semantic memory (embeddings) lives in the **vector store**, not these
tables. Alembic migrations 0001→0004 create/evolve the schema.

---

## 9. Deployment (how it's actually live)

- **Local/dev:** `pip install -e .` → mock LLM + SQLite + in-memory. `python -m
  ai_company.cli "…"` or `uvicorn ai_company.api.main:app`.
- **Production (the live deploy):** Hostinger VPS, Docker compose: Postgres+pgvector,
  Redis, backend (8003), frontend (8004), behind the host **nginx** which
  reverse-proxies `/api/`→backend and `/`→frontend, with **Let's Encrypt HTTPS**
  (certbot) and HTTP→HTTPS redirect. Backend runs `alembic upgrade head` on boot.
  Live at **https://aicompany.datallmai.com** using real OpenAI.
- **CI:** GitHub Actions — backend tests + lint + migration check, frontend
  typecheck + build, Docker image builds.
- **Real bugs fixed during deploy (good "tell me about a hard bug" stories):**
  missing `alembic`/`psycopg2` in the image; the WebSocket 500 (auth dependency
  needed `HTTPConnection`, WS auth via query token); and **pytest missing in the
  prod image** which silently failed *every* project's QA — fixed by adding a `qa`
  extra to the image and verified by re-running the same project (QA passed, PR produced).

---

## 10. Likely interview Q&A

**Q: Walk me through what happens when a user submits a requirement.**
→ Use §6, end to end: intake → research → plan → (plan gate) → engineering → QA →
review gate (bounded revision loop) → docs → PR → executive report; every step is
metered, audited, and streamed.

**Q: How do agents stay decoupled / how would you add a new agent?**
→ Agents depend only on `RunContext` + abstractions. To add one: subclass `Agent`
(or `EngineerAgent`), give it a domain prompt + permission role, grant scopes in
`ROLE_SCOPES`, register it for routing (`ENGINEERS`) or add a graph node. No
existing agent changes.

**Q: How is it provider-agnostic? What if the LLM SDK is missing?**
→ `LLMProvider` ABC + `get_llm()` factory chosen by `Settings`. On any init
failure it degrades to the deterministic mock, so the system always runs.

**Q: How do you prevent an agent from doing something it shouldn't?**
→ Least-privilege: every tool declares a required scope; each role gets only the
scopes it needs; the `ToolGateway` denies + audits out-of-scope calls; fs tools
are sandboxed to the workspace.

**Q: How does the human-in-the-loop gate work technically?**
→ The graph node sets status `awaiting_*`, then `await`s an `asyncio.Future` held
in an `ApprovalRegistry`. The API decision endpoint calls `resolve()` to complete
the future. `asyncio.wait_for` provides a timeout fallback so a run never hangs.

**Q: Why LangGraph, and what if it's not installed?**
→ It gives a stateful graph with conditional edges (ideal for the review gate +
revision loop). We also ship an equivalent built-in async runner; because the
state is a serializable TypedDict, both run identically — LangGraph is optional.

**Q: How does brownfield (existing-codebase) work?**
→ Ingest clones/walks the repo, chunks + embeds files into the vector store, and
builds an import dependency graph via `ast`. Engineers retrieve relevant existing
files (RAG) before editing; `/ask` gives cited Q&A; a wiki is auto-generated.

**Q: How is reliability handled in agent-to-agent messaging?**
→ At-least-once delivery with consumer groups; failed handlers requeue up to
`max_attempts`, then dead-letter — so a poison message never blocks the stream.

**Q: How do you test an LLM system deterministically?**
→ The mock provider returns rule-based, valid outputs per role, and dev uses
SQLite + in-memory vectors/bus — so the full pipeline is fast and deterministic.
55 backend tests cover pipeline, agents, tools/permissions, queue, approvals, API.

**Q: Biggest limitation / what's honest about it?**
→ With a *real* LLM, QA pass/fail genuinely varies by task (the mock always
passes by design). It's strongest on greenfield + well-scoped tasks; the knowledge
graph is import-level, not full semantic. Those are the real edges, not hidden.

---

## 11. 60-second summary to memorize

> "It's a self-hosted multi-agent system that runs a whole software org. A CEO
> agent plans a requirement into tasks, routes them to specialized engineer
> agents, a QA agent runs the tests, a docs agent writes the docs, and it opens a
> pull request — with optional human approval gates and a full audit trail.
> Everything is built on abstractions: the LLM provider, the database, the tools,
> and the message bus each have a production and a zero-dependency dev
> implementation behind one interface, so it runs offline for development and
> scales to Postgres + Redis + a real LLM in production by configuration alone.
> It's FastAPI + LangGraph + SQLAlchemy on the backend, Next.js on the front,
> deployed with Docker behind nginx with HTTPS. The design themes are
> least-privilege governance, graceful degradation, and ownership — the customer
> runs it, instead of renting a hosted black box."

---

## 12. Component reference (detailed, plain language)

Think of the system as a **company building**. Each module is a department. Here's
what each one *is*, what it *holds/does*, and who it *talks to*.

### 12.1 `config.py` — the company rulebook
- **What:** one `Settings` object that reads environment variables / `.env`.
- **Holds:** which LLM to use, DB URL, Redis URL, whether auth is on, whether the
  human gates are on, timeouts, etc.
- **Why it matters:** behaviour is driven by **config, not code edits**. The same
  code runs as "mock + SQLite" locally and "OpenAI + Postgres + Redis" in prod —
  only the env values differ.
- **Talks to:** everyone reads it (via `get_settings()`).

### 12.2 `llm/` — the "brain socket"
- **What:** a universal plug for language models. `LLMProvider` is the socket
  shape; OpenAI / Anthropic / Ollama / Mock are the different plugs.
- **Does:** `complete(system, user)` → returns text + token counts.
- **Key trick:** if the chosen model can't be created (no key, SDK missing), it
  **falls back to the mock** so the app never crashes.
- **Talks to:** every agent (through the `Agent` base, which also meters cost).

### 12.3 `agents/` — the staff
- **`Agent` base** = shared skills every employee has: ask the LLM (and auto-log
  the cost), post an update to the activity feed, and read/write long-term memory.
- **CEO** = manager: makes the plan, decides approve/reject, writes the report.
- **Engineers** (FE/BE/DB/DevOps/AI) = the builders; same base, different specialty
  prompt + different permissions.
- **QA** = tester: runs the generated tests.
- **Research** = analyst: studies the task first.
- **Docs** = technical writer.
- **Talks to:** the LLM, the tool gateway (to touch files / run tests / open PRs),
  the repository (to save work), and memory.

### 12.4 `orchestration/` — the workflow engine (the "conveyor belt")
- **`graph.py`** = the assembly line: defines the order of stations (research →
  plan → gate → engineering → QA → review → docs → PR → report) and the branches
  (approve vs reject vs give up).
- **`state.py` (`PipelineState`)** = the clipboard that travels down the belt,
  collecting results at each station (tasks, code, QA result, decision, docs…).
- **`context.py` (`RunContext`)** = the toolbox handed to each worker for one job
  (their LLM, database handle, file workspace, cost meter, tool access).
- **`runner.py` (`run_project`)** = the "start the line" button: sets up the job
  and drives it to the end.
- **`approvals.py`** = the pause buttons (plan gate, final gate) where a human can
  step in.

### 12.5 `tools/` — the equipment room (with a security guard)
- **`ToolGateway`** = the guard at the door. Every time an agent wants to use a
  tool, it asks the gateway. The guard checks "is this role allowed?", writes it
  in the logbook (audit feed), then hands over the tool.
- **Tools:** read a file, write a file (only inside the project folder),
  run the tests, open a GitHub PR. Plus brownfield tools: ingest a repo, build the
  dependency graph, answer code questions.
- **Why:** an engineer can't open PRs; QA can't rewrite source. Least privilege.

### 12.6 `memory/` — the filing cabinets
- **Repository (relational):** the only clerk allowed to touch the SQL database.
  Stores projects, tasks, files produced, and every event. Agents ask the clerk;
  they never open the cabinet themselves.
- **Vector store (RAG):** the "things we've learned" cabinet — past research,
  decisions, and (for brownfield) chunks of existing code, stored as math vectors
  so you can search by *meaning*, not exact words.

### 12.7 `queue/` — the internal mail room
- A durable message bus so agents/steps can hand off work reliably. If a delivery
  fails, it retries; if it keeps failing, it goes to a "dead-letter" tray instead
  of blocking everyone.

### 12.8 `api/` — the front desk
- FastAPI app exposing the buttons the dashboard presses (start a project, fetch
  status, approve/reject, ingest a repo, ask a question), plus the **live feed**
  WebSocket. Checks the API key on every request.

### 12.9 `observability/` — the accountant + CCTV
- Structured logs (CCTV of what happened) and the cost meter (every LLM call's
  tokens → dollars), surfaced in the report and the `/metrics` endpoint.

---

## 13. End-to-end flow + every API call, in simple language

### 13.1 The story (no code)
You type *"Build a function that reverses words in a sentence"* and hit **Start**.
Behind the scenes: an analyst researches it, a manager breaks it into tasks and
assigns them, engineers write the code, a tester runs it, the manager checks the
result (and loops back if it failed, up to a limit), a writer documents it, and
finally a pull request is opened and the manager writes a summary. The whole time,
a live ticker shows each step, and the cost is counted.

### 13.2 The exact API calls (what the dashboard actually does)

> Base URL in production: `https://aicompany.datallmai.com/api`
> (nginx strips `/api/` and forwards to the backend). Every call sends the API key.

**1) Page loads → dashboard fetches current state**
```
GET /api/metrics            -> { projects, completed, in_flight, total_cost_usd }
GET /api/projects           -> [ {id, title, status, cost_usd}, ... ]
```
Plain English: "How many projects, how much spent, and list them."

**2) Dashboard opens the live feed (WebSocket)**
```
WS  wss://.../api/ws?key=<API_KEY>
```
Plain English: "Open a phone line that stays connected so the server can push me
every agent update in real time." (The key is in the URL because browsers can't
add headers to a WebSocket.)

**3) You click Start Project**
```
POST /api/projects
body: { "requirement": "Build a function that reverses words in a sentence" }
-> { "project_id": 2, "status": "running" }
```
Plain English: "Start this job." The server replies **immediately** with an id and
runs the work in the background — it does *not* make you wait. (You *can* pass
`"wait": true` to block and get the full result, which is how the test scripts run.)

**4) The run executes (server-side, no calls from you)**
`run_project()` does, in order: create the project row → Research → CEO plan →
(optional plan gate) → Engineering → QA → CEO review (loop on fail) → Docs →
open PR → CEO report. Each step pushes a line down the WebSocket from step 2.

**5) Dashboard shows progress**
The feed messages arrive live. The detail panel re-fetches:
```
GET /api/projects/2   -> { status, decision, revision, pr_url, final_report,
                           cost_usd, awaiting_plan_approval, awaiting_approval,
                           events:[{agent, message, created_at}, ...] }
```

**6) (Only if human gates are ON) you approve or reject**
```
GET  /api/projects/2/plan                 -> the proposed task list (to review/edit)
POST /api/projects/2/plan/decision        body: {decision:"approve", tasks:[...]} 
POST /api/projects/2/decision             body: {decision:"approve"}  (final gate)
```
Plain English: "Show me the plan; I approve (maybe with edits)" and later "ship it
/ send it back." Technically this *unblocks* a paused run (see §14.4).

**7) Brownfield (optional) — work against an existing repo**
```
POST /api/codebases             body: {source:"<git url or path>"}   -> indexes it
GET  /api/codebases             -> list
GET  /api/codebases/1/files     -> file index
GET  /api/codebases/1/graph     -> dependency graph (hubs, edges)
POST /api/codebases/1/wiki      -> auto-generate the wiki
POST /api/ask                   body: {question:"where is auth?", codebase:"x"}
                                -> { answer, citations:[files] }
```

### 13.3 One request's life cycle (POST /api/projects)
1. Browser → HTTPS → **nginx** (port 443) → strips `/api/` → **backend** (8003).
2. FastAPI runs the **auth dependency** first → key valid? if not, 401.
3. The body is parsed/validated into a **Pydantic `CreateProjectRequest`**.
4. Handler makes an **emitter** bound to the WebSocket hub, schedules
   `run_project(...)` as a **background task**, and returns `{project_id}` now.
5. The background task runs the graph; each agent step calls `emit()` →
   saved to DB **and** pushed to every connected dashboard.
6. You watch it finish live; the detail panel reads `GET /projects/{id}`.

---

## 14. Python concepts — explained simply, with real examples

Each concept: a one-line **plain meaning**, an **analogy**, **where we use it**,
and a **tiny snippet**.

### 14.1 `async` / `await` (asynchronous code)
- **Plain meaning:** "start a slow thing, and let other work happen while waiting,
  instead of freezing."
- **Analogy:** a waiter takes table 2's order *while* table 1's food cooks — one
  waiter, many tables. (Sync = stand at table 1 until the food is done.)
- **Why here:** the app spends most time *waiting* on the LLM, database, and
  network. Async lets one server handle many projects at once.
- **Snippet:**
  ```python
  async def complete(self, system, user):
      resp = await self._client.chat.completions.create(...)  # wait, but yield
      return resp
  ```
  `await` = "pause here, let others run, resume when the answer arrives."

### 14.2 The event loop, tasks, and `Future`
- **Plain meaning:** the event loop is the single manager that juggles all the
  paused `await`s. A `Task` is a job it's juggling. A `Future` is an "IOU" — a box
  that will hold a result *later*.
- **Analogy:** you take a ticket at the deli (`Future`); you go do other things;
  when your number is called the ticket is "fulfilled."
- **Where here:** the **human approval gate**. The run creates a `Future` and
  `await`s it (the run pauses). Later, the API decision endpoint *fulfils* that
  Future, and the run wakes up and continues:
  ```python
  fut = loop.create_future()          # IOU created, run waits on it
  result = await asyncio.wait_for(fut, timeout=300)  # wait, but give up after 5 min
  # ...elsewhere, when the human clicks Approve...
  fut.set_result(Decision("approve")) # IOU fulfilled -> run resumes
  ```
- **Background task:** `asyncio.create_task(run_project(...))` = "start this job and
  don't wait for it" — that's why `POST /projects` returns instantly.

### 14.3 Classes, inheritance, and abstract base classes (ABC)
- **Plain meaning:** a class is a blueprint; inheritance = "is a kind of"; an ABC
  is a blueprint that *demands* certain methods exist but doesn't fill them in.
- **Analogy:** "Employee" defines that everyone must `do_work()`, but each role
  fills it in differently. You can't hire a generic "Employee" — only a concrete
  role.
- **Where here:** `LLMProvider`, `Agent`, `MessageBus` are ABCs; `OpenAIProvider`,
  `CEOAgent`, `RedisStreamsBus` are concrete fills.
  ```python
  class LLMProvider(ABC):
      @abstractmethod
      async def complete(self, system, user): ...   # must be implemented
  class OpenAIProvider(LLMProvider):
      async def complete(self, system, user): ...   # the real version
  ```
- **Payoff (polymorphism):** code says `provider.complete(...)` without caring
  *which* provider — swap them freely.

### 14.4 Type hints + `TypedDict` + `dataclass`
- **Plain meaning:** labels that say what type a value is. They don't change
  behaviour; they catch mistakes and document intent.
- **`dataclass`** = a class that's just a bundle of named fields, written for you:
  ```python
  @dataclass
  class LLMResult:
      text: str
      input_tokens: int = 0
  ```
- **`TypedDict`** = a plain dictionary, but with known keys/types. We use it for
  `PipelineState` because it's a normal dict (easy to copy/serialize) *and* typed:
  ```python
  class PipelineState(TypedDict, total=False):
      requirement: str
      tasks: list[dict]
  ```
  `total=False` = "all keys optional" (the dict fills up as the pipeline runs).

### 14.5 Pydantic (data validation)
- **Plain meaning:** define the *shape* of incoming/outgoing data; Pydantic checks
  and converts it automatically, and rejects bad input.
- **Analogy:** a form with required fields and types — submit a bad form, it
  bounces back with a clear error.
- **Where here:** every API body (`CreateProjectRequest`) and the `Settings` config.
  ```python
  class CreateProjectRequest(BaseModel):
      requirement: str = ""
      wait: bool = False
  ```
  FastAPI auto-validates the JSON into this and returns a 422 if it's wrong.

### 14.6 Decorators (`@something`)
- **Plain meaning:** a wrapper that adds behaviour to a function without changing
  its body. `@x` above a function means "pass me through `x` first."
- **Analogy:** gift-wrapping — same gift inside, extra layer outside.
- **Where here:**
  - `@app.post("/projects")` → "register this function as the handler for that URL."
  - `@retry(...)` → "if this LLM call fails, automatically try again with backoff."
  - `@dataclass`, `@abstractmethod`, `@lru_cache` (cache the result so
    `get_settings()` builds Settings once).

### 14.7 Context managers (`with` / `async with`)
- **Plain meaning:** "do setup, run my block, then *always* clean up" — even if an
  error happens.
- **Analogy:** checking out a library book auto-returns it when you leave the room.
- **Where here:** database sessions — commit on success, roll back on error, always
  close:
  ```python
  async with get_session() as session:
      ...                      # do DB work
  # session committed/closed automatically here
  ```

### 14.8 Dependency injection (DI)
- **Plain meaning:** instead of a function reaching out to grab what it needs, you
  *hand it* what it needs. Makes testing easy (hand it a fake).
- **Where here:** every agent receives a `RunContext` (its LLM, DB, tools). In
  tests we pass a fake context. FastAPI does DI too: `Depends(require_api_key)`
  injects the auth check into every route.

### 14.9 The Strategy + Factory patterns (named ideas)
- **Strategy:** many interchangeable implementations behind one interface (our LLM
  providers / bus backends / vector stores).
- **Factory:** a function that picks and builds the right one from config
  (`get_llm()`, `get_bus()`). Caller says "give me a provider," not "give me OpenAI."

### 14.10 Generators (`yield`)
- **Plain meaning:** produce items one at a time, on demand, instead of building a
  giant list in memory.
- **Analogy:** a vending machine dispensing one snack per press vs. dumping the
  whole stock on the floor.
- **Where here:** walking a big repo during ingestion:
  ```python
  def _iter_files(root):
      for p in root.rglob("*"):
          if wanted(p):
              yield p          # hand back one file at a time
  ```

### 14.11 The `ast` module (reading code as data)
- **Plain meaning:** Python can parse Python source into a tree you can inspect —
  *without running it*.
- **Where here:** the knowledge graph reads each file's `import` statements to find
  which files depend on which:
  ```python
  tree = ast.parse(source)
  for node in ast.walk(tree):
      if isinstance(node, ast.ImportFrom):
          ...   # record an edge: this file -> the imported module
  ```

### 14.12 Security bits worth naming
- **`hmac.compare_digest(a, b)`** — compares the API key in *constant time* so an
  attacker can't guess it character-by-character by timing responses.
- **Path sandboxing** — file tools resolve the path and refuse anything that
  escapes the project folder (blocks `../../etc/passwd` tricks).

---

## 15. If you remember nothing else
- It's an **organization of AI agents**, not one assistant.
- Everything sits behind **abstractions with a mock/dev fallback**, so it runs
  offline and scales to prod by **config only**.
- **Governance** is the differentiator: human gates, least-privilege tools, audit,
  cost metering, and **you own it**.
- The hard engineering is **async orchestration** (the graph + approval futures),
  **provider abstraction**, and **brownfield memory** (RAG + import graph).
