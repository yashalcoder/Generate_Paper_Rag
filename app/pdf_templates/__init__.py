"""Metadata for the PDF templates that get stored in the `paper_templates` table.

The ReportLab code of each template lives in the sibling `<slug>.py` file; the seed script
(scripts/seed_templates.py) reads that file as text and saves it in the `code` column.
`output_schema` is what the LLM is told to answer with for that template.
"""

CLASSIC_SCHEMA = """{
  "mcq":   [{"topic": "1.3", "question": "text", "options": ["A", "B", "C", "D"], "answer_index": 0, "explanation": "text"}],
  "short": [{"topic": "1.3", "question": "text", "answer": "2-3 line model answer"}],
  "long":  [{"topic": "1.3", "question": "text", "answer": "complete model answer"}]
}"""

TWO_PART_SCHEMA = """{
  "mcq":   [{"topic": "1.3", "question": "text", "options": ["A", "B", "C", "D"], "answer_index": 0, "explanation": "text"}],
  "short": [{"topic": "1.3", "question": "text", "answer": "2-3 line model answer"}],
  "long":  [{"topic": "1.3", "question": "stem / main statement",
             "parts": [{"text": "part (a)", "marks": 3}, {"text": "part (b)", "marks": 2}],
             "answer": "complete model answer for all parts"}]
}
Notes: every long question MUST have 2 parts; part marks must add up to the marks of a long question."""

TEMPLATES = [
    {
        "slug": "physics2_classic",
        "name": "Physics 2 - Classic (Section A/B/C)",
        "description": "Single-column board paper: shaded section bars, 2x2 MCQ option grid, marks at right.",
        "output_schema": CLASSIC_SCHEMA,
    },
    {
        "slug": "physics2_two_part",
        "name": "Physics 2 - Two Part (Objective + Subjective)",
        "description": "Boxed header with roll-number boxes, inline MCQ options, attempt-any-N choices, "
                       "long questions with (a)(b) parts, 'Page X of Y' footer.",
        "output_schema": TWO_PART_SCHEMA,
    },
]
