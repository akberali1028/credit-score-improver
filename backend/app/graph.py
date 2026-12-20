from __future__ import annotations

import logging
import re
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from .analyzer import analyze
from .llm import DEFAULT_MODEL, FALLBACK_MODEL, AIUnavailable, structured_completion
from .models import CreditReport, Explanations, Issue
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


async def _extract(text: str, model: str, backup: str) -> tuple[dict | None, list[dict]]:
    try:
        report = await structured_completion(
            system_prompt=EXTRACTION_PROMPT, user_prompt=text, schema=CreditReport, model=model,
            backup_model=backup,
        )
    except ValueError as exc:  # the model's answer didn't fit the schema
        log.warning("Extraction with %s failed: %s", model, exc)
        return None, [{"field": None, "message": "The AI could not read this report."}]
    return report.model_dump(), [p.model_dump() for p in find_problems(report)]


async def report_extraction(state: IntakeState) -> IntakeState:
    report, problems = await _extract(state["text"], DEFAULT_MODEL, FALLBACK_MODEL)
    return {"report": report, "problems": problems, "used_fallback_model": False}


def needs_fallback(state: IntakeState) -> Literal["fallback", "done"]:
    return "fallback" if state["problems"] else "done"


async def extraction_fallback(state: IntakeState) -> IntakeState:
    report, problems = await _extract(state["text"], FALLBACK_MODEL, DEFAULT_MODEL)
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


# --- Analysis graph: analyzer (pure Python) -> explain (LLM words only) ---

class AnalysisState(TypedDict, total=False):
    report: dict
    analysis: dict
    explanations_error: str | None


EXPLAIN_PROMPT = """You explain credit report issues to an ordinary person in India, in plain, friendly English.
For each issue, write 2-3 short sentences: why it matters to lenders and the credit score, and why the
fix helps. Speak to the user as "you".
Rules:
- Use ONLY the facts given for that issue. Do not add facts, rates or examples.
- Do not write any digits, unless copied exactly from that issue's evidence or fix.
- Never predict a score, a number of points, or that a fix guarantees anything.
- Return one item per issue, with its issue_id exactly as given."""

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in NUMBER.findall(text)}


def numbers_ok(explanation: str, issue: Issue) -> bool:
    """The guard: every number in the AI's explanation must already be in the issue's own data."""
    return numbers_in(explanation) <= numbers_in(f"{issue.title} {issue.evidence} {issue.fix}")


def analyzer_node(state: AnalysisState) -> AnalysisState:
    return {"analysis": analyze(CreditReport.model_validate(state["report"])).model_dump()}


async def explain_node(state: AnalysisState) -> AnalysisState:
    issues = [Issue.model_validate(i) for i in state["analysis"]["issues"]]
    if not issues:
        return {"explanations_error": None}
    facts = "\n\n".join(
        f"issue_id: {i.id}\ntitle: {i.title}\nseverity: {i.severity}\nevidence: {i.evidence}\nfix: {i.fix}"
        for i in issues
    )
    try:
        result = await structured_completion(
            system_prompt=EXPLAIN_PROMPT, user_prompt=facts, schema=Explanations,
            # 120B here so one upload doesn't spend 20B's whole per-minute limit (extraction uses 20B).
            model=FALLBACK_MODEL, backup_model=DEFAULT_MODEL,
        )
    except AIUnavailable as exc:  # analysis still works; only the AI paragraphs are missing
        return {"explanations_error": str(exc)}
    except ValueError as exc:
        log.warning("Explanations unusable: %s", exc)
        return {"explanations_error": "AI explanations aren't available right now."}

    by_id = {i.id: i for i in issues}
    for item in result.explanations:
        issue = by_id.get(item.issue_id)
        if issue is None:
            continue
        if numbers_ok(item.explanation, issue):
            issue.explanation = item.explanation.strip()
        else:
            log.warning("Dropped explanation for %s: it has numbers not in the data", issue.id)
    analysis = dict(state["analysis"], issues=[i.model_dump() for i in issues])
    return {"analysis": analysis, "explanations_error": None}


def build_analysis_graph():
    graph = StateGraph(AnalysisState)
    graph.add_node("analyzer", analyzer_node)
    graph.add_node("explain", explain_node)
    graph.add_edge(START, "analyzer")
    graph.add_edge("analyzer", "explain")
    graph.add_edge("explain", END)
    return graph.compile()


analysis_graph = build_analysis_graph()
