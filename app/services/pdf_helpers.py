"""Shared helpers imported by the ReportLab template code stored in the database.

Keeping fonts and text-escaping here means each stored template only contains
layout code. Templates do: ``from app.services.pdf_helpers import fmt, FONT, FONT_BOLD``.
"""
import os
import re
from xml.sax.saxutils import escape

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont


def register_fonts():
    """Use a Unicode TrueType font when available (Greek letters, degree signs, etc.)."""
    candidates = [
        (os.getenv("PDF_FONT_PATH"), os.getenv("PDF_FONT_BOLD_PATH")),
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
    ]
    for regular, bold in candidates:
        if regular and os.path.exists(regular):
            pdfmetrics.registerFont(TTFont("PaperFont", regular))
            bold_path = bold if bold and os.path.exists(bold) else regular
            pdfmetrics.registerFont(TTFont("PaperFont-Bold", bold_path))
            pdfmetrics.registerFontFamily(
                "PaperFont",
                normal="PaperFont",
                bold="PaperFont-Bold",
                italic="PaperFont",
                boldItalic="PaperFont-Bold",
            )
            return "PaperFont", "PaperFont-Bold"
    return "Helvetica", "Helvetica-Bold"


FONT, FONT_BOLD = register_fonts()

_SUB = str.maketrans("₀₁₂₃₄₅₆₇₈₉₊₋", "0123456789+-")
_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-")


def fmt(text):
    """Make model/user text safe for ReportLab Paragraphs."""
    s = escape(str(text if text is not None else "").strip())
    s = re.sub(r"[₀-₉₊₋]+", lambda m: "<sub>" + m.group().translate(_SUB) + "</sub>", s)
    s = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]+", lambda m: "<super>" + m.group().translate(_SUP) + "</super>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return s.replace("\n", "<br/>")
