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


# --- Savings ---

class SavingsRequest(Strict):
    rate: float = Field(gt=0, lt=30)  # % per year
    principal: int = Field(gt=0)  # rupees outstanding
    months: int = Field(gt=0, le=480)  # remaining tenure
    score: int | None = None


class SavingsRow(Strict):
    label: str  # "You now", "If 825+"
    rate: float
    emi: int
    total_interest: int
    savings: int | None  # vs "You now"; None when this band's rate isn't lower than yours


class SavingsResponse(Strict):
    rows: list[SavingsRow]  # "You now" first
    lender: str
    source: str
    as_of: str


# --- API shapes ---

class Problem(Strict):
    field: str | None  # e.g. "accounts.0.payment_history.3.code", None for report-wide problems
    message: str


class ExtractResponse(Strict):
    report: CreditReport
    problems: list[Problem]
    used_fallback_model: bool
    offline: bool
