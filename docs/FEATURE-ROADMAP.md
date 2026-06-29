# AI Company OS — Competitive Feature Roadmap

**Goal:** close the gap with Blitzy, Devin (Cognition), and peers by adopting their
strongest *product* patterns — adapted to our owned, self-hosted, governed model.

This is an implementation backlog: each item names the competitor pattern it
mirrors, how it maps to our codebase, the design/UX element to build, and a
priority. Sourced from Blitzy's docs/how-it-works, Devin 2.0/2.2 release notes,
and competitor reviews (May 2026). Competitor specifics are vendor-reported.

Legend — **Priority:** P0 (differentiating, do first) · P1 (high) · P2 (later).
**Effort:** S (≤1d) · M (2–4d) · L (1–2wk) · XL (>2wk).

---

## What the competitors actually do (distilled)

| Pattern | Blitzy | Devin 2.x | Why it matters |
|---|---|---|---|
| **Plan-first, confirm-before-execute** | "Agent Action Plan (AAP)" — editable, human-approved before any code | Interactive Planning — editable plan in seconds, confirm before autonomous run | Trust + alignment; reduces wasted runs |
| **Structured intake** | WHY / WHAT / HOW prompt template | Task + repo context | Better outputs, lower variance |
| **Codebase onboarding → knowledge** | Ingest repo, map deps, **knowledge graph**; `.blitzyignore` | Devin Wiki (auto docs), Devin Search (cite-backed code Q&A) | Brownfield depth — the biggest gap |
| **Async batch + notify** | Launch job, get notified; "no need to watch" | Parallel cloud sessions | Fits long autonomous runs |
| **Progress dashboard** | Real-time agent activity, **confidence scores**, bottlenecks | Agents tab: child sessions, todos, PRs; inline file previews | Visibility into a long run |
| **Editable technical spec** | Tech Spec doc, editable + auto-updates with repo | Wiki kept in sync | The spec is the contract |
| **Design-aware** | Attach **Figma frames** to prompts | — | Frontend fidelity |
| **Workspace / Knowledge-Base modes** | UI toggle | Focus mode | Separates "do work" from "understand code" |

---

## Theme 1 — Plan-first workflow (P0)

The single most universal competitor pattern. Today our pipeline goes
`research → plan → engineering` with no human gate on the **plan** (only on the
final review). Add a plan-approval gate, mirroring Blitzy's AAP and Devin's
Interactive Planning.

| # | Feature | Maps to | Design element | Pri | Effort |
|---|---|---|---|---|---|
| 1.1 | **Plan-approval gate** — pause after `ceo_plan`, surface the task breakdown, require approve/edit/reject before engineering | `orchestration/graph.py` (new conditional edge after `ceo_plan`); reuse `approvals.py` | "Review Plan" card: editable task list, Approve / Edit / Reject buttons | P0 | M |
| 1.2 | **Editable plan** — user can add/remove/reword/re-own tasks before approval | new `PATCH /projects/{id}/plan`; `repo.update_tasks` | Inline-editable task rows, owner dropdown (frontend/backend/db/devops/ai) | P0 | M |
| 1.3 | **Structured intake (WHY/WHAT/HOW)** — replace single textarea with 3 guided fields, fed to CEO+Research prompts | `api/schemas.py` CreateProjectRequest; `agents/ceo.py`, `agents/research.py` prompts | 3-section intake form with helper placeholders, like Blitzy's template | P0 | S |
| 1.4 | **Effort/confidence estimate** — CEO returns an estimate per task; show before approval | `agents/ceo.py` plan() schema += `estimate`, `confidence` | Confidence chips on each task (Devin-style) | P1 | M |

---

> **Status (2026-05-31):** Sprint 1 (plan gate + WHY/WHAT/HOW intake) and the core
> of Sprint 2 — repo ingestion (2.1), `.aicompanyignore` (2.3), codebase Q&A (2.4),
> brownfield engineering (2.6) — are **shipped**. Remaining: knowledge graph (2.2),
> large-legacy context + auto-Wiki (2.5).

## Theme 2 — Codebase onboarding & knowledge (P0 — biggest competitive gap)

Blitzy's moat and Devin's Wiki/Search both come from **ingesting an existing
repo**. We're greenfield-only today. This unlocks brownfield work (the enterprise
use case) and is the highest-value investment.

| # | Feature | Maps to | Design element | Pri | Effort |
|---|---|---|---|---|---|
| 2.1 | **Repo ingestion** — clone/point at a repo, walk files, chunk, embed into vector memory | new `tools/ingest.py`; reuse `memory/embeddings.py` + `vector.py` | "Connect a repository" flow; progress bar with file counts | P0 | L |
| 2.2 | **Codebase knowledge graph** — extract modules, imports, symbols, dependencies into a queryable graph | new `memory/graph.py` (start: import/dependency edges in Postgres; later: dedicated graph) | "Architecture" view: dependency map | P0 | XL |
| 2.3 | **`.aicompanyignore`** — exclude paths from ingestion (mirror `.blitzyignore`) | `tools/ingest.py` | documented config file | P1 | S |
| 2.4 | **Codebase Q&A (Devin Search)** — ask questions, get **cited** answers from the graph/RAG | new `agents/codebase_qa.py`; `POST /projects/{id}/ask` | Chat panel with file citations (clickable) | P1 | L |
| 2.5 | **Auto-Wiki (Devin Wiki)** — generate + maintain a repo wiki (overview, modules, architecture) | extend `agents/documentation.py` to run on ingested repos | "Knowledge Base" tab (see Theme 5) | P1 | L |
| 2.6 | **Brownfield engineering** — engineers read existing code via `fs_read` + graph before editing | `agents/engineers.py`: inject relevant files/graph context into prompts | "Files changed" diff against existing repo | P0 | L |

---

## Theme 3 — Async batch runs & job control (P1)

Competitors treat a run as a long, cancellable, notifiable **job**. Ours runs
inline as a background task with no job controls.

| # | Feature | Maps to | Design element | Pri | Effort |
|---|---|---|---|---|---|
| 3.1 | **First-class Job/Run model** — status, started/finished, cancellable, resumable | new `jobs` table; `orchestration/runner.py` returns a job handle | Jobs list with status pills | P1 | M |
| 3.2 | **Cancel a run** (Blitzy notably *can't* — a win for us) | cooperative cancel flag checked between graph nodes | "Cancel run" button | P1 | M |
| 3.3 | **Notifications on completion** — email/Slack/webhook when a job finishes | new `tools/notify.py`; config `NOTIFY_WEBHOOK` | toast + optional Slack/email | P1 | M |
| 3.4 | **Parallel projects** — already supported per-process; surface concurrent runs cleanly | `api/main.py` (already async tasks) | multi-run dashboard, per-run feed filter | P1 | M |
| 3.5 | **Parallel agents within a run** — fan out independent tasks to engineers concurrently | `orchestration/graph.py` engineering node → `asyncio.gather` per task | "Agents" tab showing concurrent agent status (Devin pattern) | P2 | L |

---

## Theme 4 — Progress dashboard & observability (P1)

Blitzy's "Progress Dashboard (real-time activity, confidence, bottlenecks)" and
Devin's "Agents tab (child sessions, todos, PRs) + inline previews" are the bar.
We have a live feed + metrics bar — extend toward a richer run view.

| # | Feature | Maps to | Design element | Pri | Effort |
|---|---|---|---|---|---|
| 4.1 | **Per-run timeline view** — phases (research→plan→build→QA→docs→PR) with live status | `components/ProjectDetail.tsx`; derive from events | horizontal stepper with active/done/failed states | P1 | M |
| 4.2 | **Agent activity panel** — which agent is doing what *now*, with confidence | feed events already carry agent; add `confidence` to emits | per-agent cards, live "working…" state | P1 | M |
| 4.3 | **Inline artifact preview** — view generated files/diffs in the UI (Devin inline previews) | serve artifacts via `GET /projects/{id}/artifacts/{name}` | code viewer with syntax highlight + diff toggle | P1 | M |
| 4.4 | **Cost & token panel per run** — already metered; surface live | `observability/metrics.py` (have); stream cost events | live cost meter on the run page | P2 | S |
| 4.5 | **Bottleneck/failure surfacing** — highlight revisions, QA failures, DLQ messages | events + `queue` DLQ | red badges + "why it failed" expander | P2 | M |

---

## Theme 5 — Workspace / Knowledge-Base split (P1)

Blitzy toggles **Workspace ↔ Knowledge Base**; Devin has Wiki/Search. Restructure
the dashboard into two modes.

| # | Feature | Maps to | Design element | Pri | Effort |
|---|---|---|---|---|---|
| 5.1 | **Two-mode nav** — "Workspace" (run projects) vs "Knowledge Base" (explore the codebase/wiki/Q&A) | `frontend/app` → add `/knowledge` route + top toggle | header toggle, persisted | P1 | M |
| 5.2 | **Knowledge Base home** — wiki, search, architecture map for the connected repo | depends on Theme 2 | docs browser + search bar + dependency view | P1 | L |
| 5.3 | **Editable Technical Spec** — generate a spec doc, let the user edit & approve; persist | new `specs` artifact type; `agents/research.py`/`ceo.py` → spec | rich doc editor, "Edit & Approve" (Blitzy's exact UX) | P1 | L |
| 5.4 | **Spec auto-update on repo change** — re-gen spec when the connected repo updates | webhook + `tools/ingest.py` re-run | "spec updated" indicator | P2 | M |

---

## Theme 6 — Design-aware & richer inputs (P2)

| # | Feature | Maps to | Design element | Pri | Effort |
|---|---|---|---|---|---|
| 6.1 | **Figma frame attachment** — attach a design to a frontend task (Blitzy parity) | Frontend engineer prompt accepts image/figma URL; multimodal model | image drop-zone on the intake/plan | P2 | L |
| 6.2 | **File/spec attachments** — attach existing docs/specs to ground the build | `CreateProjectRequest` += attachments; store as artifacts | attachment list on intake | P2 | M |
| 6.3 | **Prompt templates library** — reusable starting prompts (Blitzy ships templates) | static templates + saved user templates | template picker on intake | P2 | S |

---

## Theme 7 — Integrations & SDLC (P1)

Blitzy integrates with GitHub/GitLab + SDLC tools. We open PRs already; broaden.

| # | Feature | Maps to | Design element | Pri | Effort |
|---|---|---|---|---|---|
| 7.1 | **Real GitHub App auth** (not just gh CLI) — per-project repo connection | extend `tools/github.py`; OAuth/GitHub App | "Connect GitHub" settings | P1 | L |
| 7.2 | **Issue/ticket intake** — create a project from a Jira/Linear/GitHub issue | new `tools/issues.py`; webhook | "Import from issue" | P2 | M |
| 7.3 | **PR review loop** — agents respond to PR review comments with revisions | webhook on PR comment → revision run | PR thread mirrored in UI | P2 | L |
| 7.4 | **CI status awareness** — read CI results on the opened PR, auto-fix failures | poll checks API; feed into QA/revision | CI badge + auto-fix toggle | P2 | L |

---

## Theme 8 — Enterprise parity (P2, but sales-critical)

The "Roadmap" items from the capabilities brief — needed to compete for the
buyers Blitzy targets.

| # | Feature | Maps to | Pri | Effort |
|---|---|---|---|---|
| 8.1 | **SSO (SAML/OIDC)** | `api/security.py` → add OIDC provider | P2 | L |
| 8.2 | **RBAC + multi-tenant** | new `users`, `orgs`, `memberships`; scope queries | P2 | XL |
| 8.3 | **Audit export** — export the event trail (compliance) | `repo.events` → CSV/JSON export endpoint | P2 | S |
| 8.4 | **Air-gapped mode + local models** | provider for local/Ollama; doc the offline path | P2 | M |
| 8.5 | **SOC 2 / ISO readiness** — controls, logging, retention policies | cross-cutting; mostly process | P2 | XL |

---

## Suggested build order (the "get closer to Blitzy" path)

1. **Sprint 1 (P0 quick wins):** 1.3 structured WHY/WHAT/HOW intake → 1.1 + 1.2
   plan-approval gate with editable tasks. *Immediately matches Blitzy's AAP and
   Devin's Interactive Planning — high perceived value, low effort.*
2. **Sprint 2 (P0 moat):** 2.1 repo ingestion → 2.6 brownfield engineering →
   2.4 codebase Q&A. *Closes the single biggest gap: working on existing code.*
3. **Sprint 3 (P1 experience):** 4.1 timeline + 4.3 inline artifact preview +
   5.1 Workspace/Knowledge-Base toggle. *Makes the product feel enterprise-grade.*
4. **Sprint 4 (P1 knowledge):** 2.5 auto-Wiki + 5.3 editable Technical Spec +
   2.2 knowledge graph. *Devin-Wiki / Blitzy-Spec parity.*
5. **Sprint 5 (P1 ops):** 3.1–3.3 jobs/cancel/notify + 7.1 GitHub App.
6. **Later (P2):** parallel agents, Figma, integrations, enterprise parity.

## Where we already lead (keep as differentiators)

- **Granular mid-pipeline human approval** (vs Blitzy's end-of-run ~20% handoff).
- **Least-privilege per-agent tool scopes + full audit trail.**
- **Self-hosted, owned, provider-agnostic** — no per-seat fees, runs in your boundary.
- **Cancellable runs** (3.2) — Blitzy explicitly cannot cancel a submitted job.
- **Explicit role-based org** (CEO + named engineers) vs an opaque agent swarm.

> **Honest framing:** Themes 1, 4, 5 are mostly product/UX polish on top of what we
> already have — fast to ship. Theme 2 (codebase ingestion + knowledge graph) is the
> real engineering investment and the true differentiator vs. our current greenfield
> system; budget the most time there.
