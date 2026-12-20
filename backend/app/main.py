from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.exc import SQLAlchemyError

from .chat_graph import chat_graph
from .db import save_analysis
from .graph import analysis_graph, intake_graph
from .llm import AIUnavailable
from .models import (
    AnalyzeRequest, AnalyzeResponse, ChatRequest, ChatResponse, CreditReport, ExtractResponse, SaveRequest,
    SaveResponse,
)
from .parser import MAX_PDF_BYTES
from .validate import find_problems

# Fields the analyzer can't work without: a bad date or month here would break the maths.
BLOCKING_FIELDS = {"report_date", "date_opened", "date", "month"}

ROOT = Path(__file__).resolve().parents[2]
SAMPLE_PDF = ROOT / "samples" / "Sample_Credit_Report.pdf"
# Demo safety: when the AI can't be reached, the sample report still works from these files.
SAMPLE_SHA256 = hashlib.sha256(SAMPLE_PDF.read_bytes()).hexdigest()
SAMPLE_REPORT = CreditReport.model_validate_json((ROOT / "samples" / "sample_extraction.json").read_text(encoding="utf-8"))
SAMPLE_EXPLANATIONS: dict[str, str] = json.loads((ROOT / "samples" / "sample_explanations.json").read_text(encoding="utf-8"))

log = logging.getLogger(__name__)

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
        if hashlib.sha256(content).hexdigest() == SAMPLE_SHA256:
            log.warning("AI unavailable (%s): serving the sample report from samples/", exc)
            return ExtractResponse(report=SAMPLE_REPORT, problems=[], used_fallback_model=False, offline=True)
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


def _block_bad_dates(report: CreditReport) -> None:
    blocking = [
        p.message for p in find_problems(report)
        if p.field and p.field.rsplit(".", 1)[-1] in BLOCKING_FIELDS
    ]
    if blocking:
        raise HTTPException(status_code=422, detail=" ".join(blocking))


@app.post("/api/report/analyze", response_model=AnalyzeResponse)
async def analyze_report(request: AnalyzeRequest) -> AnalyzeResponse:
    _block_bad_dates(request.report)
    state = await analysis_graph.ainvoke({"report": request.report.model_dump()})
    analysis, error = state["analysis"], state.get("explanations_error")
    if error and request.report == SAMPLE_REPORT:  # the unedited sample: use the saved AI paragraphs
        for issue in analysis["issues"]:
            issue["explanation"] = SAMPLE_EXPLANATIONS.get(issue["id"])
        return AnalyzeResponse(analysis=analysis, explanations_error=None, offline=True)
    return AnalyzeResponse(analysis=analysis, explanations_error=error, offline=False)


@app.post("/api/report/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    _block_bad_dates(request.report)
    try:
        state = await chat_graph.ainvoke({
            "message": request.message,
            "history": [m.model_dump() for m in request.history],
            "report": request.report.model_dump(),
            "changes": [c.model_dump() for c in request.changes],
        })
    except AIUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return ChatResponse(
        answer=state["answer"], changes=state["all_changes"], applied=state.get("applied", []),
        diff=state.get("diff", []), notes=state["notes"],
    )


@app.post("/api/analyses", response_model=SaveResponse, status_code=201)
def save(request: SaveRequest) -> SaveResponse:  # plain def: FastAPI runs the blocking DB call in a thread
    try:
        saved_id = save_analysis(request.report.model_dump(), request.analysis.model_dump())
    except SQLAlchemyError as exc:
        log.error("Save failed: %s", exc)
        raise HTTPException(status_code=503, detail="Couldn't save right now. Try again in a bit.") from exc
    return SaveResponse(id=saved_id)
