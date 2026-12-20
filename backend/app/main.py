from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from .graph import intake_graph
from .llm import AIUnavailable
from .models import CreditReport, ExtractResponse
from .parser import MAX_PDF_BYTES

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_PDF = ROOT / "samples" / "Sample_Credit_Report.pdf"

app = FastAPI(title="Credit Score Improver API", version="0.1.0")


@app.get("/api/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/sample")
async def sample_report() -> FileResponse:
    return FileResponse(SAMPLE_PDF, media_type="application/pdf", filename=SAMPLE_PDF.name)


@app.post("/api/report/extract", response_model=ExtractResponse)
async def extract_report(file: UploadFile = File(...)) -> ExtractResponse:
    content = await file.read(MAX_PDF_BYTES + 1)
    try:
        state = await intake_graph.ainvoke({"file_content": content})
    except AIUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:  # not a PDF, too big, or no text
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if state.get("report") is None:
        raise HTTPException(status_code=422, detail="We couldn't read this as a credit report.")
    return ExtractResponse(
        report=CreditReport.model_validate(state["report"]),
        problems=state["problems"],
        used_fallback_model=state["used_fallback_model"],
        offline=False,
    )
