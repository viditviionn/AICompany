"""Generate the one-page competitive comparison sheet (PDF).

A single-page leave-behind: AI Company OS vs Blitzy vs Devin (Cognition), as a
side-by-side matrix plus a short "where each wins" summary. Honest about scale
gaps; leads with ownership/governance/cost. Run: python docs/generate_comparison.py

Note: competitor figures are vendor-reported / point-in-time (May 2026) — verify
before external use.
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    HRFlowable,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

OUT = Path(__file__).resolve().parent / "AI-Company-OS-Comparison.pdf"

INK = colors.HexColor("#0a0e1a")
ACCENT = colors.HexColor("#4f8cff")
ACCENT2 = colors.HexColor("#7c5cff")
MUTED = colors.HexColor("#5b6b80")
PANEL = colors.HexColor("#f4f7fc")
OURS = colors.HexColor("#eef4ff")       # highlight column for our product
OURSHEAD = colors.HexColor("#4f8cff")
BORDER = colors.HexColor("#d6e0ee")
DARK = colors.HexColor("#101a2b")
WHITE = colors.white

ss = getSampleStyleSheet()


def style(name, **kw):
    kw.setdefault("parent", ss["Normal"])
    return ParagraphStyle(name, **kw)


story: list = []

TH = style("TH", fontName="Helvetica-Bold", fontSize=8.6, leading=10.5, textColor=WHITE,
           alignment=TA_CENTER)
THOURS = style("THOurs", fontName="Helvetica-Bold", fontSize=8.8, leading=10.5,
               textColor=WHITE, alignment=TA_CENTER)
RH = style("RH", fontName="Helvetica-Bold", fontSize=7.9, leading=10, textColor=INK)
CELL = style("Cell", fontName="Helvetica", fontSize=7.7, leading=9.6, textColor=INK,
             alignment=TA_CENTER)
CELLO = style("CellO", fontName="Helvetica-Bold", fontSize=7.7, leading=9.6,
              textColor=INK, alignment=TA_CENTER)


def matrix(rows):
    """rows: [(attribute, blitzy, devin, ours)]; ours column highlighted."""
    header = [Paragraph("", TH),
              Paragraph("Blitzy", TH),
              Paragraph("Devin (Cognition)", TH),
              Paragraph("AI Company OS", THOURS)]
    data = [header]
    for attr, b, d, o in rows:
        data.append([Paragraph(attr, RH), Paragraph(b, CELL),
                     Paragraph(d, CELL), Paragraph(o, CELLO)])
    t = Table(data, colWidths=[3.5 * cm, 3.85 * cm, 3.85 * cm, 3.85 * cm], repeatRows=1)
    ts = [
        ("BACKGROUND", (0, 0), (2, 0), DARK),
        ("BACKGROUND", (3, 0), (3, 0), OURSHEAD),
        ("BACKGROUND", (3, 1), (3, -1), OURS),
        ("ROWBACKGROUNDS", (0, 1), (2, -1), [WHITE, PANEL]),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("LINEAFTER", (2, 0), (2, -1), 1.0, OURSHEAD),
        ("LINEBEFORE", (3, 0), (3, -1), 1.0, OURSHEAD),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    t.setStyle(TableStyle(ts))
    story.append(t)


def wins_card(title, color, items):
    head = Paragraph(title, style("WT", fontName="Helvetica-Bold", fontSize=9,
                                  textColor=WHITE))
    body = Paragraph("<br/>".join(f"• {i}" for i in items),
                     style("WB", fontName="Helvetica", fontSize=7.8, leading=11.5,
                           textColor=INK))
    inner = Table([[head], [body]], colWidths=[7.0 * cm])
    inner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), color),
        ("BACKGROUND", (0, 1), (0, 1), PANEL),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
    ]))
    return inner


def build():
    doc = BaseDocTemplate(
        str(OUT), pagesize=A4,
        leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.5 * cm,
        bottomMargin=1.4 * cm,
        title="AI Company OS — Competitive Comparison", author="AI Company OS",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="m")

    def deco(canvas, d):
        canvas.saveState()
        w, h = A4
        canvas.setFillColor(ACCENT)
        canvas.rect(0, h - 0.35 * cm, w, 0.35 * cm, stroke=0, fill=1)
        canvas.setFillColor(ACCENT2)
        canvas.rect(0, 0, w, 0.35 * cm, stroke=0, fill=1)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawString(1.6 * cm, 0.95 * cm,
                          "AI Company OS — Competitive Comparison · v1.0 · May 2026")
        canvas.drawRightString(w - 1.6 * cm, 0.95 * cm,
                               "Competitor figures vendor-reported; verify before external use.")
        canvas.restoreState()

    doc.addPageTemplates([PageTemplate(id="all", frames=[frame], onPage=deco)])

    # ---- header
    story.append(Paragraph("Competitive Comparison", style(
        "T", fontName="Helvetica-Bold", fontSize=21, leading=24, textColor=INK)))
    story.append(Paragraph(
        "Autonomous software delivery — AI Company OS vs. the hosted leaders",
        style("S", fontName="Helvetica", fontSize=11, textColor=ACCENT2, spaceBefore=2)))
    story.append(HRFlowable(width="100%", thickness=1.2, color=ACCENT,
                            spaceBefore=6, spaceAfter=9))

    # ---- matrix
    matrix([
        ("Category", "Hosted enterprise autonomous-dev platform",
         "Hosted autonomous SWE agent", "Self-hosted autonomous software organization"),
        ("Delivery model", "Vendor cloud / VPC; closed", "Vendor cloud; closed",
         "Self-hosted, source owned"),
        ("Agent model", "Thousands of parallel agents", "Single autonomous agent",
         "Role-based org: CEO + 5 engineers + QA/Docs/Research"),
        ("Plan → code → test → PR", "Yes", "Yes", "Yes"),
        ("Codebase knowledge graph", "Yes (core strength)", "Strong on legacy migration",
         "RAG memory; graph on roadmap"),
        ("Large legacy codebases", "1M–100M+ LOC", "COBOL/Java → modern stacks",
         "Greenfield today; on roadmap"),
        ("Human-in-the-loop", "~20% handoff at end", "Session review",
         "Granular mid-pipeline approval gate"),
        ("Least-privilege governance", "Not advertised", "Not advertised",
         "Per-agent tool scopes + full audit"),
        ("Live dashboard + cost meter", "Limited", "Session UI",
         "Real-time feed, metrics, per-run cost"),
        ("Provider-agnostic models", "Multi-vendor", "Frontier models",
         "OpenAI / Anthropic / mock by config"),
        ("Self-host / on-prem", "Top tier only", "Enterprise (VPC)",
         "Default — any cloud / on-prem"),
        ("Security certs", "SOC 2 / ISO 27001", "Enterprise SSO",
         "Roadmap"),
        ("Maturity / scale", "Global 2000; $1.4B raised", "$1B+ raised; ~$26B val",
         "Working MVP, owned & bespoke"),
        ("Commercial model", "$500K–$10M+/yr, multi-year", "Per-seat + usage",
         "One-time bespoke build; you run it"),
    ])
    story.append(Spacer(1, 10))

    # ---- where each wins
    story.append(Paragraph("Where each wins", style(
        "WH", fontName="Helvetica-Bold", fontSize=12, textColor=INK, spaceAfter=6)))
    cards = Table([[
        wins_card("Blitzy / Devin win on", DARK, [
            "Massive scale (parallel agents)",
            "Brownfield / legacy-codebase depth",
            "Security certifications (SOC 2, ISO)",
            "Proven Global-2000 deployments",
        ]),
        wins_card("AI Company OS wins on", OURSHEAD, [
            "Ownership — you hold the source & data",
            "Self-host anywhere, no per-seat fees",
            "Governance: approval gate + audit",
            "Right-sized cost for the mid-market",
        ]),
    ]], colWidths=[7.4 * cm, 7.4 * cm])
    cards.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (0, 0), 0),
        ("RIGHTPADDING", (1, 0), (1, 0), 0),
        ("LEFTPADDING", (1, 0), (1, 0), 8),
    ]))
    story.append(cards)
    story.append(Spacer(1, 12))

    # ---- positioning line
    pos = Paragraph(
        "<b>Positioning.</b> The funded leaders prove autonomous software development "
        "works — and price it for the Global 2000. AI Company OS delivers a "
        "governed, self-hosted autonomous software organization that you own outright, "
        "sized to your business and deployable inside your boundary.",
        style("P", fontName="Helvetica", fontSize=9.5, leading=14, textColor=WHITE))
    pt = Table([[pos]], colWidths=[15.0 * cm])
    pt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), DARK),
        ("LEFTPADDING", (0, 0), (-1, -1), 14), ("RIGHTPADDING", (0, 0), (-1, -1), 14),
        ("TOPPADDING", (0, 0), (-1, -1), 11), ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
        ("LINEBEFORE", (0, 0), (0, -1), 4, ACCENT),
    ]))
    story.append(pt)

    doc.build(story)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    build()
