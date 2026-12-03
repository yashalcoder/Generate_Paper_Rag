from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session
from app.database import get_db
from app.services.pdf_templates import get_template, list_templates, render_pdf
from app.services.rag import PaperRequest, build_pdf, run_generation, safe_filename
router = APIRouter(tags=["Paper"])
@router.post(
    "/generate-paper",
    response_class=Response,
    responses={
        200: {
            "content": {
                "application/pdf": {
                    "schema": {"type": "string", "format": "binary"}
                }
            },
            "description": "Question paper PDF (downloaded as a file)",
        }
    },
)
def generate_paper(req: PaperRequest, db: Session = Depends(get_db)):
    """Generate the question paper and return it as a PDF file.

    If `template_id` is given, the LLM answers in that template's JSON shape and the PDF is
    rendered with the ReportLab code stored in the database; otherwise the built-in layout is used.
    """
    tpl = get_template(db, req.template_id) if req.template_id else None
    result = run_generation(req, tpl.output_schema if tpl else None)

    if tpl:
        pdf_bytes = render_pdf(tpl, {
            "meta": {
                "institute_name": req.institute_name,
                "class_name": req.class_name,
                "subject": req.book_name,
                "time_allowed": req.time_allowed,
                "total_marks": result["total_marks"],
                "marks_mcq": req.marks_mcq,
                "marks_short": req.marks_short,
                "marks_long": req.marks_long,
                "include_answer_key": req.include_answer_key,
                "attempt_short": req.attempt_short,
                "attempt_long": req.attempt_long,
            },
            "paper": result["paper"],
        })
    else:
        try:
            pdf_bytes = build_pdf(req, result["paper"], result["total_marks"])
        except Exception as e:
            raise HTTPException(500, f"PDF generation failed: {str(e)}")

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename(req)}"',
            "Access-Control-Expose-Headers": "Content-Disposition, X-Paper-Warnings",
            "X-Paper-Warnings": str(len(result["warnings"])),
        },
    )


@router.post("/generate-paper/json")
def generate_paper_json(req: PaperRequest, db: Session = Depends(get_db)):
    """Same generation, but returns raw JSON with sources, grounding and warnings."""
    tpl = get_template(db, req.template_id) if req.template_id else None
    return run_generation(req, tpl.output_schema if tpl else None)


@router.get("/templates")



def templates(db: Session = Depends(get_db)):
    """Templates a user can pick from (id, name, description). Code is never exposed."""
    return [
        {"id": t.id, "slug": t.slug, "name": t.name, "description": t.description}
        for t in list_templates(db)
    ]
