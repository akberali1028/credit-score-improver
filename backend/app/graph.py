from __future__ import annotations

import logging
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from .llm import DEFAULT_MODEL, FALLBACK_MODEL, structured_completion
from .models import CreditReport
from .parser import pdf_to_text
from .redact import redact
from .validate import find_problems

log = logging.getLogger(__name__)


class IntakeState(TypedDict, total=False):
    file_content: bytes
    text: str
    report: dict | None
    problems: list[dict]
    used_fallback_model: bool


EXTRACTION_PROMPT = """You copy a credit report into the provided JSON schema. Copy, don't compute.
- Amounts: whole rupees as integers, without commas ("1,00,000" -> 100000). Missing -> 0.
- Dates: ISO "YYYY-MM-DD" ("12-08-2021" is day-month-year -> "2021-08-12").
- Payment history months: "AUG-26" -> "2026-08". Keep the report's order. Copy each code exactly
  as printed ("000", "030", "STD", "SMA", "SUB", "DBT", "LSS", "XXX").
- account_number_masked: exactly as printed, e.g. "XXXXXXXXXXXX4821".
- limit_or_sanctioned: the credit limit for cards, the sanctioned amount for loans.
- account_type: as printed, e.g. "Credit Card", "Two-Wheeler Loan".
- summary_total_balance, summary_total_accounts, summary_accounts_overdue, summary_enquiries_12m:
  copy from the report's summary section (enquiries = the "last 12 months" count); null if absent.
- score: null if the report shows none.
- Text marked [REDACTED] is personal data: ignore it.
Never invent accounts, enquiries or values that are not in the report."""


def document_parser(state: IntakeState) -> IntakeState:
    return {"text": pdf_to_text(state["file_content"])}


def redact_node(state: IntakeState) -> IntakeState:
    return {"text": redact(state["text"])}


async def _extract(text: str, model: str) -> tuple[dict | None, list[dict]]:
    try:
        report = await structured_completion(
            system_prompt=EXTRACTION_PROMPT, user_prompt=text, schema=CreditReport, model=model
        )
    except ValueError as exc:  # the model's answer didn't fit the schema
        log.warning("Extraction with %s failed: %s", model, exc)
        return None, [{"field": None, "message": "The AI could not read this report."}]
    return report.model_dump(), [p.model_dump() for p in find_problems(report)]


async def report_extraction(state: IntakeState) -> IntakeState:
    report, problems = await _extract(state["text"], DEFAULT_MODEL)
    return {"report": report, "problems": problems, "used_fallback_model": False}


def needs_fallback(state: IntakeState) -> Literal["fallback", "done"]:
    return "fallback" if state["problems"] else "done"


async def extraction_fallback(state: IntakeState) -> IntakeState:
    report, problems = await _extract(state["text"], FALLBACK_MODEL)
    if report is None:  # the bigger model did worse: keep the first attempt
        return {"used_fallback_model": True}
    return {"report": report, "problems": problems, "used_fallback_model": True}


def build_intake_graph():
    graph = StateGraph(IntakeState)
    graph.add_node("document_parser", document_parser)
    graph.add_node("redact", redact_node)
    graph.add_node("report_extraction", report_extraction)
    graph.add_node("extraction_fallback", extraction_fallback)
    graph.add_edge(START, "document_parser")
    graph.add_edge("document_parser", "redact")
    graph.add_edge("redact", "report_extraction")
    graph.add_conditional_edges(
        "report_extraction", needs_fallback, {"fallback": "extraction_fallback", "done": END}
    )
    graph.add_edge("extraction_fallback", END)
    return graph.compile()


intake_graph = build_intake_graph()
