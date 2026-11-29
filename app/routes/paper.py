from fastapi import APIRouter, HTTPException, Response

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
def generate_paper(req: PaperRequest):
    """Generate the question paper and return it as a PDF file."""
    result = run_generation(req)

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
def generate_paper_json(req: PaperRequest):
    """Same generation, but returns raw JSON with sources, grounding and warnings."""
    return run_generation(req)
