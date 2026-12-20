from __future__ import annotations

import re
from datetime import date

from .dates import shift_months
from .models import CreditReport, Problem
from .money import inr

PAYMENT_CODE = re.compile(r"^(\d{3}|STD|SMA|SUB|DBT|LSS|XXX)$")
MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _bad_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
        return False
    except ValueError:
        return True


def find_problems(report: CreditReport) -> list[Problem]:
    """Checks on the AI's extraction. An empty list means it looks right."""
    problems: list[Problem] = []

    def add(field: str | None, message: str) -> None:
        problems.append(Problem(field=field, message=message))

    if _bad_date(report.report_date):
        add("report_date", f"Report date '{report.report_date}' is not a valid date.")
    if not report.accounts:
        add("accounts", "No accounts were found in the report.")

    for i, acc in enumerate(report.accounts):
        where, name = f"accounts.{i}", acc.lender or f"Account {i + 1}"
        if not acc.lender.strip():
            add(f"{where}.lender", f"Account {i + 1} has no lender.")
        if not acc.account_type.strip():
            add(f"{where}.account_type", f"{name} has no account type.")
        if acc.limit_or_sanctioned <= 0:
            add(f"{where}.limit_or_sanctioned", f"{name} has no credit limit or sanctioned amount.")
        if acc.current_balance < 0:
            add(f"{where}.current_balance", f"{name} has a negative balance.")
        if _bad_date(acc.date_opened):
            add(f"{where}.date_opened", f"{name}: opening date '{acc.date_opened}' is not a valid date.")
        for j, m in enumerate(acc.payment_history):
            if not MONTH.match(m.month):
                add(f"{where}.payment_history.{j}.month", f"{name}: month '{m.month}' should look like 2026-08.")
            if not PAYMENT_CODE.match(m.code):
                add(f"{where}.payment_history.{j}.code", f"{name}: '{m.code}' is not a known payment code.")

    for i, enq in enumerate(report.enquiries):
        if _bad_date(enq.date):
            add(f"enquiries.{i}.date", f"Enquiry from {enq.lender}: '{enq.date}' is not a valid date.")

    total = sum(a.current_balance for a in report.accounts)
    if report.summary_total_balance is not None and total != report.summary_total_balance:
        add(None, f"Account balances add up to {inr(total)}, but the report's summary says {inr(report.summary_total_balance)}.")
    if report.summary_total_accounts is not None and len(report.accounts) != report.summary_total_accounts:
        add(None, f"Found {len(report.accounts)} accounts, but the report's summary says {report.summary_total_accounts}.")
    overdue = sum(1 for a in report.accounts if a.amount_overdue > 0)
    if report.summary_accounts_overdue is not None and overdue != report.summary_accounts_overdue:
        add(None, f"Found {overdue} accounts with an overdue amount, but the report's summary says {report.summary_accounts_overdue}.")
    dates_ok = not any(p.field == "report_date" or (p.field or "").startswith("enquiries.") for p in problems)
    if report.summary_enquiries_12m is not None and dates_ok:
        report_date = date.fromisoformat(report.report_date)
        since = shift_months(report_date, -12)
        recent = sum(1 for e in report.enquiries if since <= date.fromisoformat(e.date) <= report_date)
        if recent != report.summary_enquiries_12m:
            add(None, f"Found {recent} enquiries in the last 12 months, but the report's summary says {report.summary_enquiries_12m}.")
    return problems
