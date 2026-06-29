# AI Company OS — Project Context

> Living snapshot of what this project is, how it's built, what's shipped, and
> what's still open. Sanitized — credentials live on the server / in deploy
> notes, never here.

_Last updated: 2026-06-05_

## What it is

An autonomous, multi-agent **AI company operating system**: you describe a
software requirement and a swarm of specialized agents takes it end-to-end —
**research → plan → code → test → docs → pull request** — with a live activity
feed, human-approval gates, and cost metering.

## Stack

- **Backend:** Python, FastAPI, async SQLAlchemy, Pydantic settings.
- **Orchestration:** LangGraph `StateGraph` with a built-in async fallback
  runner (same pipeline runs under both).
- **LLM:** provider-abstracted (OpenAI / Anthropic / Ollama / mock), switchable
  by config. Prod currently uses OpenAI.
- **Persistence:** Postgres + pgvector (RAG); SQLite + in-memory vectors as a
  dev fallback. Redis (or in-memory) for the agent-to-agent (A2A) bus.
- **Frontend:** Next.js 14 (App Router) + TypeScript. CSS-variable theming
  (dark default + light toggle).
- **Infra:** Docker Compose on a Hostinger VPS, host nginx reverse proxy,
  Let's Encrypt HTTPS, cookie-based login gate.

## Architecture patterns

- **Repository pattern** — `backend/ai_company/memory/repository.py` is the
  single read/write path to the DB. Agents never touch SQLAlchemy directly,
  which keeps persistence out of agent logic and makes agents unit-testable
  against in-memory SQLite.
- **Typed state** — `orchestration/state.py` defines `PipelineState`
  (`TypedDict`), the JSON-serializable data passed between graph nodes. Live
  services (DB, LLM, event emitter) travel separately in `RunContext`
  (`orchestration/context.py`), so the same pipeline runs identically under
  LangGraph and the fallback runner.
- **Alembic migrations** — `backend/migrations/versions/` (0001 initial →
  0002 codebases → 0003 code_edges → 0004 wiki_pages). The backend runs
  `alembic upgrade head` on startup.

## Agents & pipeline

CEO (planner/reviewer), Research, specialized engineers (Frontend / Backend /
Database / DevOps / AI), QA, Documentation, DevOps (PR).
Graph: `research → ceo_plan → engineering → qa → ceo_review →(approve)→ docs →
create_pr → ceo_report`, with optional human gates for plan and final review.

## Features shipped

- Core CEO→Dev→QA→PR loop; research grounding; specialized engineers.
- Durable A2A message bus (Redis Streams + in-memory fallback, retries + DLQ).
- Permission-scoped tool registry + gateway; MCP server; workspace sandbox.
- Human-in-the-loop approval gates (plan gate + final review gate).
- Codebase ingestion / brownfield: knowledge graph (AST-based), cited Q&A,
  filtered vector search, auto-Wiki generation.
- API-key auth, `/metrics` + cost metering, structured logging.
- Next.js dashboard: workspace + knowledge base, run timeline, metrics bar,
  live feed, **Blitzy-style UI** (dark default + light toggle, hero, sidebar,
  agent-swarm visual).
- Playwright E2E suite (`e2e/`) driving the live deployment in a real browser.

## Deployment

- Live behind a site-wide login gate (cookie-based; one-time login then a
  long-lived cookie — no re-prompt on refresh; WebSocket feed works through it).
- Routing: `/api/` → backend, `/docs/` → static docs, `/` → Next.js frontend.
- Docs site served at `/docs/` (overview, architecture/design PDF, component
  deep dive, comparison, interview prep).
- Redeploy = rsync code to the box → `docker compose ... up -d --build`.
  Code changes REQUIRE `--build` (a plain `up -d` reuses the stale image).
- Auth, nginx config, and all secrets (API key, OpenAI key, login password,
  gate cookie token) live only on the server — intentionally **not** in this
  repo. See the private deploy notes.

## PR / branch workflow

New work ships via feature branch + PR (not direct to `main`). Push and open the
PR as the repo owner account, then switch the active CLI account back.

History: PR #1 light enterprise theme · PR #2 Blitzy UI (merged + deployed) ·
PR #3 Playwright E2E tests.

## Open threads

- Fold the nginx cookie-gate + `/docs` redirect into the repo's `deploy/`
  nginx template so they survive a config regen (currently box-only).
- Rotate the OpenAI key that was once pasted into a chat.
- Wire up CI on PRs — `.github/workflows/` aren't on the remote yet (token
  lacks the `workflow` scope), so PRs currently show no checks.

## Where to read more

- `docs/AI-Company-OS.pdf` — requirements, architecture, design, usage.
- `docs/COMPONENT-DEEP-DIVE.md` — per-component deep dive.
- `docs/FEATURE-ROADMAP.md`, `docs/INTERVIEW-PREP.md`, `docs/AI-Company-OS-Comparison.pdf`.
