"""Generate the AI Company OS technical design document (PDF) with ReportLab.

Produces docs/AI-Company-OS.pdf — a detailed multi-section document covering
Requirements, Architecture, a per-component API reference, component
interactions, an end-to-end flow walkthrough, and Usage. Content mirrors the
delivered system (all five build stages). Run:  python docs/generate_pdf.py
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Frame,
    HRFlowable,
    KeepTogether,
    ListFlowable,
    ListItem,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

OUT = Path(__file__).resolve().parent / "AI-Company-OS.pdf"

# ---------------------------------------------------------------- palette ----
INK = colors.HexColor("#0b0f17")
ACCENT = colors.HexColor("#4f8cff")
ACCENT2 = colors.HexColor("#7c5cff")
MUTED = colors.HexColor("#5b6b80")
PANEL = colors.HexColor("#f3f6fb")
PANEL2 = colors.HexColor("#e9eff8")
BORDER = colors.HexColor("#d4deeb")
CODEBG = colors.HexColor("#0f1722")
CODEFG = colors.HexColor("#d6e2f2")
GREEN = colors.HexColor("#1f9d57")
SIG = colors.HexColor("#1d2b3a")

ss = getSampleStyleSheet()


def style(name, **kw):
    kw.setdefault("parent", ss["Normal"])
    return ParagraphStyle(name, **kw)


BODY = style("Body", fontName="Helvetica", fontSize=10, leading=14.5,
             textColor=INK, spaceAfter=7, alignment=TA_LEFT)
H1 = style("H1", fontName="Helvetica-Bold", fontSize=19, leading=23,
           textColor=INK, spaceBefore=4, spaceAfter=8)
H2 = style("H2", fontName="Helvetica-Bold", fontSize=13.5, leading=17,
           textColor=ACCENT2, spaceBefore=13, spaceAfter=5)
H3 = style("H3", fontName="Helvetica-Bold", fontSize=11, leading=14,
           textColor=INK, spaceBefore=9, spaceAfter=3)
BULLET = style("Bullet", parent=BODY, leftIndent=6, spaceAfter=2.5)
CODE = style("Code", fontName="Courier", fontSize=8.1, leading=11,
             textColor=CODEFG, backColor=CODEBG, leftIndent=8, rightIndent=8,
             spaceBefore=4, spaceAfter=9, borderPadding=(8, 8, 8, 8))
# Signature text is white-on-dark; the dark background is provided by the
# enclosing single-cell Table (see apiblock), not by the Paragraph — a Paragraph
# backColor clips the first line's ascenders with tight leading.
SIGSTYLE = style("Sig", fontName="Courier-Bold", fontSize=8.6, leading=12.5,
                 textColor=colors.white)
CAPTION = style("Caption", parent=BODY, fontSize=8.5, textColor=MUTED,
                spaceBefore=2, spaceAfter=12, alignment=TA_CENTER)
TH = style("TH", fontName="Helvetica-Bold", fontSize=8.6, leading=11,
           textColor=colors.white)
TD = style("TD", fontName="Helvetica", fontSize=8.6, leading=11.5, textColor=INK)
TDB = style("TDB", fontName="Helvetica-Bold", fontSize=8.6, leading=11.5, textColor=INK)
TC = style("TC", fontName="Courier", fontSize=8.2, leading=11.5, textColor=INK)
NOTE = style("Note", parent=BODY, fontSize=9, textColor=MUTED, leftIndent=8,
             borderColor=BORDER, borderWidth=0, spaceBefore=2, spaceAfter=8)

story: list = []


def p(text, st=BODY):
    story.append(Paragraph(text, st))


def h1(text):
    story.append(Paragraph(text, H1))
    story.append(HRFlowable(width="100%", thickness=1.2, color=ACCENT,
                            spaceBefore=2, spaceAfter=9))


def h2(text):
    # Reserve space so a heading never strands at the bottom of a page (which
    # made headings appear "half visible"); pushes to the next page if needed.
    story.append(CondPageBreak(2.6 * cm))
    story.append(Paragraph(text, H2))


def h3(text):
    story.append(CondPageBreak(2.0 * cm))
    story.append(Paragraph(text, H3))


def bullets(items):
    flow = [ListItem(Paragraph(t, BULLET), leftIndent=14, value="•") for t in items]
    story.append(ListFlowable(flow, bulletType="bullet", start="•",
                              bulletColor=ACCENT, leftIndent=10))
    story.append(Spacer(1, 5))


def numbered(items):
    flow = [ListItem(Paragraph(t, BULLET), leftIndent=16) for t in items]
    story.append(ListFlowable(flow, bulletType="1", bulletColor=ACCENT2,
                              bulletFontName="Helvetica-Bold", leftIndent=12))
    story.append(Spacer(1, 5))


def _esc(text):
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("\n", "<br/>").replace(" ", "&nbsp;"))


def code(text):
    story.append(Paragraph(_esc(text), CODE))


def caption(text):
    p(text, CAPTION)


def spacer(h=8):
    story.append(Spacer(1, h))


def table(headers, rows, col_widths, mono_cols=()):
    data = [[Paragraph(h, TH) for h in headers]]
    for r in rows:
        cells = []
        for i, c in enumerate(r):
            st = TC if i in mono_cols else (TDB if i == 0 else TD)
            cells.append(Paragraph(c, st))
        data.append(cells)
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT2),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PANEL]),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
    ]))
    story.append(t)
    story.append(Spacer(1, 9))


def _bar(para, bg, pad_top=7, pad_bottom=7, width=15.0 * cm):
    """A single-cell table that paints `bg` behind `para` without clipping text."""
    t = Table([[para]], colWidths=[width])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), pad_top),
        ("BOTTOMPADDING", (0, 0), (-1, -1), pad_bottom),
    ]))
    return t


def apiblock(signature, desc, params=None, returns=None, interacts=None, raises=None):
    """A component-API definition: monospace signature bar + description fields.

    Both the signature bar and the body panel are single-cell tables so their
    backgrounds never clip the enclosed text (a Paragraph backColor does)."""
    APIBODY = style("ApiBody", parent=BODY, fontSize=9, leading=13, spaceAfter=4)
    parts = [Spacer(1, 6), _bar(Paragraph(_esc(signature), SIGSTYLE), SIG,
                                pad_top=7, pad_bottom=7)]
    body = [f"<b>Purpose.</b> {desc}"]
    if params:
        rows = "".join(f"<br/>&nbsp;&nbsp;<font face='Courier'>{k}</font> — {v}"
                       for k, v in params)
        body.append(f"<b>Parameters.</b>{rows}")
    if returns:
        body.append(f"<b>Returns.</b> {returns}")
    if raises:
        body.append(f"<b>Raises.</b> {raises}")
    if interacts:
        body.append(f"<b>Interacts with.</b> {interacts}")
    inner = []
    for i, b in enumerate(body):
        st = APIBODY if i < len(body) - 1 else style("ApiBodyLast", parent=APIBODY,
                                                      spaceAfter=0)
        inner.append(Paragraph(b, st))
    parts.append(_bar(inner, PANEL, pad_top=6, pad_bottom=6))
    parts.append(Spacer(1, 8))
    story.append(KeepTogether(parts))


# =====================================================================  COVER
def cover():
    story.append(Spacer(1, 5 * cm))
    story.append(Paragraph("AI Company OS", style(
        "CoverT", fontName="Helvetica-Bold", fontSize=40, leading=46,
        textColor=INK, alignment=TA_CENTER)))
    story.append(Paragraph("Autonomous Multi-Agent Software Delivery Platform", style(
        "CoverS", fontName="Helvetica", fontSize=14, leading=20,
        textColor=ACCENT2, alignment=TA_CENTER, spaceBefore=10)))
    story.append(Spacer(1, 0.6 * cm))
    story.append(HRFlowable(width="40%", thickness=2, color=ACCENT,
                            hAlign="CENTER", spaceBefore=6, spaceAfter=18))
    story.append(Paragraph(
        "Requirements &middot; Architecture &middot; Component &amp; API Reference"
        "<br/>Interactions &middot; End-to-End Flow &middot; Usage",
        style("CoverD", fontName="Helvetica", fontSize=12, leading=18,
              textColor=MUTED, alignment=TA_CENTER)))
    story.append(Spacer(1, 4 * cm))
    story.append(Paragraph(
        "Detailed Technical Design Document &nbsp;|&nbsp; Version 0.3 &nbsp;|&nbsp; May 2026",
        style("CoverF", fontName="Helvetica-Oblique", fontSize=9.5,
              textColor=MUTED, alignment=TA_CENTER)))
    story.append(PageBreak())


# =============================================================  TABLE OF CONTENTS
def toc():
    h1("Contents")
    rows = [
        ["1", "Project Overview & Requirements", "Goals, agent roster, FR/NFR"],
        ["2", "Architecture", "Components, diagrams, decisions"],
        ["3", "Component & API Reference", "Every module: signatures, params, returns"],
        ["4", "Component Interactions", "How modules call one another"],
        ["5", "End-to-End Flow", "A requirement's full journey, step by step"],
        ["6", "HTTP & WebSocket API", "Endpoints, payloads, examples"],
        ["7", "Usage & Operations", "Run, configure, deploy, test"],
        ["8", "Security, Testing & Extensibility", "Threat model, test strategy, how to "
         "extend"],
        ["", "Appendix A", "Glossary of terms"],
    ]
    table(["#", "Section", "What it covers"], rows,
          [1.2 * cm, 6.3 * cm, 7.0 * cm])
    p("This document describes the system as built — all five delivery stages are "
      "complete. Code paths referenced are under <font face='Courier'>backend/ai_company/</font> "
      "unless noted.", NOTE)
    story.append(PageBreak())


# ===============================================================  1. OVERVIEW
def section_requirements():
    h1("1. Project Overview &amp; Requirements")
    p("The <b>AI Company OS</b> is a multi-agent operating system in which specialized "
      "AI agents collaborate to run a software organization. A business requirement is "
      "taken from intake, through research, planning, implementation, quality assurance, "
      "documentation, and a GitHub pull request, to an executive report — autonomously, "
      "with optional human oversight at the approval gate.")

    h2("1.1 Goals")
    bullets([
        "Operate an AI-driven software company where role-specialized agents collaborate "
        "to deliver working software.",
        "Automate the full delivery loop: requirement &rarr; task breakdown &rarr; "
        "implementation &rarr; testing &rarr; pull request &rarr; executive report.",
        "Accumulate organizational knowledge across projects via long-term memory (RAG).",
        "Remain observable and controllable: structured logs, cost metering, an audit "
        "trail, and human-in-the-loop approval.",
    ])

    h2("1.2 The Agent Roster")
    table(
        ["Agent", "Responsibility", "Tool scopes"],
        [
            ["CEO", "Plans projects into tasks, routes work, runs the approve/reject "
                    "gate, writes the executive report.", "fs.read"],
            ["Research", "Investigates the requirement first; findings ground the plan "
                         "and are stored in long-term memory.", "fs.read"],
            ["Engineers", "Frontend, Backend, Database, DevOps, AI specialists generate "
                          "and revise production code.", "fs.read, fs.write"],
            ["QA", "Runs the generated test suite; produces a pass/fail report.",
             "fs.read, test.run"],
            ["Documentation", "Generates README, API reference, changelog from "
                              "artifacts.", "fs.read, fs.write"],
            ["DevOps", "Branches, commits, and opens the GitHub pull request.",
             "fs.read, fs.write, github.pr"],
        ],
        [2.7 * cm, 8.3 * cm, 3.5 * cm],
    )

    h2("1.3 Functional Requirements")
    table(
        ["ID", "Requirement"],
        [
            ["FR-1", "Accept a free-text requirement and start an autonomous project run."],
            ["FR-2", "Decompose the requirement into owner-tagged tasks (the CEO plan)."],
            ["FR-3", "Route each task to the specialized engineer matching its owner."],
            ["FR-4", "Execute the generated test suite and gate delivery on the result."],
            ["FR-5", "Loop QA failures back to engineering for bounded revisions."],
            ["FR-6", "Produce documentation and open a (real or simulated) pull request."],
            ["FR-7", "Stream every agent action to a live activity feed."],
            ["FR-8", "Optionally pause for human approve/reject before shipping."],
            ["FR-9", "Persist all project state, artifacts, and events; expose metrics."],
        ],
        [1.6 * cm, 12.9 * cm],
    )

    h2("1.4 Non-Functional Requirements")
    table(
        ["Quality", "Approach"],
        [
            ["Portability", "Runs with zero external services for dev/CI (SQLite, "
                            "in-memory vectors, mock LLM); scales to Postgres/Redis/"
                            "OpenAI with no code change."],
            ["Reliability", "At-least-once agent messaging with retries and a "
                            "dead-letter queue; bounded revision loop; approval timeout."],
            ["Security", "Least-privilege per-agent tool scopes; workspace sandboxing; "
                         "optional API-key authentication."],
            ["Observability", "Structured logging, persisted activity feed, token/cost "
                              "metering, aggregate metrics endpoint."],
            ["Maintainability", "Provider-abstracted LLM, repository pattern, typed "
                                "state, Alembic migrations, CI on every change."],
            ["Extensibility", "New agents/tools plug into the registry and graph without "
                              "touching existing agents."],
        ],
        [3.4 * cm, 11.1 * cm],
    )
    story.append(PageBreak())


# ===========================================================  2. ARCHITECTURE
def section_architecture():
    h1("2. Architecture")
    p("The system is a Python backend (FastAPI + an agent-orchestration graph) with a "
      "TypeScript / Next.js dashboard. Agents depend only on abstractions — the LLM "
      "provider, the persistence repository, the tool gateway, and the message bus — so "
      "each can be swapped between a dev and a production implementation by configuration.")

    h2("2.1 Layered View")
    table(
        ["Layer", "Technology", "Module / Role"],
        [
            ["Frontend", "Next.js, React, TypeScript", "frontend/ — dashboard: intake, "
             "feed, detail, approvals, metrics."],
            ["API", "FastAPI, WebSockets", "api/ — REST + live feed; auth; approval; "
             "metrics."],
            ["Orchestration", "LangGraph (+ stdlib fallback)", "orchestration/ — agent "
             "graph, review gate, revision loop."],
            ["Agents", "Provider-abstracted LLM", "agents/ — CEO, Research, Engineers, "
             "QA, Docs."],
            ["Tools / MCP", "Registry + gateway, MCP", "tools/, mcp/ — scoped fs / test / "
             "GitHub tools."],
            ["Messaging", "Redis Streams (+ in-memory)", "queue/ — durable A2A bus, "
             "retries, DLQ."],
            ["Memory", "Postgres + pgvector, Redis", "memory/ — structured state + RAG."],
            ["Platform", "Docker, GitHub Actions", "migrations/, .github/ — containers, "
             "CI/CD."],
        ],
        [2.7 * cm, 4.3 * cm, 7.5 * cm],
    )

    h2("2.2 System Diagram")
    code(
        "                         +-------------------------+\n"
        "  Requirement  ───────▶  |        CEO AGENT        |  ◀── approve / reject\n"
        "   (dashboard/API)       |  plan · route · report  |      (human gate)\n"
        "                         +-----------+-------------+\n"
        "                                     | tasks\n"
        "        +-------------+--------------+--------------+-------------+\n"
        "        v             v                             v             v\n"
        "   +---------+  +-----------+                  +---------+   +---------+\n"
        "   | RESEARCH|  | ENGINEERS |                  |   QA    |   |  DOCS   |\n"
        "   |  (RAG)  |  | FE BE DB  |                  | pytest  |   | README  |\n"
        "   +----+----+  | DevOps AI |                  +----+----+   +----+----+\n"
        "        |       +-----+-----+                       |             |\n"
        "        |             | fs.write       test.run     |  github.pr  |\n"
        "        v             v                             v             v\n"
        "   +-----------------------------------------------------------------+\n"
        "   |     TOOL GATEWAY  (per-agent permission scopes, MCP server)     |\n"
        "   +-----------------------------+-----------------------------------+\n"
        "                                 v\n"
        "   +-----------------------------------------------------------------+\n"
        "   |  MEMORY: Postgres + pgvector (RAG)  ·  Redis (A2A bus, cache)    |\n"
        "   +-----------------------------------------------------------------+\n"
        "   Observability: structured logs · token/cost metering · audit feed"
    )
    caption("Figure 1 — Component and data-flow overview.")

    h2("2.3 Orchestration Graph")
    p("Each agent is a node; the CEO review gate is a conditional edge. On rejection the "
      "work returns to engineering for a bounded revision; once the retry budget is "
      "exhausted the run ends with an honest failure report. The same graph runs under "
      "LangGraph when installed, or a built-in async runner otherwise.")
    code(
        "START → research → ceo_plan → engineering → qa → ceo_review\n"
        "                                   ▲                 │\n"
        "                                   └──── reject ─────┤ (≤ MAX_REVISIONS)\n"
        "                                                     │ approve\n"
        "                                                     ▼\n"
        "                               docs → create_pr → ceo_report → END"
    )
    caption("Figure 2 — The delivery pipeline as a state graph (orchestration/graph.py).")

    h2("2.4 Key Architectural Decisions")
    bullets([
        "<b>Abstraction at every boundary.</b> LLM provider, persistence, tools, and the "
        "message bus each have a production and a zero-dependency dev implementation "
        "behind one interface.",
        "<b>Graceful degradation.</b> Missing services never crash the app; it falls back "
        "to SQLite, in-memory vectors, an in-process bus, and a deterministic mock LLM.",
        "<b>Least privilege.</b> Agents reach tools only through a gateway that enforces "
        "per-role scopes and audits every call.",
        "<b>Serializable state.</b> The pipeline state is a plain typed dict, so it runs "
        "identically under LangGraph and the built-in runner; live services travel "
        "separately in a RunContext.",
    ])

    h2("2.5 Technology Choices &amp; Rationale")
    table(
        ["Choice", "Why this, over the alternatives"],
        [
            ["LangGraph", "First-class stateful graphs with conditional edges fit the "
                          "review-gate + revision loop; a built-in runner mirrors it so "
                          "the dependency is optional."],
            ["FastAPI", "Async-native (matches the LLM/IO-bound workload), typed request/"
                        "response models, and first-class WebSocket support for the feed."],
            ["pgvector", "Keeps relational state and vector memory in one Postgres "
                         "instance — fewer moving parts than a separate vector DB at this "
                         "scale, with a clean migration path if scale demands one."],
            ["Redis Streams", "Durable, ordered, consumer-group semantics for at-least-"
                              "once A2A delivery without standing up a heavier broker."],
            ["Next.js", "Server-and-client React with a simple deploy story; the dashboard "
                        "is mostly a live view over the WebSocket feed + REST."],
            ["Pydantic settings", "One typed, validated, env-driven config object — no "
                                  "scattered os.environ reads."],
        ],
        [3.4 * cm, 11.1 * cm],
    )

    h2("2.6 Deployment Topology")
    p("In production, four containers run behind a reverse proxy. The backend applies "
      "migrations on start, then serves REST + WebSocket; the dashboard is a separate "
      "origin pointed at the backend by environment variables.")
    code(
        "                         +------------------+\n"
        "        Browser  ───────▶ |  Next.js (3000)  |  dashboard (static + live feed)\n"
        "           │             +---------+--------+\n"
        "           │  REST + WS            | NEXT_PUBLIC_API_BASE / _WS_URL / _API_KEY\n"
        "           ▼                       ▼\n"
        "   +-----------------------------------------------+\n"
        "   |        FastAPI backend (8000)                 |  alembic upgrade head → uvicorn\n"
        "   |  api · orchestration · agents · tools         |\n"
        "   +------+-------------------+--------------------+\n"
        "          | asyncpg           | redis://\n"
        "          ▼                   ▼\n"
        "   +--------------+    +--------------+\n"
        "   | Postgres+    |    |   Redis      |   A2A bus · cache\n"
        "   | pgvector     |    +--------------+\n"
        "   +--------------+\n"
        "   CI/CD: GitHub Actions build/test → image registry → deploy"
    )
    caption("Figure 3 — Production container topology (docker-compose / cloud).")
    story.append(PageBreak())


# ==================================================  3. COMPONENT & API REFERENCE
def section_api_reference():
    h1("3. Component &amp; API Reference")
    p("This section documents each module's public surface — the types and methods other "
      "components depend on — with parameters, return values, and collaborators. Internal "
      "helpers (prefixed <font face='Courier'>_</font>) are omitted unless they define a "
      "contract a backend must implement.")

    # ---- config
    h2("3.1 Configuration — config.py")
    p("A single <font face='Courier'>Settings</font> object (pydantic-settings) is the one "
      "source of truth; every component reads it via the cached accessor.")
    apiblock(
        "get_settings() -> Settings",
        "Return the process-wide, lru-cached Settings loaded from environment / .env.",
        returns="A <font face='Courier'>Settings</font> instance.",
        interacts="Read by the LLM factory, DB engine, bus factory, security, and graph.",
    )
    apiblock(
        "Settings.resolved_provider() -> str",
        "Decide the effective LLM provider, auto-promoting to a real one when a key is "
        "present but the provider is left as 'mock'.",
        returns="'openai', 'anthropic', or 'mock'.",
    )
    apiblock(
        "Settings.a2a_backend() -> str",
        "Choose the message-bus backend from configuration.",
        returns="'redis' when REDIS_URL is set, else 'memory'.",
    )

    # ---- llm
    h2("3.2 LLM Abstraction — llm/")
    p("All agents talk to one interface and receive a result carrying text plus token "
      "usage, so cost is metered uniformly. Providers are constructed by a factory.")
    apiblock(
        "get_llm() -> LLMProvider",
        "Build the configured provider (OpenAI / Anthropic / mock), degrading to the "
        "deterministic mock on any init failure.",
        returns="A ready <font face='Courier'>LLMProvider</font>.",
        interacts="get_settings(); instantiated once per run by the runner.",
    )
    apiblock(
        "async LLMProvider.complete(system: str, user: str) -> LLMResult",
        "Produce a completion for a system + user prompt. Real providers retry with "
        "exponential backoff.",
        params=[("system", "role / instruction prompt identifying the agent"),
                ("user", "the task-specific content")],
        returns="<font face='Courier'>LLMResult(text, model, input_tokens, output_tokens)</font>.",
        interacts="Called via Agent.complete(), which records cost.",
    )
    apiblock(
        "LLMResult.json(default: dict | None = None) -> dict",
        "Best-effort extraction of a JSON object from the model's text (tolerant of "
        "surrounding prose).",
        returns="Parsed dict, or <font face='Courier'>default</font> on failure.",
    )

    # ---- memory
    h2("3.3 Persistence &amp; Memory — memory/")
    p("Structured state lives in relational tables behind a Repository; long-term "
      "semantic memory lives in a vector store. Agents never touch SQLAlchemy directly.")
    apiblock(
        "async init_db() -> None  ·  get_session() -> AsyncSession",
        "Create the engine/tables (dev convenience; Alembic is authoritative in prod) and "
        "yield a transactional async session that commits on success, rolls back on error.",
        interacts="Repository is constructed around a session; used by API and runner.",
    )
    apiblock(
        "Repository(session)",
        "The single read/write path for structured state.",
        params=[
            ("create_project(requirement) -> Project", "start a new run row"),
            ("get_project(id) / list_projects(limit=100)", "fetch one / many"),
            ("update_project(project, **fields)", "patch status, decision, pr_url, …"),
            ("add_tasks(project, tasks)", "persist the CEO's plan"),
            ("save_artifacts(project, files, revision)", "store source / docs files"),
            ("log_event(project, agent, message)", "append one activity-feed row"),
            ("events(project_id) -> list[Event]", "ordered feed for a project"),
            ("metrics() -> dict", "counts, status breakdown, total cost"),
        ],
        interacts="RunContext.emit() calls log_event; agents call save_artifacts.",
    )
    apiblock(
        "VectorStore.add(text, metadata) / search(query, k=4)  ·  embed(text)",
        "Long-term RAG memory. pgvector in prod; an in-process cosine index in dev. "
        "embed() uses OpenAI embeddings when available, else a deterministic hash embed.",
        returns="search() returns ranked [{text, metadata, score}].",
        interacts="Agent.remember()/recall() wrap these; used by Research, CEO, QA.",
    )

    h3("Relational schema (memory/models.py)")
    p("A Project owns its Tasks, Artifacts, and Events (cascade delete). The Event stream "
      "is the company activity feed; Artifacts hold both source and generated docs.")
    table(
        ["Table", "Columns", "Notes"],
        [
            ["projects", "id, requirement, title, status, decision, revision, pr_url, "
                         "final_report, cost_usd, created_at", "One row per run; status "
             "moves planning &rarr; in_progress &rarr; awaiting_approval &rarr; "
             "completed / failed."],
            ["tasks", "id, project_id&#8594;, title, owner, status", "owner drives "
             "engineer routing."],
            ["artifacts", "id, project_id&#8594;, filename, content, revision", "Source "
             "and docs/* files, versioned by revision."],
            ["events", "id, project_id&#8594;, agent, message, created_at", "Append-only "
             "activity feed; indexed by project."],
        ],
        [2.2 * cm, 7.3 * cm, 5.0 * cm],
        mono_cols=(1,),
    )

    # ---- agents
    h2("3.4 Agents — agents/")
    apiblock(
        "Agent(ctx: RunContext)   [abstract base]",
        "Common agent capabilities: metered LLM access, feed emission, and RAG memory.",
        params=[
            ("async run(state) -> dict", "do the agent's work; return state updates"),
            ("async complete(system, user) -> str", "LLM call + automatic cost metering"),
            ("async complete_json(system, user, default) -> dict", "parsed JSON variant"),
            ("async emit(message)", "log + persist + broadcast a feed event"),
            ("async recall(query, k=4) -> str", "pull relevant long-term memory (RAG)"),
            ("async remember(text, metadata)", "write to long-term memory"),
        ],
        interacts="Holds a RunContext (LLM, repo, cost, tools, emit).",
    )
    apiblock(
        "CEOAgent.plan / review / report(state) -> dict",
        "plan(): break requirement into owner-tagged tasks + title; persist them. "
        "review(): turn the QA result into approve/reject (+ notes). report(): write the "
        "executive summary with files, docs, QA, PR, and cost.",
        returns="dict updates merged into pipeline state "
                "(title/tasks, decision/review_notes, final_report).",
        interacts="recall() for prior context; Repository for tasks/status; the review "
                  "gate optionally defers to the ApprovalRegistry.",
    )
    apiblock(
        "EngineerAgent.run(state) -> dict   (Frontend/Backend/Database/DevOps/AI)",
        "Generate or revise code for the tasks routed to this engineer's domain; write "
        "each file through the tool gateway (fs.write); persist artifacts.",
        returns="{artifacts, revision}.",
        interacts="ctx.tools.call(role, 'fs_write', …); recall() for conventions; uses "
                  "state['research'] to ground implementation.",
    )
    apiblock(
        "engineers_for_tasks(tasks) -> list[type[EngineerAgent]]",
        "Routing: pick the distinct engineer classes the plan needs (by task owner), "
        "excluding non-engineering owners; default to Backend.",
        returns="Ordered, de-duplicated list of engineer classes.",
        interacts="Called by the 'engineering' graph node.",
    )
    apiblock(
        "ResearchAgent.run(state) -> dict  ·  DocumentationAgent.run(state) -> dict",
        "Research: produce a findings brief (approach, edge cases, risks) and store it in "
        "RAG memory. Documentation: generate README/API/CHANGELOG and persist them under "
        "docs/ as artifacts.",
        returns="{research} and {docs} respectively.",
    )

    # ---- orchestration
    h2("3.5 Orchestration — orchestration/")
    apiblock(
        "async run_project(requirement, emit=_noop, on_start=None) -> dict",
        "Top-level entry: open a session, create the Project, build the RunContext (LLM, "
        "cost tracker, tool gateway, workspace), and drive the graph to completion.",
        params=[("requirement", "the free-text ask"),
                ("emit", "async (agent, message) sink for the live feed"),
                ("on_start", "async callback receiving the new project id immediately")],
        returns="Summary dict: project_id, title, qa_passed, revision, pr_url, docs, "
                "final_report, cost.",
        interacts="Called by the API and CLI; invokes execute() on the graph.",
    )
    apiblock(
        "async execute(ctx: RunContext, state: PipelineState) -> PipelineState",
        "Run the agent graph: LangGraph StateGraph when installed, else an equivalent "
        "built-in async runner with the same nodes and routing.",
        returns="The final pipeline state.",
    )
    apiblock(
        "RunContext  (dataclass)",
        "The live services one project run needs; passed to every agent.",
        params=[("session, repo, project", "persistence handles"),
                ("llm, cost", "provider + CostTracker"),
                ("workspace, max_revisions", "filesystem + retry budget"),
                ("tools: ToolGateway", "permission-scoped tool access"),
                ("async emit(agent, message)", "persist + broadcast a feed event")],
    )
    apiblock(
        "ApprovalRegistry.request / resolve / is_pending",
        "Human-in-the-loop gate. request() blocks a run until a decision or timeout; "
        "resolve() releases it with a human decision; is_pending() reports waiting state.",
        params=[("async request(project_id, *, timeout, fallback) -> Decision",
                 "await human input"),
                ("resolve(project_id, decision, notes='') -> bool",
                 "False if none waiting"),
                ("is_pending(project_id) -> bool", "")],
        interacts="ceo_review node calls request(); the decision endpoint calls resolve().",
    )

    # ---- tools
    h2("3.6 Tools, Permissions &amp; MCP — tools/, mcp/")
    apiblock(
        "async ToolGateway.call(role: str, name: str, args: dict) -> Any",
        "The single entry point for tool use: look up the tool, enforce the caller's "
        "permission scope, audit the call onto the feed, then run the handler.",
        params=[("role", "calling agent role, e.g. 'dev', 'qa', 'devops'"),
                ("name", "tool name: fs_read, fs_write, run_tests, github_pr"),
                ("args", "tool arguments (workspace-relative paths, etc.)")],
        returns="The tool's result dict.",
        raises="PermissionError (out of scope); KeyError (unknown tool).",
        interacts="permissions.check(); audit emitter; builtins handlers.",
    )
    apiblock(
        "permissions.is_allowed(role, scope) -> bool  ·  check(role, scope)",
        "Least-privilege policy. ROLE_SCOPES maps each role to a scope set; unknown roles "
        "get nothing (deny by default).",
        raises="check() raises PermissionError when the scope is not granted.",
    )
    apiblock(
        "build_default_registry() -> ToolRegistry  ·  registry.list_for_role(role)",
        "Register the built-in tools (fs_read, fs_write, run_tests, github_pr); "
        "list_for_role filters to the tools a role may use — the same view the MCP server "
        "exposes.",
        interacts="mcp/server.py publishes this registry over the Model Context Protocol.",
    )

    # ---- queue
    h2("3.7 Agent-to-Agent Bus — queue/")
    apiblock(
        "get_bus() -> MessageBus",
        "Process-wide bus singleton: Redis Streams when configured, else the in-memory "
        "backend with identical semantics.",
    )
    apiblock(
        "async MessageBus.publish(stream, type, payload) -> str",
        "Append a message to a named stream.",
        returns="The new message id.",
    )
    apiblock(
        "async MessageBus.process(stream, group, consumer, handler, *, "
        "max_attempts=3, count=10, block_ms=1000) -> int",
        "Consume one batch: run handler per message, ack on success, requeue on failure "
        "until max_attempts, then dead-letter. Call in a loop to run a worker.",
        returns="Count of messages handled (acked + dead-lettered).",
        interacts="read_dlq(stream) inspects exhausted messages.",
    )

    # ---- api
    h2("3.8 API &amp; Security — api/")
    apiblock(
        "async require_api_key(request, x_api_key, authorization) -> None",
        "App-wide auth dependency. Open paths (/healthz, docs) skip; when API_KEY is set, "
        "require a matching X-API-Key or Bearer token (constant-time compare).",
        raises="HTTPException 401 on missing/invalid key.",
    )
    apiblock(
        "FeedHub.make_emitter(project_id=None)  ·  async broadcast(event)",
        "WebSocket fan-out for the live activity feed. make_emitter() yields the async "
        "(agent, message) sink passed into run_project; broadcast() pushes to all clients.",
        interacts="RunContext.emit() -> emitter -> hub.broadcast -> connected dashboards.",
    )

    h2("3.9 Observability — observability/")
    apiblock(
        "get_logger(name) -> logger  ·  configure_logging()",
        "Structured logging via structlog (JSON in prod when LOG_JSON=1, pretty console "
        "in dev), falling back to stdlib logging if structlog is absent.",
        interacts="Used by every module; configured once at API/CLI startup.",
    )
    apiblock(
        "CostTracker.record(model, in_tokens, out_tokens) -> float  ·  summary() -> dict",
        "Per-run token/cost meter. record() adds usage for a model and returns the "
        "incremental USD cost from a per-model price table; summary() totals it.",
        returns="record(): incremental cost; summary(): {calls, input_tokens, "
                "output_tokens, cost_usd}.",
        interacts="Agent.complete() calls record() after every LLM call; surfaced in the "
                  "executive report and /metrics.",
    )

    h2("3.10 Entry Point — cli.py")
    apiblock(
        "python -m ai_company.cli \"<requirement>\"",
        "Run one project from the command line with a console emitter that prints the "
        "live feed; honors the same configuration as the API.",
        returns="Process exit 0 on QA pass, non-zero otherwise.",
        interacts="Calls run_project(); useful for demos, scripting, and CI smoke tests.",
    )
    story.append(PageBreak())


# =============================================================  4. INTERACTIONS
def section_interactions():
    h1("4. Component Interactions")
    p("This section traces the call paths that connect the modules, so the reference "
      "above reads as a working system rather than a set of parts.")

    h2("4.1 Dependency Direction")
    p("Dependencies point inward toward abstractions. The API and CLI depend on the "
      "runner; the runner builds a RunContext and the graph; agents depend only on the "
      "RunContext (LLM, repository, tool gateway, emitter) and the vector store — never on "
      "the API or concrete providers.")
    code(
        "API / CLI\n"
        "   └─▶ orchestration.run_project ─▶ execute(graph)\n"
        "          │ builds RunContext { llm, repo, cost, tools, emit, workspace }\n"
        "          ▼\n"
        "       graph nodes ─▶ Agent.run(state)\n"
        "                         ├─▶ ctx.llm.complete()      (metered via ctx.cost)\n"
        "                         ├─▶ ctx.tools.call()        (scope-checked + audited)\n"
        "                         ├─▶ ctx.repo.*()            (persist state/artifacts)\n"
        "                         ├─▶ ctx.emit()              (feed: DB + WebSocket)\n"
        "                         └─▶ vector.add()/search()   (RAG memory)"
    )
    caption("Figure 4 — Inward dependency flow; agents touch only the RunContext.")

    h2("4.2 The Tool-Call Path (least privilege)")
    p("When an engineer writes a file or QA runs tests, the request is mediated and "
      "audited rather than performed directly:")
    numbered([
        "Agent calls <font face='Courier'>ctx.tools.call('dev', 'fs_write', args)</font>.",
        "ToolGateway looks up the ToolSpec and reads its required scope (fs.write).",
        "<font face='Courier'>permissions.check('dev', 'fs.write')</font> — raises "
        "PermissionError if the role lacks the scope.",
        "The call is audited: an event (e.g. <font face='Courier'>tool:fs_write</font>) is "
        "emitted onto the activity feed.",
        "The handler runs (sandboxed to the project workspace) and returns its result.",
    ])

    h2("4.3 The Memory / RAG Path")
    p("Long-term memory makes the company learn across projects:")
    bullets([
        "<b>Write</b> — Research stores its brief, the CEO stores the plan, QA stores "
        "failure patterns: <font face='Courier'>Agent.remember(text, metadata)</font> "
        "&rarr; <font face='Courier'>embed()</font> &rarr; "
        "<font face='Courier'>VectorStore.add()</font>.",
        "<b>Read</b> — before planning/implementing, agents call "
        "<font face='Courier'>recall(query)</font> &rarr; "
        "<font face='Courier'>VectorStore.search()</font> and fold the hits into the "
        "prompt to ground their output.",
    ])

    h2("4.4 The Live-Feed Path")
    p("Every agent action becomes a durable record and a real-time event in one call:")
    code(
        "Agent.emit(msg)\n"
        "  └─▶ RunContext.emit(AGENT, msg)\n"
        "        ├─▶ Repository.log_event()  → Event row (persisted feed)\n"
        "        └─▶ emit_cb(AGENT, msg)     → FeedHub.broadcast() → WebSocket clients"
    )
    caption("Figure 5 — One emit() call persists the event and streams it live.")

    h2("4.5 The Human-Approval Path")
    numbered([
        "With HUMAN_APPROVAL on, the <font face='Courier'>ceo_review</font> node forms a "
        "recommendation, sets status <i>awaiting_approval</i>, and emits a feed event.",
        "It awaits <font face='Courier'>ApprovalRegistry.request(project_id, timeout, "
        "fallback)</font> — the run blocks here.",
        "A reviewer (dashboard or API) calls "
        "<font face='Courier'>POST /projects/{id}/decision</font>, which invokes "
        "<font face='Courier'>resolve()</font>.",
        "The awaited future completes; the gate routes approve &rarr; docs/PR, reject "
        "&rarr; engineering. If the timeout elapses first, the CEO recommendation is used.",
    ])
    story.append(PageBreak())


# ============================================================  5. END-TO-END FLOW
def section_flow():
    h1("5. End-to-End Flow")
    p("This section follows a single requirement — <i>“Build a slugify utility”</i> — "
      "through the entire system, naming the component responsible at each step.")

    h2("5.1 Sequence")
    numbered([
        "<b>Intake.</b> A client submits the requirement via the dashboard or "
        "<font face='Courier'>POST /projects</font>. The API authenticates (if API_KEY "
        "set), creates an emitter bound to the WebSocket hub, and calls "
        "<font face='Courier'>run_project</font> as a background task, returning the new "
        "<font face='Courier'>project_id</font> immediately.",
        "<b>Run setup.</b> run_project opens a DB session, persists a Project row "
        "(status <i>planning</i>), and builds a RunContext (mock or real LLM, CostTracker, "
        "ToolGateway, per-project workspace).",
        "<b>Research.</b> The Research agent recalls related prior knowledge (RAG), "
        "produces a findings brief, emits <font face='Courier'>RESEARCH</font> to the "
        "feed, and stores the brief in long-term memory. State gains "
        "<font face='Courier'>research</font>.",
        "<b>Planning.</b> The CEO recalls context, asks the LLM for a plan, and persists "
        "owner-tagged tasks (e.g. backend: implement; backend: tests; docs: document). "
        "State gains <font face='Courier'>title, tasks</font>; status &rarr; "
        "<i>in_progress</i>.",
        "<b>Engineering.</b> <font face='Courier'>engineers_for_tasks</font> routes the "
        "plan to the Backend engineer, which generates "
        "<font face='Courier'>solution.py</font> + "
        "<font face='Courier'>test_solution.py</font>, writing each via the gateway "
        "(<font face='Courier'>fs.write</font>) and persisting artifacts. State gains "
        "<font face='Courier'>artifacts, revision</font>.",
        "<b>QA.</b> The QA agent runs the suite through the gateway "
        "(<font face='Courier'>test.run</font>) — pytest if present, else a built-in "
        "runner — and reports pass/fail. State gains "
        "<font face='Courier'>qa_passed, qa_report</font>.",
        "<b>Review gate.</b> The CEO turns the QA result into approve/reject. If QA "
        "failed and the retry budget remains, the run loops back to Engineering with the "
        "failure as feedback (revision + 1). With HUMAN_APPROVAL on, it pauses for a "
        "human decision here.",
        "<b>Documentation.</b> On approval, the Docs agent generates README/API/CHANGELOG "
        "into <font face='Courier'>docs/</font> and persists them as artifacts.",
        "<b>Pull request.</b> The DevOps tool (<font face='Courier'>github.pr</font>) "
        "branches, commits the workspace, and opens a real PR (when "
        "<font face='Courier'>OPEN_REAL_PR=1</font> with an authenticated gh) or a "
        "simulated one; the PR URL is persisted.",
        "<b>Executive report.</b> The CEO writes the summary (files, docs, QA result, PR, "
        "and total LLM cost), sets status <i>completed</i>, and the run returns its result "
        "summary.",
        "<b>Throughout.</b> Every step emits a feed event (persisted + streamed live); "
        "every LLM call is cost-metered; every tool call is scope-checked and audited.",
    ])

    h2("5.2 Trace (observed feed, mock provider)")
    code(
        "[RESEARCH] Research complete: small dependency-free implementation …\n"
        "[CEO]      Planned 'Build A Slugify Utility' into 3 task(s).\n"
        "[CEO]        #1 [backend] Implement core logic …\n"
        "[BACKEND]  tool:fs_write  ×2  → Implemented solution.py, test_solution.py\n"
        "[QA]       tool:run_tests      → PASSED. 3 passed\n"
        "[CEO]      Review: APPROVE — tests pass and the change meets the requirement.\n"
        "[DOCS]     tool:fs_write ×3    → README.md, API.md, CHANGELOG.md\n"
        "[DEVOPS]   tool:github_pr      → Pull request ready: feature/build-a-slugify-…\n"
        "[CEO]      Final executive report generated."
    )
    caption("Figure 6 — Actual activity feed for one end-to-end run.")

    h2("5.3 State Evolution")
    table(
        ["After stage", "Key fields added to pipeline state"],
        [
            ["Research", "research"],
            ["CEO plan", "title, tasks  (status &rarr; in_progress)"],
            ["Engineering", "artifacts, revision"],
            ["QA", "qa_passed, qa_report"],
            ["CEO review", "decision, review_notes"],
            ["Docs", "docs"],
            ["Create PR", "pr_url, pr_branch"],
            ["CEO report", "final_report  (status &rarr; completed / failed)"],
        ],
        [4.0 * cm, 10.5 * cm],
        mono_cols=(1,),
    )
    p("On a QA failure the cycle Engineering &rarr; QA &rarr; review repeats with "
      "<font face='Courier'>revision</font> incremented, bounded by "
      "<font face='Courier'>MAX_REVISIONS</font>; if still failing, the gate routes to the "
      "report with status <i>failed</i> rather than looping forever.", BODY)

    h2("5.4 Failure Handling &amp; Edge Cases")
    table(
        ["Situation", "Behavior"],
        [
            ["QA fails", "Route back to Engineering with the failure as feedback; "
                         "increment revision (bounded by MAX_REVISIONS)."],
            ["Retries exhausted", "Gate returns 'give_up' &rarr; CEO report with status "
                                  "failed; no infinite loop."],
            ["LLM/API error", "Provider retries with exponential backoff; on persistent "
                              "failure the factory degrades to the mock so a run still "
                              "completes deterministically."],
            ["Tool out of scope", "Gateway raises PermissionError before the handler runs; "
                                   "the attempt is audited."],
            ["Path traversal", "Filesystem tools reject paths escaping the project "
                               "workspace sandbox."],
            ["A2A handler error", "Message requeued with incremented attempts; "
                                  "dead-lettered after max_attempts so the stream keeps "
                                  "flowing."],
            ["No human responds", "Approval request times out and falls back to the CEO "
                                  "recommendation."],
            ["Background run crashes", "Exception is logged and surfaced on the feed as a "
                                       "system event; the API process stays up."],
        ],
        [4.0 * cm, 10.5 * cm],
    )
    story.append(PageBreak())


# ===========================================================  6. HTTP/WS API
def section_http_api():
    h1("6. HTTP &amp; WebSocket API")
    p("All routes require a valid API key when <font face='Courier'>API_KEY</font> is "
      "configured (via <font face='Courier'>X-API-Key</font> or "
      "<font face='Courier'>Authorization: Bearer</font>); "
      "<font face='Courier'>/healthz</font> and the docs stay open.")
    table(
        ["Method &amp; Path", "Request", "Response"],
        [
            ["GET /healthz", "—", "{status: ok}"],
            ["GET /metrics", "—", "{projects, total_cost_usd, by_status}"],
            ["GET /projects", "—", "[ProjectSummary]"],
            ["POST /projects", "{requirement, wait?}", "wait=false: {project_id, "
             "status:running}; wait=true: full result summary"],
            ["GET /projects/{id}", "—", "ProjectOut: detail + tasks + events + "
             "awaiting_approval"],
            ["POST /projects/{id}/decision", "{decision: approve|reject, notes?}",
             "{project_id, decision, status:resolved} or 409 if not waiting"],
            ["WS /ws", "(connect)", "stream of {project_id, agent, message}"],
        ],
        [4.5 * cm, 4.2 * cm, 5.8 * cm],
        mono_cols=(0, 1, 2),
    )

    h3("Example — start a run and block for the result")
    code(
        "curl -s localhost:8000/projects \\\n"
        "  -H 'content-type: application/json' \\\n"
        "  -H 'X-API-Key: <key-if-enabled>' \\\n"
        "  -d '{\"requirement\":\"Build a slugify utility\",\"wait\":true}'"
    )
    h3("Example — approve a project waiting at the review gate")
    code(
        "curl -s -X POST localhost:8000/projects/1/decision \\\n"
        "  -H 'content-type: application/json' \\\n"
        "  -d '{\"decision\":\"approve\",\"notes\":\"ship it\"}'"
    )
    h3("Example — subscribe to the live feed (browser)")
    code(
        "const ws = new WebSocket('ws://localhost:8000/ws');\n"
        "ws.onmessage = (e) => console.log(JSON.parse(e.data));\n"
        "// → { project_id: 1, agent: 'QA', message: 'PASSED. 3 passed' }"
    )
    story.append(PageBreak())


# ==================================================================  7. USAGE
def section_usage():
    h1("7. Usage &amp; Operations")
    p("The system runs two ways: a zero-dependency local mode for development and demos, "
      "and a containerized production stack. Neither requires changes to application code.")

    h2("7.1 Quick Start (zero dependencies)")
    p("Uses the mock LLM, SQLite, and in-memory vectors — boots in seconds.")
    code(
        "cd backend\n"
        "python -m venv .venv && .venv/bin/pip install -e \".[dev]\"\n"
        "# Run a full project through the agent pipeline:\n"
        ".venv/bin/python -m ai_company.cli \"Build a function that slugifies a title\"\n\n"
        "# Demonstrate the QA failure -> revision -> pass loop:\n"
        "FORCE_QA_FAIL=1 .venv/bin/python -m ai_company.cli \"Build a slugify utility\""
    )

    h2("7.2 API and Dashboard")
    code(
        "# Terminal 1 — backend API + live WebSocket feed\n"
        "cd backend && .venv/bin/uvicorn ai_company.api.main:app --reload\n\n"
        "# Terminal 2 — Next.js dashboard (http://localhost:3000)\n"
        "cd frontend && cp .env.local.example .env.local && npm install && npm run dev"
    )

    h2("7.3 Configuration Highlights")
    table(
        ["Setting", "Effect"],
        [
            ["LLM_PROVIDER / *_API_KEY", "Select OpenAI / Anthropic / mock; auto-detected "
                                         "from keys."],
            ["DATABASE_URL", "SQLite (default) or Postgres+asyncpg."],
            ["VECTOR_BACKEND", "memory (default) or pgvector."],
            ["REDIS_URL", "Empty = in-process bus; set = durable Redis Streams."],
            ["HUMAN_APPROVAL / APPROVAL_TIMEOUT_SECONDS", "Require human approve/reject; "
                                                          "fallback after timeout."],
            ["API_KEY / CORS_ORIGINS", "Require X-API-Key/Bearer; restrict dashboard "
                                       "origins."],
            ["MAX_REVISIONS", "Bound on the QA &rarr; revision retry loop."],
            ["OPEN_REAL_PR", "Open an actual GitHub PR via the authenticated gh CLI."],
        ],
        [5.6 * cm, 8.9 * cm],
    )

    h2("7.4 Production Stack (Docker)")
    p("Compose runs database migrations, then serves the API (with a healthcheck) and the "
      "dashboard, alongside Postgres+pgvector and Redis.")
    code(
        "cp backend/.env.example backend/.env   # set OPENAI/ANTHROPIC key, API_KEY\n"
        "docker compose up --build              # db · redis · backend · dashboard"
    )

    h2("7.5 Migrations, Real Models, Real PRs")
    code(
        "cd backend && alembic upgrade head       # apply schema migrations\n"
        "export OPENAI_API_KEY=sk-...             # or ANTHROPIC_API_KEY=...\n"
        "export OPEN_REAL_PR=1 && gh auth login    # open an actual GitHub PR"
    )

    h2("7.6 Testing &amp; CI")
    p("The backend ships a hermetic test suite (mock LLM, SQLite, in-memory bus); the "
      "frontend is type-checked and built. GitHub Actions run backend tests + lint + "
      "migration apply, frontend typecheck + build, and Docker image builds on every "
      "change.")
    code(
        "cd backend && .venv/bin/pytest -q                    # backend tests\n"
        "cd frontend && npm run typecheck && npm run build    # frontend gates"
    )

    spacer(6)
    story.append(HRFlowable(width="100%", thickness=0.8, color=BORDER, spaceAfter=8))
    p("<font color='#1f9d57'><b>Status.</b></font> All five build stages are complete and "
      "verified: backend foundation, agent-to-agent infrastructure, the full agent "
      "roster, the dashboard, and production hardening. The system runs end-to-end today "
      "with a deterministic offline mode and a production path that requires no code "
      "changes.", BODY)
    story.append(PageBreak())


# =====================================================  8. SECURITY / TESTING
def section_security_testing():
    h1("8. Security, Testing &amp; Extensibility")

    h2("8.1 Security Model")
    bullets([
        "<b>Authentication.</b> When <font face='Courier'>API_KEY</font> is set, every "
        "route except <font face='Courier'>/healthz</font> and the docs requires a "
        "matching <font face='Courier'>X-API-Key</font> or Bearer token, compared in "
        "constant time to avoid timing leaks.",
        "<b>Authorization (least privilege).</b> Each agent role holds only the tool "
        "scopes it needs; the gateway denies and audits anything else. Compromising one "
        "agent does not grant another's capabilities (e.g. an engineer cannot open PRs).",
        "<b>Filesystem sandboxing.</b> The fs tools resolve every path under the project "
        "workspace and reject traversal outside it.",
        "<b>CORS.</b> <font face='Courier'>CORS_ORIGINS</font> restricts which dashboard "
        "origins may call the API in production.",
        "<b>Secrets.</b> API keys and DB URLs come from environment / .env (git-ignored); "
        "no secrets are committed.",
        "<b>Auditability.</b> Every agent action, tool call, and decision is persisted as "
        "an event, giving a complete after-the-fact trail per project.",
    ])
    p("<b>Hardening roadmap.</b> Per-user identities and RBAC, signed/expiring tokens "
      "(JWT/OAuth), rate limiting, and secret-manager integration are natural next steps "
      "beyond the single-key model shipped here.", NOTE)

    h2("8.2 Testing Strategy")
    p("The backend test suite is hermetic — it forces the zero-dependency path (mock LLM, "
      "SQLite, in-memory vectors and bus) so it is fast, deterministic, and needs no "
      "services. Tests cover each subsystem and the full pipeline.")
    table(
        ["Area", "What is verified"],
        [
            ["Pipeline", "Full run passes and persists; the QA &rarr; revision loop "
                         "recovers; live events are emitted."],
            ["LLM / cost", "Mock outputs are well-formed; CostTracker math and model-"
                           "family pricing."],
            ["Queue", "Publish/consume; retry then succeed; retry then dead-letter."],
            ["Tools", "Role scopes; gateway denies out-of-scope; workspace sandbox; MCP "
                      "descriptors are role-filtered."],
            ["Approval", "Resolve releases a waiter; timeout falls back; human decision "
                         "recorded in a full run."],
            ["API", "Auth allow/deny (both header forms); open-path exemption; metrics "
                    "aggregation."],
            ["Agents (Stage 3)", "Engineer routing by owner; research stored to memory; "
                                 "docs produced."],
        ],
        [3.2 * cm, 11.3 * cm],
    )
    p("<b>CI.</b> GitHub Actions run backend lint + tests + a migration-apply check, "
      "frontend typecheck + build, and Docker image builds — on every change to the "
      "relevant paths.", BODY)

    h2("8.3 Extending the System")
    h3("Add a new specialized agent")
    numbered([
        "Subclass <font face='Courier'>EngineerAgent</font> (or "
        "<font face='Courier'>Agent</font>) with a domain prompt, "
        "<font face='Courier'>name</font>, and permission <font face='Courier'>role</font>.",
        "Grant the role its scopes in <font face='Courier'>permissions.ROLE_SCOPES</font>.",
        "Register it for routing in <font face='Courier'>ENGINEERS</font> (or add a graph "
        "node) — no change to existing agents.",
    ])
    h3("Add a new tool")
    numbered([
        "Write an async handler and a <font face='Courier'>ToolSpec</font> (name, scope, "
        "input schema) in <font face='Courier'>tools/</font>.",
        "Register it in <font face='Courier'>build_default_registry()</font>; it becomes "
        "available in-process and over MCP, gated by its scope.",
    ])
    h3("Swap an infrastructure backend")
    bullets([
        "<b>LLM</b> — set <font face='Courier'>LLM_PROVIDER</font> / API keys; no code "
        "change.",
        "<b>Database</b> — point <font face='Courier'>DATABASE_URL</font> at Postgres and "
        "run migrations.",
        "<b>Vectors</b> — set <font face='Courier'>VECTOR_BACKEND=pgvector</font>.",
        "<b>Bus</b> — set <font face='Courier'>REDIS_URL</font> to switch to Redis Streams.",
    ])

    h2("Appendix A — Glossary")
    table(
        ["Term", "Meaning"],
        [
            ["Agent", "An LLM-backed role (CEO, Research, Engineer, QA, Docs) with a "
                      "run() method that updates pipeline state."],
            ["RunContext", "The live services (LLM, repo, cost, tools, emitter) one run "
                           "passes to its agents."],
            ["Pipeline state", "The serializable TypedDict carried between graph nodes."],
            ["RAG", "Retrieval-Augmented Generation — grounding prompts with relevant "
                    "long-term memory fetched from the vector store."],
            ["MCP", "Model Context Protocol — the standard over which the tool registry is "
                    "exposed to external clients."],
            ["A2A bus", "Agent-to-agent message bus (Redis Streams / in-memory) with "
                        "retries and a dead-letter queue."],
            ["DLQ", "Dead-letter queue — where messages land after exhausting retries."],
            ["Review gate", "The CEO approve/reject decision point; may defer to a human."],
            ["Tool scope", "A capability (fs.read, fs.write, test.run, github.pr) granted "
                           "per agent role."],
        ],
        [3.0 * cm, 11.5 * cm],
    )


# =============================================================  PAGE FURNITURE
def _decorate(canvas, doc):
    canvas.saveState()
    w, h = A4
    if doc.page == 1:
        canvas.setFillColor(ACCENT)
        canvas.rect(0, h - 0.5 * cm, w, 0.5 * cm, stroke=0, fill=1)
        canvas.setFillColor(ACCENT2)
        canvas.rect(0, 0, w, 0.5 * cm, stroke=0, fill=1)
    else:
        canvas.setStrokeColor(BORDER)
        canvas.setLineWidth(0.5)
        canvas.line(2 * cm, h - 1.5 * cm, w - 2 * cm, h - 1.5 * cm)
        canvas.line(2 * cm, 1.5 * cm, w - 2 * cm, 1.5 * cm)
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(2 * cm, h - 1.32 * cm, "AI Company OS — Technical Design Document")
        canvas.drawRightString(w - 2 * cm, 1.15 * cm, f"Page {doc.page}")
        canvas.drawString(2 * cm, 1.15 * cm, "v0.3 · May 2026")
    canvas.restoreState()


def build():
    doc = BaseDocTemplate(
        str(OUT), pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=2 * cm, bottomMargin=2 * cm,
        title="AI Company OS — Technical Design Document",
        author="AI Company OS",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="main")
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame], onPage=_decorate)])

    cover()
    toc()
    section_requirements()
    section_architecture()
    section_api_reference()
    section_interactions()
    section_flow()
    section_http_api()
    section_usage()
    section_security_testing()

    doc.build(story)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    build()
