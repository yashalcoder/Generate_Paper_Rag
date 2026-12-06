"""Template: physics2_classic

Classic single-column board paper:
  header box -> Section A (MCQs, 2x2 option grid) -> Section B (short) -> Section C (long)
  -> optional answer key on new pages. Marks are printed at the right of each question.

Contract (same for every template stored in the DB):
    render(data: dict) -> bytes      # PDF bytes
    data = {"meta": {...}, "paper": {"mcq": [...], "short": [...], "long": [...]}}
"""
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from app.services.pdf_helpers import FONT, FONT_BOLD, fmt

LETTERS = "abcd"
CONTENT_W = A4[0] - 36 * mm


def _styles():
    def s(name, **kw):
        kw.setdefault("fontName", FONT)
        kw.setdefault("fontSize", 10.5)
        kw.setdefault("leading", 14.5)
        return ParagraphStyle(name, **kw)

    return {
        "institute": s("institute", fontName=FONT_BOLD, fontSize=16, leading=20, alignment=TA_CENTER),
        "title": s("title", fontName=FONT_BOLD, fontSize=13, leading=17, alignment=TA_CENTER),
        "meta": s("meta"),
        "section": s("section", fontName=FONT_BOLD, fontSize=11.5, leading=15),
        "q": s("q", leftIndent=18, firstLineIndent=-18),
        "opt": s("opt", fontSize=10, leading=13),
        "marks": s("marks", fontName=FONT_BOLD, fontSize=10, alignment=2),
        "ans": s("ans", leftIndent=18, fontSize=10, spaceAfter=7),
        "note": s("note", fontSize=9.5, leading=13, textColor=colors.HexColor("#444444")),
    }


def _section_bar(text, st):
    t = Table([[Paragraph(fmt(text), st["section"])]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EDEDED")),
        ("BOX", (0, 0), (-1, -1), 0.6, colors.black),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    out = [Spacer(1, 10), t, Spacer(1, 6)]
    for f in out:  # never leave a section bar stranded at the bottom of a page
        f.keepWithNext = 1
    return out


def _question_row(number, text, marks, st):
    """Question text on the left, marks in a fixed right column."""
    t = Table(
        [[Paragraph(f"<b>{number}.</b> {fmt(text)}", st["q"]), Paragraph(f"[{marks}]", st["marks"])]],
        colWidths=[CONTENT_W - 16 * mm, 16 * mm],
    )
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return t


def _options_grid(options, st):
    opts = list(options or [])[:4]
    cells = [Paragraph(f"({LETTERS[i]}) {fmt(o)}", st["opt"]) for i, o in enumerate(opts)]
    while len(cells) < 4:
        cells.append("")
    t = Table([cells[:2], cells[2:]], colWidths=[(CONTENT_W - 18 * mm) / 2] * 2)
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    wrap = Table([["", t]], colWidths=[18 * mm, CONTENT_W - 18 * mm])
    wrap.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return wrap


def render(data):
    meta = data.get("meta") or {}
    paper = data.get("paper") or {}
    mcqs = paper.get("mcq") or []
    shorts = paper.get("short") or []
    longs = paper.get("long") or []

    m_mcq = meta.get("marks_mcq", 1)
    m_short = meta.get("marks_short", 2)
    m_long = meta.get("marks_long", 5)
    total = meta.get("total_marks")
    if total is None:
        total = len(mcqs) * m_mcq + len(shorts) * m_short + len(longs) * m_long

    st = _styles()
    story = []
    subject = meta.get("subject") or "Physics"
    class_name = meta.get("class_name") or ""
    title_text = f"{class_name} – {subject}".strip(" –")

    # ---- Header ----
    if meta.get("institute_name"):
        story += [Paragraph(fmt(meta["institute_name"]), st["institute"]), Spacer(1, 3)]
    story += [Paragraph(fmt(title_text) + " – Question Paper", st["title"]), Spacer(1, 8)]

    rows = [
        [Paragraph(f"<b>Class:</b> {fmt(class_name)}", st["meta"]),
         Paragraph(f"<b>Subject:</b> {fmt(subject)}", st["meta"])],
        [Paragraph(f"<b>Time Allowed:</b> {fmt(meta.get('time_allowed') or '________')}", st["meta"]),
         Paragraph(f"<b>Total Marks:</b> {total}", st["meta"])],
        [Paragraph("<b>Name:</b> ____________________________", st["meta"]),
         Paragraph("<b>Roll No:</b> ______________", st["meta"])],
    ]
    box = Table(rows, colWidths=[CONTENT_W / 2] * 2)
    box.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.8, colors.black),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#999999")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story += [
        box, Spacer(1, 6),
        Paragraph("Attempt all questions. Write neatly and show all working for numerical problems.", st["note"]),
        Spacer(1, 4),
        HRFlowable(width="100%", thickness=1, color=colors.black),
    ]

    # ---- Section A ----
    if mcqs:
        story += _section_bar(
            f"Section A – Multiple Choice Questions ({len(mcqs)} × {m_mcq} = {len(mcqs) * m_mcq} marks)", st)
        for i, q in enumerate(mcqs, 1):
            story.append(KeepTogether([
                _question_row(i, q.get("question"), m_mcq, st),
                _options_grid(q.get("options"), st),
            ]))

    # ---- Section B ----
    if shorts:
        story += _section_bar(
            f"Section B – Short Questions ({len(shorts)} × {m_short} = {len(shorts) * m_short} marks)", st)
        for i, q in enumerate(shorts, 1):
            story += [_question_row(i, q.get("question"), m_short, st), Spacer(1, 6)]

    # ---- Section C ----
    if longs:
        story += _section_bar(
            f"Section C – Long Questions ({len(longs)} × {m_long} = {len(longs) * m_long} marks)", st)
        for i, q in enumerate(longs, 1):
            story += [_question_row(i, q.get("question"), m_long, st), Spacer(1, 10)]

    # ---- Answer key ----
    if meta.get("include_answer_key", True) and (mcqs or shorts or longs):
        story += [
            PageBreak(),
            Paragraph("Answer Key &amp; Marking Scheme", st["title"]),
            Spacer(1, 6),
            HRFlowable(width="100%", thickness=1, color=colors.black),
        ]
        if mcqs:
            story += _section_bar("Section A – MCQs", st)
            for i, q in enumerate(mcqs, 1):
                opts, idx = q.get("options") or [], q.get("answer_index")
                correct = (f"({LETTERS[idx]}) {fmt(opts[idx])}"
                           if isinstance(idx, int) and not isinstance(idx, bool) and 0 <= idx < min(len(opts), 4)
                           else "-")
                text = f"<b>{i}.</b> <b>{correct}</b>"
                if q.get("explanation"):
                    text += f"<br/>{fmt(q['explanation'])}"
                story.append(Paragraph(text, st["ans"]))
        for label, items in (("Section B – Short Questions", shorts), ("Section C – Long Questions", longs)):
            if items:
                story += _section_bar(label, st)
                for i, q in enumerate(items, 1):
                    story.append(Paragraph(f"<b>{i}.</b> {fmt(q.get('answer'))}", st["ans"]))

    # ---- Build ----
    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(FONT, 8.5)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(18 * mm, 10 * mm, title_text)
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
        canvas.restoreState()

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
        title=f"{title_text} Question Paper", author=meta.get("institute_name") or "Question Paper Generator",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()



