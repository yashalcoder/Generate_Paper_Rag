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
import copy, json, logging
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED

logger = logging.getLogger(__name__)

_cache: dict[tuple, bytes] = {}   # (id, updated_at) -> pdf bytes


def schema_as_data(tpl) -> dict:
    """Use the template's own output_schema as the data passed to render()."""
    data = tpl.output_schema
    # handle a JSON column (dict) or text column (str), even if double-encoded
    for _ in range(2):
        if isinstance(data, str):
            data = json.loads(data)
    if not isinstance(data, dict):
        raise ValueError(f"output_schema is {type(data).__name__}, expected an object")
    return copy.deepcopy(data)   # deepcopy so render() can't mutate the DB object
def preview_data(tpl) -> dict:
    if not isinstance(tpl.sample_data, dict):
        raise ValueError(f"template '{tpl.slug}' has no sample_data")
    return copy.deepcopy(tpl.sample_data)
def render_all_templates(db: Session):
    buf = BytesIO()
    errors: list[str] = []
    with ZipFile(buf, "w", ZIP_DEFLATED) as zf:
        for tpl in list_templates(db):
            key = (tpl.id, tpl.updated_at)
            try:
                if key not in _cache:
                    _cache[key] = render_pdf(tpl, preview_data(tpl))
                zf.writestr(f"{tpl.id}_{tpl.slug}.pdf", _cache[key])
            except Exception as e:
                msg = f"{tpl.slug}: {getattr(e, 'detail', e)}"
                logger.exception(msg)
                errors.append(msg)
        if errors:
            zf.writestr("errors.txt", "\n".join(errors))
    return buf.getvalue(), errors


def render_template_preview(tpl: PaperTemplate) -> bytes:
    """Render one template using its sample_data column."""
    return render_pdf(tpl, preview_data(tpl))