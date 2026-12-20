from __future__ import annotations

from pydantic import BaseModel, ConfigDict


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
    accounts: list[Account]
    enquiries: list[Enquiry]


# --- API shapes ---

class Problem(Strict):
    field: str | None  # e.g. "accounts.0.payment_history.3.code", None for report-wide problems
    message: str


class ExtractResponse(Strict):
    report: CreditReport
    problems: list[Problem]
    used_fallback_model: bool
    offline: bool
