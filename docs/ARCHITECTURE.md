# AI Company OS — Architecture

> System architecture of the autonomous multi-agent software-delivery platform.
> Companion to [DESIGN.md](DESIGN.md) (rationale & trade-offs). Sanitized — no
> secrets. Last updated: 2026-06-15.

## 1. What it is

A multi-agent "AI company" that takes a software requirement and runs it
end-to-end — **research → plan → code → test → docs → pull request** — with a
live activity feed, human-approval gates, cost metering, and pluggable code-gen
backends. Python core (FastAPI + LangGraph) + a Next.js dashboard.

## 2. High-level topology

```
┌──────────────────────────────────────────────────────────────────┐
│  Browser (dashboard)                                               │
│  Next.js 14 / TS  ── REST + WebSocket ──┐                          │
└─────────────────────────────────────────┼────────────────────────┘
                                           │  (nginx: /api, /, /docs; cookie gate)
┌──────────────────────────────────────────▼───────────────────────┐
│  FastAPI app  (api/main.py)                                        │
│   • REST: projects, metrics, codebases, plan/decision, wiki        │
│   • WS:  /ws live activity feed (api/ws.py)                        │
│   • auth: X-API-Key / Bearer (api/security.py)                     │
└───────────────┬───────────────────────────────────────────────────┘
                │ run_project(...)            (orchestration/runner.py)
        ┌───────▼─────────────────────────────────────────────┐
        │  Orchestration graph (LangGraph or fallback runner)  │
        │  research → plan → [gate] → engineering → qa →        │
        │  ceo_review →(approve) docs → create_pr → ceo_report  │
        └───┬───────────────┬───────────────┬──────────────────┘
            │ RunContext (DI)│ PipelineState │ tools (gateway)
   ┌────────▼───┐   ┌────────▼────┐   ┌──────▼─────────────────────┐
   │ LLM provider│   │ Persistence │   │ Tools (permission-scoped)  │
   │ openai/anth/│   │ SQLAlchemy  │   │ fs / test / github / aider │
   │ ollama/mock │   │ + pgvector  │   │ / openhands / ingest       │
   └─────────────┘   │ Repository  │   └────────────────────────────┘
                     │ + RAG vector│   ┌────────────────────────────┐
                     └─────────────┘   │ A2A bus: Redis Streams / mem│
                                       └────────────────────────────┘
```

## 3. Backend layout (`backend/ai_company/`)

| Package | Responsibility |
|---|---|
| `api/` | FastAPI app (`main.py`), schemas (`schemas.py`), auth (`security.py`), WebSocket feed (`ws.py`) |
| `orchestration/` | The agent graph (`graph.py`), serializable `PipelineState` (`state.py`), DI `RunContext` (`context.py`), top-level `run_project` (`runner.py`), approval registries (`approvals.py`) |
| `agents/` | `base.Agent`, `ceo`, `research`, `engineers` (FE/BE/DB/DevOps/AI), `qa`, `documentation`, `wiki`, `codebase_qa` |
| `llm/` | Provider abstraction (`base.LLMProvider`), `factory.get_llm`, `openai`/`anthropic`/`ollama`/`mock` providers |
| `memory/` | Async SQLAlchemy engine (`db.py`), ORM `models.py`, `repository.py` (single DB path), vector store + embeddings (`vector.py`, `embeddings.py`) |
| `tools/` | Permission-scoped registry + gateway (`registry.py`, `permissions.py`), `github`, `testrunner`, `ingest`, `graph`, and the heavy-engineer backends `aider_engineer`, `openhands_engineer` |
| `queue/` | A2A message bus — `redis_bus` (Redis Streams) / `memory_bus` fallback, selected by `factory` |
| `mcp/` | MCP server exposing tools (`server.py`) |
| `observability/` | Structured logging (`logging.py`), cost/token metering (`metrics.CostTracker`) |
| `config.py` | Pydantic `Settings` — single source of config |
| `cli.py` | Run a project from the command line |

## 4. The orchestration graph

Defined in `orchestration/graph.py`:

```
START → research → ceo_plan → plan_gate → engineering → qa → ceo_review
   ceo_review --approve--> docs → create_pr → ceo_report → END
   ceo_review --reject---> engineering        (bounded revision loop)
   ceo_review --give_up--> ceo_report → END   (revision ≥ max_revisions)
```

- **Nodes** are async closures over a `RunContext`, each taking `PipelineState`
  and returning a partial dict that is merged in.
- **Dual runtime:** runs on **LangGraph** (`StateGraph`, conditional edge on the
  review gate) when installed; otherwise an equivalent **built-in async runner**
  executes the same nodes + routing. Same behavior, zero hard dependency.
- **Cycle:** `reject → engineering` is a back-edge (the revision loop), bounded
  by `max_revisions`; `recursion_limit=50` is the LangGraph safety backstop.

### Nodes
| Node | Agent / action | LLM? |
|---|---|---|
| `research` | ResearchAgent — findings stored in RAG to ground later steps | yes |
| `ceo_plan` | CEOAgent — requirement → titled task list with owners | yes |
| `plan_gate` | optional human plan approval (`PLAN_APPROVAL=1`) | no |
| `engineering` | code-gen backend (see §6); bumps `revision` once/cycle | yes |
| `qa` | generates independent acceptance tests + runs the suite | mixed |
| `ceo_review` | approve/reject from QA; optional human gate (`HUMAN_APPROVAL=1`) | yes |
| `docs` | DocumentationAgent — README/API/CHANGELOG | yes |
| `create_pr` | GitHub tool (simulated or real PR) | no |
| `ceo_report` | executive summary + persisted status | yes |

## 5. State & dependency injection

Two separate things move through the pipeline:

- **`PipelineState`** (`state.py`, a `TypedDict`) — **JSON-serializable facts
  only**: requirement, tasks, artifacts, qa_passed/report, decision, revision,
  docs, pr_url, final_report, … Nodes return partial updates (overwrite-merged).
- **`RunContext`** (`context.py`, a dataclass) — **live services**: DB session,
  `Repository`, `Project`, `LLMProvider`, `CostTracker`, workspace path, event
  emitter, and the permission-scoped `ToolGateway`.

Keeping state serializable (services quarantined in `RunContext`) is what makes
the LangGraph/fallback equivalence work and leaves the door open to LangGraph
checkpointing/resume. See [DESIGN.md §2](DESIGN.md).

## 6. Engineering backends (pluggable)

`ENGINEER_BACKEND` selects how code is written; each falls back to `llm` if its
tool is unavailable:

| Backend | Mechanism | Strength |
|---|---|---|
| `llm` (default) | Built-in specialized engineers; each returns a `{filename: content}` JSON map | zero extra deps; deterministic with mock |
| `aider` | `tools/aider_engineer.py` runs the Aider CLI headless on the git workspace; tree read back as artifacts | repo-aware, multi-file, diff-based edits |
| `openhands` | `tools/openhands_engineer.py` runs OpenHands via a separate interpreter; it writes **and runs/debugs** code itself | autonomous "Devin-like" loop |

All backends produce the same artifact map, so QA, docs, and PR are unchanged.
The CEO routes `llm` tasks to engineers by `owner` (frontend/backend/database/
devops/ai).

## 7. Quality assurance

`agents/qa.py` + `tools/testrunner.py`:
- **Deterministic execution** — runs the project's tests (pytest, or a built-in
  fallback runner), not an LLM opinion.
- **Independent acceptance tests** — QA generates a `test_acceptance.py` derived
  from the *requirement* (not the engineer's own tests) and runs it alongside, so
  lenient self-tests can't rubber-stamp buggy code.
- Failures feed back into the next engineering cycle's prompt (the revision loop).

## 8. Memory & RAG

- **Structured state:** Postgres (prod) / SQLite (dev) via async SQLAlchemy,
  accessed only through `Repository`. Schema evolved via Alembic
  (`migrations/` 0001–0004: projects/tasks/events/artifacts → codebases →
  code_edges → wiki_pages).
- **Vector store:** pgvector (prod) / in-memory (dev), with a `where` predicate
  filtered before top-k. Used for agent recall and brownfield codebase Q&A.
- **Brownfield:** `tools/ingest.py` + `tools/graph.py` ingest an existing repo
  (AST-based knowledge graph), enabling cited Q&A (`agents/codebase_qa.py`) and
  auto-Wiki (`agents/wiki.py`).

## 9. Tools, permissions, A2A, MCP

- **Tool gateway** (`tools/registry.py`, `tools/permissions.py`): every tool call
  is permission-scoped per role (least privilege — e.g. only `devops` holds
  `github.pr`) and audited onto the activity feed.
- **A2A bus** (`queue/`): durable Redis Streams with retries + DLQ; in-memory
  fallback when `REDIS_URL` is unset.
- **MCP server** (`mcp/server.py`): exposes tools over the Model Context Protocol.

## 10. Frontend (`frontend/`)

Next.js 14 App Router + TypeScript. CSS-variable theming (dark default + light
toggle). Components: workspace (`NewProjectForm`, `ProjectList`, `ProjectDetail`,
`PlanReview`, `RunTimeline`, `ActivityFeed`, `MetricsBar`, `AgentSwarm`),
knowledge base (`KnowledgeBase`, `Wiki`, `Architecture`), shell (`Sidebar`,
`Hero`, `ThemeToggle`, `StatusBadge`). Live feed via WebSocket (`lib/useFeed`).

## 11. Deployment

- Docker Compose on a VPS: `db` (pgvector), `redis`, `backend` (FastAPI),
  `frontend` (Next.js). Host **nginx** reverse-proxies `/api/`, `/docs/`, `/`,
  with HTTPS (Let's Encrypt) and a **cookie-based login gate**.
- Backend runs `alembic upgrade head` on start. Code changes require a rebuild
  (`docker compose ... up -d --build`).
- See the private deploy notes for hosts/ports/credentials (not in this repo).

## 12. Observability

Structured JSON logging (`observability/logging.py`); per-call cost/token
metering (`CostTracker`) surfaced via `/metrics` and the dashboard; every agent
action emitted to the live feed and persisted as an `Event`.
