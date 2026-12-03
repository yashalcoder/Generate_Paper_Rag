"""Template: physics2_two_part

Two-part board paper (objective + subjective), "Page X of Y" footer:
  boxed header with roll-number boxes -> Part I (MCQs, options inline A/B/C/D, circle-the-answer)
  -> Part II (short questions, "attempt any N") -> Part III (long questions with (a)(b) parts and
  per-part marks) -> optional answer key.

Contract (same for every template stored in the DB):
    render(data: dict) -> bytes
    data = {"meta": {...}, "paper": {"mcq": [...], "short": [...], "long": [{"question", "parts": [...]}]}}
Optional meta: attempt_short, attempt_long (choice counts), paper_code, session.
"""
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (
    HRFlowable, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from app.services.pdf_helpers import FONT, FONT_BOLD, fmt

LETTERS = "ABCD"
CONTENT_W = A4[0] - 30 * mm
MARK_W = 14 * mm
ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"]


def _styles():
    def s(name, **kw):
        kw.setdefault("fontName", FONT)
        kw.setdefault("fontSize", 10.5)
        kw.setdefault("leading", 14.5)
        return ParagraphStyle(name, **kw)

    return {
        "institute": s("institute", fontName=FONT_BOLD, fontSize=15, leading=19, alignment=TA_CENTER),
        "sub": s("sub", fontSize=10, alignment=TA_CENTER),
        "meta": s("meta", fontSize=10),
        "meta_r": s("meta_r", fontSize=10, alignment=2),
        "part": s("part", fontName=FONT_BOLD, fontSize=11.5, leading=15, alignment=TA_CENTER),
        "inst": s("inst", fontSize=9.5, leading=13, textColor=colors.HexColor("#333333"), keepWithNext=1),
        "q": s("q", leftIndent=20, firstLineIndent=-20),
        "partq": s("partq", leftIndent=44, firstLineIndent=-22, fontSize=10.5),
        "opt": s("opt", fontSize=10, leading=13),
        "marks": s("marks", fontName=FONT_BOLD, fontSize=10, alignment=2),
        "ans": s("ans", leftIndent=20, fontSize=10, spaceAfter=7),
        "title": s("title", fontName=FONT_BOLD, fontSize=13, leading=17, alignment=TA_CENTER),
    }


class _NumberedCanvas(rl_canvas.Canvas):
    """Two-pass canvas so the footer can say 'Page X of Y'."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._saved = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self.setFont(FONT, 8.5)
            self.setFillColor(colors.HexColor("#666666"))
            self.line(15 * mm, 14 * mm, A4[0] - 15 * mm, 14 * mm)
            self.drawCentredString(A4[0] / 2, 9 * mm, f"Page {self._pageNumber} of {total}")
            super().showPage()
        super().save()


def _part_banner(text, st, inst=None):
    out = [Spacer(1, 10)]
    t = Table([[Paragraph(fmt(text), st["part"])]], colWidths=[CONTENT_W])
    t.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1, colors.black),
        ("LINEBELOW", (0, 0), (-1, -1), 2, colors.black),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    out.append(t)
    if inst:
        out += [Spacer(1, 3), Paragraph(fmt(inst), st["inst"])]
    out.append(Spacer(1, 6))
    for f in out:  # never leave a banner stranded at the bottom of a page
        f.keepWithNext = 1
    return out


def _row(left, marks, st, indent_left=0, pad_bottom=7):
    t = Table(
        [[left, Paragraph(f"[{marks}]" if marks not in (None, "") else "", st["marks"])]],
        colWidths=[CONTENT_W - MARK_W, MARK_W],
    )
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), indent_left),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), pad_bottom),
    ]))
    return t


def _options_inline(options, st):
    opts = list(options or [])[:4]
    cells = [Paragraph(f"<b>({LETTERS[i]})</b> {fmt(o)}", st["opt"]) for i, o in enumerate(opts)]
    while len(cells) < 4:
        cells.append("")
    w = (CONTENT_W - MARK_W - 20 * mm) / 4
    t = Table([["", *cells]], colWidths=[20 * mm, w, w, w, w])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return t


def _roman(i):
    return ROMAN[i] if i < len(ROMAN) else str(i + 1)


def _attempt(n_total, n_attempt):
    if isinstance(n_attempt, int) and 0 < n_attempt < n_total:
        return f"Attempt any {n_attempt} of the following {n_total} questions."
    return "Attempt all questions."


def render(data):
    meta = data.get("meta") or {}
    paper = data.get("paper") or {}
    mcqs = paper.get("mcq") or []
    shorts = paper.get("short") or []
    longs = paper.get("long") or []

    m_mcq = meta.get("marks_mcq", 1)
    m_short = meta.get("marks_short", 2)
    m_long = meta.get("marks_long", 5)
    att_short = meta.get("attempt_short")
    att_long = meta.get("attempt_long")

    def long_marks(q):
        parts = q.get("parts") or []
        pm = [p.get("marks") for p in parts if isinstance(p.get("marks"), (int, float))]
        return sum(pm) if pm and len(pm) == len(parts) else m_long

    # Choice-aware totals: if "attempt any N", only N count.
    n_short = att_short if isinstance(att_short, int) and 0 < att_short < len(shorts) else len(shorts)
    n_long = att_long if isinstance(att_long, int) and 0 < att_long < len(longs) else len(longs)
    avg_long = (sum(long_marks(q) for q in longs) / len(longs)) if longs else 0
    computed = len(mcqs) * m_mcq + n_short * m_short + round(n_long * avg_long)
    total = meta.get("total_marks", computed)

    st = _styles()
    story = []
    subject = meta.get("subject") or "Physics"
    class_name = meta.get("class_name") or ""
    title_text = f"{class_name} – {subject}".strip(" –")

    # ---- Header ----
    if meta.get("institute_name"):
        story.append(Paragraph(fmt(meta["institute_name"]), st["institute"]))
    sub = " | ".join(x for x in (meta.get("session"), "Annual Examination") if x)
    story += [Paragraph(fmt(sub), st["sub"]), Spacer(1, 6)]

    roll = Table([[""] * 7], colWidths=[7 * mm] * 7, rowHeights=[7 * mm])
    roll.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.7, colors.black)]))
    header = Table([
        [Paragraph(f"<b>Subject:</b> {fmt(subject)}", st["meta"]),
         Paragraph(f"<b>Class:</b> {fmt(class_name)}", st["meta"]),
         Paragraph("<b>Roll No.</b>", st["meta_r"])],
        [Paragraph(f"<b>Time:</b> {fmt(meta.get('time_allowed') or '________')}", st["meta"]),
         Paragraph(f"<b>Max. Marks:</b> {total}", st["meta"]), roll],
        [Paragraph("<b>Name:</b> ______________________________", st["meta"]),
         Paragraph(f"<b>Paper Code:</b> {fmt(meta.get('paper_code') or '____')}", st["meta"]),
         Paragraph("<b>Invigilator:</b> ____________", st["meta_r"])],
    ], colWidths=[CONTENT_W * 0.42, CONTENT_W * 0.26, CONTENT_W * 0.32])
    header.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 1.2, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("ALIGN", (2, 0), (2, -1), "RIGHT"),
    ]))
    story += [header, Spacer(1, 4), HRFlowable(width="100%", thickness=1.5, color=colors.black)]

    # ---- Part I ----
    if mcqs:
        story += _part_banner(
            f"PART I – OBJECTIVE ({len(mcqs)} × {m_mcq} = {len(mcqs) * m_mcq} marks)", st,
            "Circle the correct option. Cutting or overwriting is not allowed.")
        for i, q in enumerate(mcqs, 1):
            story.append(KeepTogether([
                _row(Paragraph(f"<b>Q{i}.</b> {fmt(q.get('question'))}", st["q"]), m_mcq, st, pad_bottom=3),
                _options_inline(q.get("options"), st),
            ]))

    # ---- Part II ----
    if shorts:
        story += _part_banner(
            f"PART II – SHORT QUESTIONS ({n_short} × {m_short} = {n_short * m_short} marks)", st,
            _attempt(len(shorts), att_short))
        for i, q in enumerate(shorts, 1):
            story.append(_row(Paragraph(f"<b>Q{i}.</b> {fmt(q.get('question'))}", st["q"]), m_short, st, pad_bottom=9))

    # ---- Part III ----
    if longs:
        story += _part_banner(
            f"PART III – DETAILED QUESTIONS ({n_long} of {len(longs)})", st, _attempt(len(longs), att_long))
        for i, q in enumerate(longs, 1):
            parts = q.get("parts") or []
            block = [_row(Paragraph(f"<b>Q{i}.</b> {fmt(q.get('question'))}", st["q"]),
                          "" if parts else m_long, st, pad_bottom=4)]
            for j, p in enumerate(parts):
                block.append(_row(
                    Paragraph(f"({chr(97 + j)}) {fmt(p.get('text'))}", st["partq"]), p.get("marks", ""), st,
                    pad_bottom=4))
            block.append(Spacer(1, 8))
            story.append(KeepTogether(block) if len(parts) <= 4 else block[0])
            if len(parts) > 4:
                story += block[1:]

    # ---- Answer key ----
    if meta.get("include_answer_key", True) and (mcqs or shorts or longs):
        story += [PageBreak(), Paragraph("MARKING SCHEME", st["title"]), Spacer(1, 4),
                  HRFlowable(width="100%", thickness=1.5, color=colors.black)]
        if mcqs:
            rows, row = [], []
            for i, q in enumerate(mcqs, 1):
                idx = q.get("answer_index")
                ok = isinstance(idx, int) and not isinstance(idx, bool) and 0 <= idx < 4
                row.append(Paragraph(f"<b>{i}.</b> {LETTERS[idx] if ok else '-'}", st["meta"]))
                if len(row) == 6:
                    rows.append(row)
                    row = []
            if row:
                rows.append(row + [""] * (6 - len(row)))
            grid = Table(rows, colWidths=[CONTENT_W / 6] * 6)
            grid.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#888888")),
                                      ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
            story += _part_banner("PART I – OBJECTIVE KEY", st) + [grid]
        for label, items in (("PART II – SHORT QUESTIONS", shorts), ("PART III – DETAILED QUESTIONS", longs)):
            if items:
                story += _part_banner(label, st)
                for i, q in enumerate(items, 1):
                    story.append(Paragraph(f"<b>Q{i}.</b> {fmt(q.get('answer'))}", st["ans"]))

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm, bottomMargin=20 * mm,
        title=f"{title_text} Question Paper", author=meta.get("institute_name") or "Question Paper Generator",
    )
    doc.build(story, canvasmaker=_NumberedCanvas)
    return buf.getvalue()
