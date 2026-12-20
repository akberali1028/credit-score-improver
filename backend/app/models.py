from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- What the AI extracts from the report (also what the user edits on the review screen) ---
# No fields for name, PAN or DOB: personal details have nowhere to live, so they can't be saved.

class MonthStatus(Strict):
    month: str  # "2026-08"
    code: str  # "000" | "030" | ... | "STD" | "SMA" | "SUB" | "DBT" | "LSS" | "XXX"


class Account(Strict):
    lender: str
    account_type: str  # "Credit Card", "Two-Wheeler Loan", ...
    account_number_masked: str  # also used as the account's id (account_ref) everywhere
    date_opened: str  # ISO date
    limit_or_sanctioned: int
    current_balance: int
    amount_overdue: int
    payment_history: list[MonthStatus]


class Enquiry(Strict):
    lender: str
    date: str  # ISO date
    purpose: str
    amount: int


class CreditReport(Strict):
    score: int | None
    report_date: str  # ISO date
    summary_total_balance: int | None  # copied from the report's summary box, used to check the AI
    summary_total_accounts: int | None
    summary_accounts_overdue: int | None
    summary_enquiries_12m: int | None
    accounts: list[Account]
    enquiries: list[Enquiry]


# --- What the analyzer (pure Python) produces ---

Severity = Literal["High", "Medium", "Low"]


class Issue(Strict):
    id: str  # stable across what-ifs, e.g. "utilisation:XXXXXXXXXXXX4821", "enquiries"
    category: Literal["late_payment", "utilisation", "enquiries", "overdue"]
    severity: Severity
    account_ref: str | None
    title: str  # no numbers in titles, so a what-if can match the same issue before and after
    evidence: str
    fix: str
    explanation: str | None = None  # written by the LLM in M4


class Strength(Strict):
    title: str
    evidence: str


class Analysis(Strict):
    card_utilisation_overall: float | None  # percent, e.g. 51.4; None when there are no cards
    per_card_utilisation: dict[str, float]  # account_ref -> percent
    issues: list[Issue]  # High first, then most recent first
    strengths: list[Strength]
    enquiries_last_30d: int
    enquiries_last_6m: int


class Explanation(Strict):
    issue_id: str
    explanation: str


class Explanations(Strict):
    """What the explain LLM returns: words only, matched back to issues by id."""
    explanations: list[Explanation]  # not "items": that name breaks Groq's strict schema check


class AnalyzeRequest(Strict):
    report: CreditReport


class AnalyzeResponse(Strict):
    analysis: Analysis
    explanations_error: str | None  # set when the AI paragraphs couldn't be written
    offline: bool


# --- What-if (chat) ---

class ScenarioChange(Strict):
    """One pretend change. The LLM picks the kind and copies amounts; Python does the maths."""
    kind: Literal["pay_down", "set_balance", "clear_overdue", "wait_months"]
    account_ref: str | None  # required for pay_down / set_balance / clear_overdue
    amount: int | None  # rupees, for pay_down / set_balance
    months: int | None  # for wait_months


class DiffLine(Strict):
    label: str
    before: str
    after: str


class ChatPlan(Strict):
    """What the chat LLM returns: words, plus the NEW pretend changes this message asks for."""
    answer: str
    changes: list[ScenarioChange]


class ChatMessage(Strict):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=2000)


class ChatRequest(Strict):
    message: str = Field(min_length=1, max_length=500)
    history: list[ChatMessage] = Field(max_length=6)  # the browser sends only the last 6
    report: CreditReport  # always the real report; changes are re-applied to a copy every time
    changes: list[ScenarioChange] = Field(max_length=20)  # every change so far, oldest first


class ChatResponse(Strict):
    answer: str  # written by the AI, number-checked
    changes: list[ScenarioChange]  # the full stack after this message
    applied: list[str]  # one plain sentence per change, written by code
    diff: list[DiffLine]  # real report vs all changes, written by code
    notes: list[str]  # changes that were skipped or capped, and why


# --- API shapes ---

class Problem(Strict):
    field: str | None  # e.g. "accounts.0.payment_history.3.code", None for report-wide problems
    message: str


class ExtractResponse(Strict):
    report: CreditReport
    problems: list[Problem]
    used_fallback_model: bool
    offline: bool


class SaveRequest(Strict):
    report: CreditReport
    analysis: Analysis


class SaveResponse(Strict):
    id: str
