# AI Company OS

A multi-agent AI company operating system: specialized AI agents (CEO, Developer,
QA, and — in later stages — Documentation, Research, and specialized engineers)
collaborate to take a software requirement from intake through a GitHub pull
request and an executive report.

```
Requirement → CEO (plan) → Developer (code) → QA (test)
            → CEO review gate (approve / reject → revise) → GitHub PR → CEO report
```

This repo is being delivered in **staged, reviewable PRs**. **Stage 1 (this code)**
is the production backend foundation. See the roadmap below.

## Design principles

- **Provider-abstracted LLM.** Agents depend on one interface; OpenAI, Anthropic,
  or a deterministic mock are swappable by config. Every call is **cost-metered**.
- **Real persistence + RAG memory.** Structured state in SQLAlchemy (Postgres in
  prod), long-term semantic memory in **pgvector**. Agents recall prior work.
- **Runs anywhere.** With no services and nothing installed it degrades to SQLite
  + in-memory vectors + mock LLM, so it boots in seconds for dev and CI. Point it
  at Postgres/Redis/OpenAI for production — no code changes.
- **Observable.** Structured logging, a persisted activity feed, token/cost
  metering, retries on LLM calls, and a bounded QA→revision loop.

## Architecture

```
backend/ai_company/
  config.py              Pydantic settings (env-driven)
  llm/                   Provider abstraction: openai · anthropic · mock + factory
  memory/                SQLAlchemy models, async engine, repository, pgvector RAG
  agents/                Agent base + CEO / Research / specialized engineers / QA / Docs
  orchestration/         LangGraph graph (+ built-in fallback), state, RunContext, runner
  tools/                 Permission-scoped tool registry + gateway (fs, test runner, github)
  queue/                 A2A message bus: Redis Streams + in-memory, retries + DLQ
  mcp/                   MCP server exposing the tool registry over the protocol
  observability/         Structured logging + cost metering
  api/                   FastAPI app + WebSocket activity feed + approval endpoint
  cli.py                 Command-line entry point
```

### Agent-to-agent infrastructure (Stage 2)

- **Message bus** (`queue/`) — durable at-least-once delivery with consumer
  groups, bounded retries, and a dead-letter queue. Redis Streams in prod
  (`REDIS_URL=…`), an asyncio in-memory bus with identical semantics for dev/CI.
- **Permission-scoped tools** (`tools/`) — every tool declares a required scope;
  each agent role is granted a least-privilege scope set (e.g. only `devops`
  may open PRs, only `dev` may write files). The gateway denies and audits
  out-of-scope calls; filesystem tools are sandboxed to the project workspace.
- **MCP server** (`mcp/`) — the same registry published over the Model Context
  Protocol; an external client is bound to a role and sees only its tools.
  `python -m ai_company.mcp.server` (needs the `mcp` extra).
- **Human-in-the-loop** — with `HUMAN_APPROVAL=1`, the CEO review gate pauses,
  emits `awaiting_approval`, and waits for `POST /projects/{id}/decision`
  (approve → PR, reject → revise). Falls back to the CEO recommendation after
  `APPROVAL_TIMEOUT_SECONDS`. The dashboard shows Approve/Reject buttons.

The orchestration graph (conditional edge on the CEO review gate):

```
START → research → ceo_plan → engineering → qa → ceo_review ──approve──→ docs → create_pr → ceo_report → END
                                  ▲                      │
                                  └───────── reject ─────┘   (bounded by MAX_REVISIONS, else give_up)
```

`research` investigates the requirement first (findings ground the plan and are
stored in RAG memory). `engineering` routes each task to the specialized engineer
its owner names (frontend / backend / database / devops / ai); the matched
engineers collaborate to produce the artifacts. `docs` generates README, API
reference, and changelog once the work is approved, riding along in the PR.

## Quick start — zero dependencies

```bash
cd backend
pip install -e .            # core deps only; mock LLM + SQLite + in-memory vectors
python -m ai_company.cli "Build a function that converts a title to a URL slug"
```

Demo the revision loop (QA fails once, dev fixes, QA passes):

```bash
FORCE_QA_FAIL=1 python -m ai_company.cli "Build a slugify utility"
```

## Run the API

```bash
cd backend && uvicorn ai_company.api.main:app --reload
# POST a project (blocking) and watch the result:
curl -s localhost:8000/projects -H 'content-type: application/json' \
     -d '{"requirement":"Build a slugify utility","wait":true}' | jq
# Live feed: connect a WebSocket client to ws://localhost:8000/ws
```

## Dashboard (Next.js)

A control dashboard (project intake, live activity feed over WebSocket, project
list, and per-project detail with task breakdown, QA status, cost, and the
executive report) lives in `frontend/`.

```bash
# 1. Start the backend (in one terminal)
cd backend && .venv/bin/uvicorn ai_company.api.main:app --reload

# 2. Start the dashboard (in another)
cd frontend
cp .env.local.example .env.local        # points at http://localhost:8000
npm install
npm run dev                             # http://localhost:3000
```

Type-checked (`npm run typecheck`) and production-buildable (`npm run build`).

## Production stack (Docker)

```bash
cp backend/.env.example backend/.env   # add OPENAI_API_KEY / ANTHROPIC_API_KEY, API_KEY
docker compose up --build              # Postgres+pgvector, Redis, backend API (migrated), dashboard
```

Compose runs `alembic upgrade head` before starting the API, serves the backend
on :8000 (with a healthcheck) and the dashboard on :3000.

## Security, migrations, metrics (Stage 5)

- **Auth** — set `API_KEY` to require `X-API-Key: <key>` (or `Authorization:
  Bearer <key>`) on every route except `/healthz` and the docs. Empty = open (dev).
  The dashboard forwards `NEXT_PUBLIC_API_KEY` automatically.
- **Migrations** — `cd backend && alembic upgrade head` (Alembic is the schema
  source of truth in prod; `init_db()` create_all remains for dev/tests).
- **Metrics** — `GET /metrics` returns project counts, status breakdown, and
  total LLM spend; the dashboard shows them in a metrics bar.

## CI

GitHub Actions (`.github/workflows/`): backend (ruff + pytest + migration apply),
frontend (typecheck + build), and Docker image builds for both services.

## Real models / real PRs

```bash
export OPENAI_API_KEY=sk-...     # or ANTHROPIC_API_KEY=...  (LLM_PROVIDER auto-detects)
export OPEN_REAL_PR=1 && gh auth login   # opens an actual GitHub PR
```

## Tests

```bash
cd backend && pip install -e ".[dev]" && pytest -q
```

## Roadmap

- **Stage 1 — Backend foundation** ✅ *(this PR)* — provider-abstracted LLM, RAG
  memory, CEO/Dev/QA agents, LangGraph orchestration, GitHub PRs, FastAPI + WS,
  cost metering, Docker.
- **Stage 2 — A2A infrastructure** ✅ — durable message bus (Redis Streams +
  in-memory fallback) with retries + DLQ; MCP server exposing permission-scoped
  tools; per-agent least-privilege scopes; human-in-the-loop approval gate
  (`HUMAN_APPROVAL=1`) wired to the dashboard. See `queue/`, `tools/`, `mcp/`,
  `orchestration/approvals.py`.
- **Stage 3 — Remaining agents** ✅ — Research (pre-implementation, feeds RAG
  memory), Documentation (README/API/changelog into the PR), and specialized
  Frontend / Backend / Database / DevOps / AI engineers with CEO task routing.
  See `agents/research.py`, `agents/documentation.py`, `agents/engineers.py`.
- **Stage 4 — Next.js dashboard** ✅ — project intake, live WebSocket feed,
  project list, per-project detail (tasks, QA, cost, executive report). See
  `frontend/`. *(Approval-gate UI lands with Stage 2's human-in-the-loop hook.)*
- **Stage 5 — Hardening** ✅ — API-key auth (`API_KEY`, `X-API-Key`/Bearer),
  `/metrics` aggregation + dashboard metrics bar, Alembic migrations
  (`alembic upgrade head`, run on container start), GitHub Actions CI (backend
  tests + ruff + migration check, frontend typecheck/build, Docker image builds),
  and full deploy configs (backend + frontend Dockerfiles, compose with
  healthchecks). See `.github/workflows/`, `migrations/`, `api/security.py`.
