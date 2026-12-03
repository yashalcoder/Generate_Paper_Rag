"""Load a ReportLab template from the database by ID and render a PDF with it."""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.paper_template import PaperTemplate


def list_templates(db: Session):
    return (
        db.query(PaperTemplate)
        .filter(PaperTemplate.is_active.is_(True))
        .order_by(PaperTemplate.id)
        .all()
    )


def get_template(db: Session, template_id: int) -> PaperTemplate:
    tpl = db.query(PaperTemplate).filter(PaperTemplate.id == template_id).first()
    if not tpl or not tpl.is_active:
        raise HTTPException(404, f"PDF template {template_id} not found")
    return tpl


def render_pdf(tpl: PaperTemplate, data: dict) -> bytes:
    """Execute the stored template code and call its `render(data)` function.

    SECURITY: the stored code is executed as-is (it is NOT sandboxed). Only trusted
    admins/migrations may write to `paper_templates.code`; never expose that column to users.
    """
    namespace = {"__name__": f"pdf_template_{tpl.slug}"}
    try:
        exec(compile(tpl.code, f"<pdf_template:{tpl.slug}>", "exec"), namespace)
    except Exception as e:
        raise HTTPException(500, f"Template '{tpl.slug}' failed to load: {e}")

    render = namespace.get("render")
    if not callable(render):
        raise HTTPException(500, f"Template '{tpl.slug}' does not define render(data)")

    try:
        pdf = render(data)
    except Exception as e:
        raise HTTPException(500, f"Template '{tpl.slug}' failed to render: {e}")

    if not isinstance(pdf, (bytes, bytearray)) or not pdf.startswith(b"%PDF"):
        raise HTTPException(500, f"Template '{tpl.slug}' did not return PDF bytes")
    return bytes(pdf)
