"""Render docs/INTERVIEW-PREP.md to a styled PDF (docs/AI-Company-OS-Interview-Prep.pdf).

A small, self-contained Markdown -> PDF renderer (reportlab) covering what this
guide uses: ATX headings, pipe tables, fenced code blocks, bullet lists, and
inline **bold** / `code`. Run: python docs/generate_interview_pdf.py
"""

from __future__ import annotations

import html
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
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

SRC = Path(__file__).resolve().parent / "COMPONENT-DEEP-DIVE.md"
OUT = Path(__file__).resolve().parent / "AI-Company-OS-Component-Deep-Dive.pdf"

INK = colors.HexColor("#0b0f17")
ACCENT = colors.HexColor("#4f8cff")
ACCENT2 = colors.HexColor("#7c5cff")
MUTED = colors.HexColor("#5b6b80")
PANEL = colors.HexColor("#f4f7fc")
BORDER = colors.HexColor("#d4deeb")
CODEBG = colors.HexColor("#0f1722")
CODEFG = colors.HexColor("#d6e2f2")

ss = getSampleStyleSheet()


def style(name, **kw):
    kw.setdefault("parent", ss["Normal"])
    return ParagraphStyle(name, **kw)


BODY = style("Body", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=INK,
             spaceAfter=6, alignment=TA_LEFT)
H1 = style("H1", fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=INK,
           spaceBefore=6, spaceAfter=6)
H2 = style("H2", fontName="Helvetica-Bold", fontSize=12.5, leading=16, textColor=ACCENT2,
           spaceBefore=11, spaceAfter=4)
H3 = style("H3", fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=INK,
           spaceBefore=8, spaceAfter=3)
QUOTE = style("Quote", fontName="Helvetica-Oblique", fontSize=9.5, leading=14,
              textColor=INK, leftIndent=10, spaceAfter=7, backColor=PANEL,
              borderColor=ACCENT, borderWidth=0, borderPadding=(7, 8, 7, 8))
BULLET = style("Bullet", parent=BODY, spaceAfter=2.5)
CODE = style("Code", fontName="Courier", fontSize=7.6, leading=10.2, textColor=CODEFG,
             backColor=CODEBG, leftIndent=6, rightIndent=6, borderPadding=(7, 7, 7, 7),
             spaceBefore=3, spaceAfter=8)
TH = style("TH", fontName="Helvetica-Bold", fontSize=8.2, leading=10.5, textColor=colors.white)
TD = style("TD", fontName="Helvetica", fontSize=8.2, leading=10.5, textColor=INK)
TDB = style("TDB", fontName="Helvetica-Bold", fontSize=8.2, leading=10.5, textColor=INK)
TC = style("TC", fontName="Courier", fontSize=7.6, leading=10.5, textColor=INK)


def inline(text: str) -> str:
    """Markdown inline -> reportlab mini-HTML. Escapes first, then applies marks."""
    text = html.escape(text, quote=False)
    # `code`
    text = re.sub(r"`([^`]+)`",
                  lambda m: f'<font face="Courier" size="8" color="#1d4ed8">{m.group(1)}</font>',
                  text)
    # **bold**
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    # arrows / em dash already fine; convert -> for readability
    return text


def is_table_row(line: str) -> bool:
    return line.strip().startswith("|") and line.strip().endswith("|")


def parse_table(lines: list[str], i: int, story: list):
    """Consume a pipe table starting at lines[i]; append a Table flowable."""
    rows = []
    while i < len(lines) and is_table_row(lines[i]):
        cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
        rows.append(cells)
        i += 1
    # rows[1] is the --- separator
    header = rows[0]
    body = [r for r in rows[2:]] if len(rows) > 2 else []
    ncol = len(header)
    width = (A4[0] - 4 * cm)
    # weight first column a bit wider
    colw = [width * (1.6 if c == 0 else 1.0) / (ncol + 0.6) for c in range(ncol)]

    data = [[Paragraph(inline(h), TH) for h in header]]
    for r in body:
        r = (r + [""] * ncol)[:ncol]
        cells = []
        for ci, cell in enumerate(r):
            st = TDB if ci == 0 else TD
            # monospace a cell that's entirely `code`
            if cell.startswith("`") and cell.endswith("`") and cell.count("`") == 2:
                cells.append(Paragraph(html.escape(cell.strip("`")), TC))
            else:
                cells.append(Paragraph(inline(cell), st))
        data.append(cells)

    t = Table(data, colWidths=colw, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT2),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PANEL]),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]))
    story.append(t)
    story.append(Spacer(1, 7))
    return i


def build_story(md: str) -> list:
    lines = md.split("\n")
    story: list = []
    bullets: list = []

    def flush_bullets():
        nonlocal bullets
        if bullets:
            story.append(ListFlowable(
                [ListItem(Paragraph(b, BULLET), leftIndent=12, value="•") for b in bullets],
                bulletType="bullet", start="•", bulletColor=ACCENT, leftIndent=8))
            story.append(Spacer(1, 4))
            bullets = []

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # fenced code block
        if stripped.startswith("```"):
            flush_bullets()
            i += 1
            buf = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1  # skip closing fence
            safe = (html.escape("\n".join(buf)).replace("\n", "<br/>").replace(" ", "&nbsp;"))
            story.append(CondPageBreak(2 * cm))
            story.append(Paragraph(safe, CODE))
            continue

        # table
        if is_table_row(line):
            flush_bullets()
            i = parse_table(lines, i, story)
            continue

        # headings
        if stripped.startswith("# "):
            flush_bullets()
            story.append(PageBreak())
            story.append(Paragraph(inline(stripped[2:]), H1))
            story.append(HRFlowable(width="100%", thickness=1.1, color=ACCENT,
                                    spaceBefore=2, spaceAfter=7))
        elif stripped.startswith("## "):
            flush_bullets()
            story.append(CondPageBreak(2.6 * cm))
            story.append(Paragraph(inline(stripped[3:]), H2))
        elif stripped.startswith("### "):
            flush_bullets()
            story.append(CondPageBreak(2 * cm))
            story.append(Paragraph(inline(stripped[4:]), H3))
        elif stripped.startswith("> "):
            flush_bullets()
            story.append(Paragraph(inline(stripped[2:]), QUOTE))
        elif stripped.startswith(("- ", "* ")):
            bullets.append(inline(stripped[2:]))
        elif re.match(r"^\d+\.\s", stripped):
            # numbered item -> render inline with its number (keeps it simple/robust)
            flush_bullets()
            story.append(Paragraph(inline(stripped), style(
                "Num", parent=BODY, leftIndent=12, spaceAfter=2.5)))
        elif stripped == "---":
            flush_bullets()
            story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER,
                                    spaceBefore=3, spaceAfter=5))
        elif stripped == "":
            flush_bullets()
        else:
            flush_bullets()
            story.append(Paragraph(inline(stripped), BODY))
        i += 1

    flush_bullets()
    return story


def cover() -> list:
    return [
        Spacer(1, 6 * cm),
        Paragraph("AI Company OS", style("CT", fontName="Helvetica-Bold", fontSize=34,
                  leading=40, textColor=INK, alignment=1)),
        Paragraph("Component Deep Dive", style("CS", fontName="Helvetica", fontSize=16,
                  leading=22, textColor=ACCENT2, alignment=1, spaceBefore=8)),
        Spacer(1, 0.5 * cm),
        HRFlowable(width="38%", thickness=2, color=ACCENT, hAlign="CENTER", spaceAfter=16),
        Paragraph("Functionality &middot; Components &middot; Requirements &middot; "
                  "Architecture<br/>End-to-End Flow &middot; Key Python Concepts &middot; Q&amp;A",
                  style("CD", fontName="Helvetica", fontSize=11, leading=17, textColor=MUTED,
                        alignment=1)),
        Spacer(1, 5 * cm),
        Paragraph("Generated from docs/INTERVIEW-PREP.md", style(
            "CF", fontName="Helvetica-Oblique", fontSize=9, textColor=MUTED, alignment=1)),
    ]


def decorate(canvas, doc):
    canvas.saveState()
    w, h = A4
    if doc.page == 1:
        canvas.setFillColor(ACCENT); canvas.rect(0, h - 0.5 * cm, w, 0.5 * cm, stroke=0, fill=1)
        canvas.setFillColor(ACCENT2); canvas.rect(0, 0, w, 0.5 * cm, stroke=0, fill=1)
    else:
        canvas.setStrokeColor(BORDER); canvas.setLineWidth(0.5)
        canvas.line(2 * cm, h - 1.4 * cm, w - 2 * cm, h - 1.4 * cm)
        canvas.line(2 * cm, 1.4 * cm, w - 2 * cm, 1.4 * cm)
        canvas.setFont("Helvetica", 7.5); canvas.setFillColor(MUTED)
        canvas.drawString(2 * cm, h - 1.25 * cm, "AI Company OS — Component Deep Dive")
        canvas.drawRightString(w - 2 * cm, 1.08 * cm, f"Page {doc.page}")
    canvas.restoreState()


def build():
    md = SRC.read_text()
    doc = BaseDocTemplate(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                          topMargin=1.9 * cm, bottomMargin=1.7 * cm,
                          title="AI Company OS — Component Deep Dive", author="AI Company OS")
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="main")
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame], onPage=decorate)])
    story = cover() + build_story(md)
    doc.build(story)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    build()
