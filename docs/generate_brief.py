"""Generate the AI Company OS — Enterprise Capabilities Brief (PDF).

A professional, product-style brief modeled on how enterprise autonomous-dev
platforms (e.g. Blitzy) present themselves: positioning, capability pillars, a
structured feature catalog with shipped/roadmap status, deployment + security
matrix, and competitive differentiation. Honest about what is built today vs.
planned. Run:  python docs/generate_brief.py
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
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

OUT = Path(__file__).resolve().parent / "AI-Company-OS-Brief.pdf"

# ----------------------------------------------------------------- palette ---
INK = colors.HexColor("#0a0e1a")
ACCENT = colors.HexColor("#4f8cff")
ACCENT2 = colors.HexColor("#7c5cff")
MUTED = colors.HexColor("#5b6b80")
PANEL = colors.HexColor("#f4f7fc")
PANEL2 = colors.HexColor("#eef3fb")
BORDER = colors.HexColor("#d6e0ee")
DARK = colors.HexColor("#101a2b")
DARK2 = colors.HexColor("#16223a")
GREEN = colors.HexColor("#1f9d57")
AMBER = colors.HexColor("#c98a16")
WHITE = colors.white

ss = getSampleStyleSheet()


def style(name, **kw):
    kw.setdefault("parent", ss["Normal"])
    return ParagraphStyle(name, **kw)


BODY = style("Body", fontName="Helvetica", fontSize=10, leading=15,
             textColor=INK, spaceAfter=8)
LEAD = style("Lead", fontName="Helvetica", fontSize=11.5, leading=17,
             textColor=INK, spaceAfter=10)
H1 = style("H1", fontName="Helvetica-Bold", fontSize=20, leading=24,
           textColor=INK, spaceBefore=4, spaceAfter=8)
H2 = style("H2", fontName="Helvetica-Bold", fontSize=13.5, leading=17,
           textColor=ACCENT2, spaceBefore=12, spaceAfter=5)
KICKER = style("Kicker", fontName="Helvetica-Bold", fontSize=8.5, leading=11,
               textColor=ACCENT, spaceAfter=3)
TH = style("TH", fontName="Helvetica-Bold", fontSize=8.7, leading=11, textColor=WHITE)
TD = style("TD", fontName="Helvetica", fontSize=8.8, leading=12, textColor=INK)
TDB = style("TDB", fontName="Helvetica-Bold", fontSize=8.8, leading=12, textColor=INK)
PILL_T = style("PillT", fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=WHITE)
PILL_B = style("PillB", fontName="Helvetica", fontSize=8.7, leading=12,
               textColor=colors.HexColor("#c7d4e8"))
BADGE = style("Badge", fontName="Helvetica-Bold", fontSize=7.6, leading=9,
              textColor=WHITE, alignment=TA_CENTER)
QUOTE = style("Quote", fontName="Helvetica-Oblique", fontSize=11, leading=16,
              textColor=INK, leftIndent=10, spaceAfter=8)

story: list = []


def p(text, st=BODY):
    story.append(Paragraph(text, st))


def h1(text, kicker=None):
    if kicker:
        story.append(Paragraph(kicker.upper(), KICKER))
    story.append(Paragraph(text, H1))
    story.append(HRFlowable(width="100%", thickness=1.3, color=ACCENT,
                            spaceBefore=2, spaceAfter=10))


def h2(text):
    story.append(CondPageBreak(2.6 * cm))
    story.append(Paragraph(text, H2))


def spacer(h=8):
    story.append(Spacer(1, h))


def _badge(status):
    """Colored status chip for the feature catalog."""
    m = {
        "Shipped": GREEN,
        "Roadmap": AMBER,
        "Partial": colors.HexColor("#2f7fd1"),
    }
    bg = m.get(status, MUTED)
    t = Table([[Paragraph(status, BADGE)]], colWidths=[1.75 * cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), bg),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("ROUNDEDCORNERS", [3, 3, 3, 3]),
    ]))
    return t


def feature_table(rows, c0=5.2 * cm, c1=7.6 * cm, c2=1.9 * cm):
    """rows: [ (feature, description, status) ]. Status renders as a chip."""
    data = [[Paragraph("Capability", TH), Paragraph("What it does", TH),
             Paragraph("Status", TH)]]
    for feat, desc, status in rows:
        data.append([Paragraph(feat, TDB), Paragraph(desc, TD), _badge(status)])
    t = Table(data, colWidths=[c0, c1, c2], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), DARK),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PANEL]),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t)
    story.append(Spacer(1, 10))


def plain_table(headers, rows, widths, header_bg=ACCENT2, mono=()):
    data = [[Paragraph(h, TH) for h in headers]]
    mono_st = style("Mono", fontName="Courier", fontSize=8.3, leading=11.5, textColor=INK)
    for r in rows:
        data.append([Paragraph(c, mono_st if i in mono else (TDB if i == 0 else TD))
                     for i, c in enumerate(r)])
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, PANEL]),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
    ]))
    story.append(t)
    story.append(Spacer(1, 10))


def pillars(items):
    """items: [(title, body)] rendered as dark capability cards, 2 per row."""
    cells = []
    for title, bodytext in items:
        inner = [Paragraph(title, PILL_T), Spacer(1, 4), Paragraph(bodytext, PILL_B)]
        cells.append(inner)
    # pad to even
    if len(cells) % 2:
        cells.append([Paragraph("", PILL_B)])
    rows = []
    for i in range(0, len(cells), 2):
        rows.append([cells[i], cells[i + 1]])
    t = Table(rows, colWidths=[7.25 * cm, 7.25 * cm])
    styles = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 11),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
        ("BACKGROUND", (0, 0), (-1, -1), DARK),
        ("LINEBELOW", (0, 0), (-1, -1), 6, WHITE),
        ("LINEAFTER", (0, 0), (0, -1), 6, WHITE),
    ]
    t.setStyle(TableStyle(styles))
    story.append(t)
    story.append(Spacer(1, 12))


# ====================================================================  COVER
def cover():
    story.append(Spacer(1, 4.4 * cm))
    story.append(Paragraph("AI&nbsp;COMPANY&nbsp;OS", style(
        "CT", fontName="Helvetica-Bold", fontSize=42, leading=46, textColor=INK,
        alignment=TA_CENTER)))
    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph("The Autonomous Software Organization You Own", style(
        "CS", fontName="Helvetica", fontSize=15, leading=20, textColor=ACCENT2,
        alignment=TA_CENTER)))
    story.append(Spacer(1, 0.5 * cm))
    story.append(HRFlowable(width="34%", thickness=2, color=ACCENT, hAlign="CENTER",
                            spaceBefore=4, spaceAfter=16))
    story.append(Paragraph(
        "A multi-agent platform that takes a requirement from intake to a "
        "reviewed pull request — planned, built, tested, documented, and shipped "
        "by a team of specialized AI agents under your governance.",
        style("CD", fontName="Helvetica", fontSize=11.5, leading=17, textColor=MUTED,
              alignment=TA_CENTER)))
    story.append(Spacer(1, 3.4 * cm))
    # metric strip
    strip = [[Paragraph("9", style("M", fontName="Helvetica-Bold", fontSize=20,
                                    textColor=ACCENT, alignment=TA_CENTER)),
              Paragraph("100%", style("M2", fontName="Helvetica-Bold", fontSize=20,
                                      textColor=ACCENT, alignment=TA_CENTER)),
              Paragraph("0", style("M3", fontName="Helvetica-Bold", fontSize=20,
                                   textColor=ACCENT, alignment=TA_CENTER))],
             [Paragraph("specialized agent roles", style("ML", fontName="Helvetica",
                        fontSize=8.5, textColor=MUTED, alignment=TA_CENTER)),
              Paragraph("self-hosted &amp; owned", style("ML2", fontName="Helvetica",
                        fontSize=8.5, textColor=MUTED, alignment=TA_CENTER)),
              Paragraph("per-seat license fees", style("ML3", fontName="Helvetica",
                        fontSize=8.5, textColor=MUTED, alignment=TA_CENTER))]]
    t = Table(strip, colWidths=[5.0 * cm, 5.0 * cm, 5.0 * cm])
    t.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"),
                           ("TOPPADDING", (0, 0), (-1, -1), 2),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    story.append(t)
    story.append(Spacer(1, 2.4 * cm))
    story.append(Paragraph(
        "Enterprise Capabilities Brief &nbsp;|&nbsp; Version 1.0 &nbsp;|&nbsp; May 2026",
        style("CF", fontName="Helvetica-Oblique", fontSize=9.5, textColor=MUTED,
              alignment=TA_CENTER)))
    story.append(PageBreak())


# ===============================================================  POSITIONING
def positioning():
    h1("Why AI Company OS", kicker="Positioning")
    p("Autonomous software development is no longer experimental — funded platforms "
      "now build production software for the Global 2000. But every one of them is a "
      "<b>hosted, closed, per-seat or six-/seven-figure platform</b> that runs on the "
      "vendor's infrastructure and keeps the organization, the memory, and the audit "
      "trail behind their walls.", LEAD)
    p("<b>AI Company OS takes the opposite stance.</b> It is a bespoke, self-hosted "
      "autonomous software organization that <b>you own outright</b> — the agents, the "
      "code, the data, the memory, and the governance — sized to your business and "
      "deployable entirely inside your boundary.")
    spacer(4)
    story.append(_quote_card(
        "Not another AI coding assistant that makes one developer faster — a complete, "
        "governed software organization that you own and run.",
    ))

    h2("Who it is for")
    plain_table(
        ["Buyer", "Need we serve"],
        [
            ["Mid-market &amp; scale-ups", "Autonomous delivery without enterprise-"
             "platform price tags or vendor lock-in."],
            ["Regulated teams", "Full data residency, on-prem deployment, and an audit "
             "trail for every agent action."],
            ["Agencies / consultancies", "A white-label delivery engine they operate for "
             "their own clients."],
            ["Platform / innovation teams", "An extensible agent organization they can "
             "shape to their domain."],
        ],
        [4.6 * cm, 9.9 * cm],
    )
    story.append(PageBreak())


def _quote_card(text):
    inner = Paragraph(text, style("QC", fontName="Helvetica-Bold", fontSize=12.5,
                                  leading=18, textColor=WHITE))
    t = Table([[inner]], colWidths=[15.0 * cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), DARK),
        ("LEFTPADDING", (0, 0), (-1, -1), 16),
        ("RIGHTPADDING", (0, 0), (-1, -1), 16),
        ("TOPPADDING", (0, 0), (-1, -1), 14),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
        ("LINEBEFORE", (0, 0), (0, -1), 4, ACCENT),
    ]))
    return t


# ===============================================================  PILLARS
def capability_pillars():
    h1("Capability Pillars", kicker="What the platform delivers")
    p("Six pillars define the platform. Each is built on owned, swappable "
      "infrastructure that degrades gracefully for development and scales to "
      "production without code changes.")
    spacer(4)
    pillars([
        ("01 · Autonomous Delivery",
         "A requirement becomes a reviewed pull request: research, planning, "
         "implementation, testing, documentation, and reporting — end to end."),
        ("02 · Multi-Agent Organization",
         "A CEO agent routes work to specialized Frontend, Backend, Database, DevOps, "
         "and AI engineers, with QA, Research, and Documentation agents."),
        ("03 · Governance &amp; Control",
         "Human-in-the-loop approval gates, least-privilege per-agent tool scopes, and "
         "a complete, persisted audit trail of every action."),
        ("04 · Memory &amp; Context",
         "Retrieval-augmented long-term memory lets the organization recall prior "
         "decisions, conventions, and failure patterns across projects."),
        ("05 · Security &amp; Deployment",
         "Self-host anywhere — your cloud, VPC, or on-prem. Provider-agnostic models; "
         "secrets and code never leave your boundary."),
        ("06 · Observability &amp; Cost",
         "A live activity dashboard, structured logs, and per-run token/cost metering "
         "make every decision and every dollar visible."),
    ])
    story.append(PageBreak())


# ===============================================================  FEATURE CATALOG
def feature_catalog():
    h1("Feature Catalog", kicker="Capabilities in detail")
    p("Status reflects the current build honestly: <b>Shipped</b> features run today; "
      "<b>Partial</b> features have a working core with planned depth; <b>Roadmap</b> "
      "features are designed and scoped for the enterprise track.")
    spacer(4)

    h2("Autonomous Delivery Pipeline")
    feature_table([
        ("Requirement intake", "Free-text intake via dashboard, REST API, or CLI.",
         "Shipped"),
        ("Automated planning", "CEO agent decomposes the requirement into owner-tagged "
         "tasks with a project title.", "Shipped"),
        ("Pre-implementation research", "Research agent produces an approach/edge-case/"
         "risk brief that grounds the build.", "Shipped"),
        ("Code generation", "Specialized engineers generate production code into a "
         "sandboxed workspace.", "Shipped"),
        ("Automated QA", "QA agent runs the generated test suite; gates delivery on the "
         "result.", "Shipped"),
        ("Revision loop", "QA failures route back to engineering for bounded automatic "
         "revisions.", "Shipped"),
        ("Documentation", "Auto-generated README, API reference, and changelog shipped "
         "with the change.", "Shipped"),
        ("Pull request", "Branch, commit, and open a real GitHub PR (or simulate "
         "locally).", "Shipped"),
        ("Executive report", "CEO agent writes a stakeholder summary with QA, files, PR, "
         "and cost.", "Shipped"),
    ])

    h2("Multi-Agent Organization")
    feature_table([
        ("Role-specialized agents", "CEO, Research, Frontend, Backend, Database, DevOps, "
         "AI, QA, Documentation.", "Shipped"),
        ("CEO task routing", "Tasks dispatched to the engineer matching each task owner.",
         "Shipped"),
        ("Stateful orchestration", "Graph-based pipeline with a conditional review gate "
         "and revision loop.", "Shipped"),
        ("Agent-to-agent message bus", "Durable queue with retries and a dead-letter "
         "queue for resilient hand-offs.", "Shipped"),
        ("Parallel multi-agent execution", "Many engineers collaborating concurrently on "
         "one project at scale.", "Roadmap"),
        ("HR / onboarding agent", "Spin up, configure, and govern new agent roles "
         "on demand.", "Roadmap"),
    ])

    h2("Memory, Context &amp; Knowledge")
    feature_table([
        ("RAG long-term memory", "Vector memory of prior decisions, conventions, and QA "
         "failures, recalled per project.", "Shipped"),
        ("Pluggable vector store", "In-process for dev; pgvector / Postgres for "
         "production.", "Shipped"),
        ("Structured project memory", "Relational store of projects, tasks, artifacts, "
         "and the activity feed.", "Shipped"),
        ("Codebase knowledge graph", "Reverse-engineer an existing repo into a queryable "
         "graph for brownfield work.", "Roadmap"),
        ("Large legacy-codebase context", "Operate over multi-million-line existing "
         "codebases.", "Roadmap"),
    ])

    h2("Governance, Security &amp; Control")
    feature_table([
        ("Human-in-the-loop approval", "Approve/reject gate mid-pipeline with timeout "
         "fallback to the CEO recommendation.", "Shipped"),
        ("Least-privilege tool scopes", "Each agent role is granted only the tool "
         "permissions it needs; the rest are denied and audited.", "Shipped"),
        ("Full audit trail", "Every agent action, tool call, and decision persisted as "
         "an event.", "Shipped"),
        ("API authentication", "API-key / Bearer auth on every route; health checks stay "
         "open.", "Shipped"),
        ("Workspace sandboxing", "Filesystem tools confined to the project workspace; "
         "traversal blocked.", "Shipped"),
        ("SSO (SAML / OIDC)", "Enterprise single sign-on and directory integration.",
         "Roadmap"),
        ("RBAC &amp; multi-tenant", "Per-user roles and isolated tenants.", "Roadmap"),
        ("SOC 2 / ISO 27001", "Formal security certification of a hosted offering.",
         "Roadmap"),
    ])

    h2("Platform, Models &amp; Operations")
    feature_table([
        ("Provider-agnostic LLM", "OpenAI, Anthropic, or a deterministic mock — switch "
         "by configuration.", "Shipped"),
        ("Cost metering", "Per-run token and USD accounting surfaced in reports and "
         "metrics.", "Shipped"),
        ("Live activity dashboard", "Real-time WebSocket feed, project detail, and a "
         "metrics bar.", "Shipped"),
        ("Structured logging", "JSON logs in production, readable console in dev.",
         "Shipped"),
        ("MCP tool server", "Tools exposed over the Model Context Protocol, "
         "permission-scoped per role.", "Shipped"),
        ("Database migrations", "Versioned schema via Alembic, applied on deploy.",
         "Shipped"),
        ("CI/CD pipelines", "Automated tests, type-checks, and image builds on every "
         "change.", "Shipped"),
        ("Containerized deployment", "One-command stack: API, dashboard, Postgres/"
         "pgvector, Redis.", "Shipped"),
    ])
    story.append(PageBreak())


# ===============================================================  HOW IT WORKS
def how_it_works():
    h1("How It Works", kicker="From requirement to reviewed pull request")
    p("One requirement flows through a governed pipeline of specialized agents. Every "
      "step is streamed to the dashboard, every model call is metered, and every tool "
      "call is permission-checked and audited.")
    spacer(4)
    steps = [
        ("Intake", "A requirement enters via dashboard, API, or CLI."),
        ("Research", "The Research agent gathers approach, edge cases, and risks into "
         "memory."),
        ("Plan", "The CEO agent breaks the work into owner-tagged tasks."),
        ("Build", "Specialized engineers implement the tasks in a sandboxed workspace."),
        ("Test", "The QA agent runs the suite; failures loop back for revision."),
        ("Approve", "Optional human approve/reject gate before anything ships."),
        ("Document", "README, API docs, and changelog are generated."),
        ("Ship &amp; report", "A pull request is opened and the CEO writes the executive "
         "report."),
    ]
    data = []
    row = []
    for i, (t, d) in enumerate(steps, 1):
        cell = [Paragraph(f"{i:02d}", style("SN", fontName="Helvetica-Bold",
                fontSize=15, textColor=ACCENT)),
                Paragraph(t, style("ST", fontName="Helvetica-Bold", fontSize=10,
                          textColor=INK, spaceBefore=2)),
                Paragraph(d, style("SD", fontName="Helvetica", fontSize=8.6,
                          leading=11.5, textColor=MUTED))]
        row.append(cell)
        if len(row) == 2:
            data.append(row)
            row = []
    if row:
        row.append([Paragraph("", BODY)])
        data.append(row)
    t = Table(data, colWidths=[7.25 * cm, 7.25 * cm])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, -1), PANEL),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(t)
    spacer(10)
    p("<b>Bounded by design.</b> The revision loop is capped, and if QA cannot be "
      "satisfied the run ends with an honest failure report rather than looping forever. "
      "Autonomy is paired with a human gate precisely because full autonomy on hard "
      "tasks is not yet reliable across the industry — the gate is a feature, not a "
      "limitation.")
    story.append(PageBreak())


# ===============================================================  DEPLOYMENT
def deployment_security():
    h1("Deployment &amp; Security", kicker="Your infrastructure, your control")
    p("AI Company OS is built to run inside your boundary. The default development mode "
      "needs no external services at all; the production path targets your cloud, VPC, "
      "or data center with no application code changes.")

    h2("Deployment options")
    plain_table(
        ["Mode", "Description", "Status"],
        [
            ["Local / dev", "SQLite, in-memory vectors, mock model — boots in seconds, no "
             "services.", "Shipped"],
            ["Self-hosted (Docker)", "API, dashboard, Postgres/pgvector, and Redis via "
             "one compose stack.", "Shipped"],
            ["Cloud / VPC", "Deploy the same containers to your cloud account or private "
             "network.", "Shipped"],
            ["On-premises", "Run entirely inside your data center; no outbound "
             "dependency required.", "Shipped"],
            ["Air-gapped", "Fully isolated operation with self-hosted models.",
             "Roadmap"],
        ],
        [3.4 * cm, 9.2 * cm, 1.9 * cm],
    )

    h2("Security posture")
    plain_table(
        ["Control", "Today"],
        [
            ["Data residency", "All state in your database; code never leaves your "
             "environment."],
            ["Model isolation", "Bring your own model keys; no shared multi-tenant "
             "inference."],
            ["Authentication", "API-key / Bearer on every route."],
            ["Authorization", "Per-agent least-privilege tool scopes, deny-by-default."],
            ["Auditability", "Every action persisted as an immutable event."],
            ["Secrets", "Environment / .env, never committed to source."],
        ],
        [3.8 * cm, 10.7 * cm],
    )
    p("<b>Roadmap to enterprise parity:</b> SSO (SAML/OIDC), RBAC and multi-tenant "
      "isolation, signed/expiring tokens, secret-manager integration, and formal SOC&nbsp;2 "
      "/ ISO&nbsp;27001 certification of a managed offering.", style("RM",
      parent=BODY, fontSize=9, textColor=MUTED))
    story.append(PageBreak())


# ===============================================================  DIFFERENTIATION
def differentiation():
    h1("How We Are Different", kicker="Versus hosted autonomous-dev platforms")
    p("Funded platforms have proven the category. They win on scale and brownfield "
      "depth; AI Company OS wins on ownership, governance, and total cost — the axes "
      "that matter to everyone they price out.")
    spacer(4)
    plain_table(
        ["Dimension", "Hosted enterprise platforms", "AI Company OS"],
        [
            ["Ownership", "Vendor-hosted, closed source", "You own the system outright, "
             "source included"],
            ["Deployment", "Vendor cloud; on-prem at top tier", "Self-host anywhere by "
             "default"],
            ["Cost model", "Six- to seven-figure annual + multi-year terms", "One-time "
             "bespoke build; you run it"],
            ["Org model", "Agent swarm", "Explicit role-based organization with CEO "
             "routing"],
            ["Human control", "Mostly end-of-run handoff", "Granular mid-pipeline "
             "approval gate"],
            ["Governance", "Opaque", "Least-privilege scopes + full audit trail"],
            ["Extensibility", "Vendor roadmap", "Add agents, tools, and roles yourself"],
            ["Scale today", "Massive (parallel agents, 100M-line codebases)", "Right-"
             "sized; brownfield scale on the roadmap"],
        ],
        [3.0 * cm, 5.8 * cm, 5.7 * cm],
    )
    spacer(2)
    story.append(_quote_card(
        "Enterprise-grade autonomy for everyone the enterprise platforms price out — "
        "owned, governed, and sized to you."))
    spacer(12)
    p("<b>Honest scope.</b> AI Company OS today is strongest on greenfield delivery "
      "(requirement &rarr; new code) with a complete governance and operations layer. "
      "The flagged roadmap items — codebase knowledge graph, large-legacy context, "
      "parallel-agent scale, SSO/RBAC, and certification — are the path to full parity "
      "with the hosted leaders on their own turf.", style("HS", parent=BODY,
      fontSize=9.5, textColor=INK))


# ===============================================================  FURNITURE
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
        canvas.drawString(2 * cm, h - 1.32 * cm, "AI Company OS — Enterprise Capabilities Brief")
        canvas.drawRightString(w - 2 * cm, 1.15 * cm, f"Page {doc.page}")
        canvas.drawString(2 * cm, 1.15 * cm, "v1.0 · May 2026")
    canvas.restoreState()


def build():
    doc = BaseDocTemplate(
        str(OUT), pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
        title="AI Company OS — Enterprise Capabilities Brief", author="AI Company OS",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="main")
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame], onPage=_decorate)])

    cover()
    positioning()
    capability_pillars()
    feature_catalog()
    how_it_works()
    deployment_security()
    differentiation()

    doc.build(story)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    build()
