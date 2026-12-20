from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from .chat_graph import chat_graph
from .graph import analysis_graph, intake_graph
from .llm import AIUnavailable
from .models import AnalyzeRequest, AnalyzeResponse, ChatRequest, ChatResponse, CreditReport, ExtractResponse
from .parser import MAX_PDF_BYTES
from .validate import find_problems

# Fields the analyzer can't work without: a bad date or month here would break the maths.
BLOCKING_FIELDS = {"report_date", "date_opened", "date", "month"}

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
    return AnalyzeResponse(
        analysis=state["analysis"], explanations_error=state.get("explanations_error"), offline=False
    )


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
