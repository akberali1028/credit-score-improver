"""The rules. CreditReport in, Analysis out. Pure Python: no AI, no I/O, every number computed here.

Thresholds are common guidance, not bureau rules (bureaus don't publish their formula).
Every date is measured from the report date, not today.
"""
from __future__ import annotations

from datetime import date, timedelta

from .dates import month_name, months_back, shift_months
from .models import Account, Analysis, CreditReport, Issue, Severity, Strength
from .money import inr

ON_TIME = {"000", "STD"}
NOT_REPORTED = "XXX"
SERIOUS = {"SUB": "classified substandard (SUB)", "DBT": "classified doubtful (DBT)", "LSS": "classified loss (LSS)"}
GOOD_UTILISATION = 30.0  # percent
OLD_ACCOUNT_YEARS = 3
RANK = {"High": 0, "Medium": 1, "Low": 2}


def name(acc: Account) -> str:
    return f"{acc.lender} {acc.account_type.lower()}"  # "HDFC BANK credit card"


def is_card(acc: Account) -> bool:
    return "credit card" in acc.account_type.lower()


def utilisation_severity(percent: float) -> Severity | None:
    if percent > 75:
        return "High"
    if percent > 50:
        return "Medium"
    if percent > GOOD_UTILISATION:
        return "Low"
    return None  # 30% or less is fine


def _pct(used: int, limit: int) -> float:
    return used / limit * 100


def _describe(month: str, code: str) -> str:
    when = month_name(month)
    if code.isdigit():
        return f"{int(code)} days late in {when}"
    if code == "SMA":
        return f"flagged SMA (payment overdue) in {when}"
    return f"{SERIOUS.get(code, f'code {code}')} in {when}"


def _sentence(text: str) -> str:
    return text[0].upper() + text[1:] + "."  # not str.capitalize(): it lowercases "Aug"


def _late_payment(acc: Account, report_date: date) -> tuple[Issue, date] | None:
    bad = [m for m in acc.payment_history if m.code not in ON_TIME and m.code != NOT_REPORTED]
    if not bad:
        return None
    bad.sort(key=lambda m: m.month, reverse=True)

    def serious(code: str, month: str) -> bool:
        days_60_plus = code.isdigit() and int(code) >= 60
        return days_60_plus or code in SERIOUS or months_back(month, report_date) <= 12

    severity: Severity = "High" if any(serious(m.code, m.month) for m in bad) else "Medium"
    issue = Issue(
        id=f"late_payment:{acc.account_number_masked}",
        category="late_payment",
        severity=severity,
        account_ref=acc.account_number_masked,
        title=f"{name(acc)}: late payments",
        evidence=_sentence(", ".join(_describe(m.month, m.code) for m in bad)),
        fix="Set up autopay for at least the minimum due, and a reminder a few days before the due date. "
        "Every on-time month from now on helps older late payments matter less.",
    )
    return issue, date.fromisoformat(bad[0].month + "-01")


def analyze(report: CreditReport) -> Analysis:
    report_date = date.fromisoformat(report.report_date)
    found: list[tuple[Issue, date]] = []  # (issue, how recent) for sorting
    strengths: list[Strength] = []

    # Late payments and overdue amounts, per account
    for acc in report.accounts:
        late = _late_payment(acc, report_date)
        if late:
            found.append(late)
        elif acc.amount_overdue == 0 and any(m.code in ON_TIME for m in acc.payment_history):
            reported = [m for m in acc.payment_history if m.code != NOT_REPORTED]
            strengths.append(Strength(
                title=f"{name(acc)}: clean payment history",
                evidence=f"Paid on time in all {len(reported)} reported months.",
            ))
        if acc.amount_overdue > 0:
            found.append((Issue(
                id=f"overdue:{acc.account_number_masked}",
                category="overdue",
                severity="High",
                account_ref=acc.account_number_masked,
                title=f"{name(acc)}: amount overdue",
                evidence=f"{inr(acc.amount_overdue)} is overdue right now.",
                fix=f"Pay the overdue {inr(acc.amount_overdue)} now. An unpaid overdue is reported again every month.",
            ), report_date))

    # Card utilisation, per card and overall
    cards = [a for a in report.accounts if is_card(a) and a.limit_or_sanctioned > 0]
    per_card: dict[str, float] = {}
    for card in cards:
        pct = _pct(card.current_balance, card.limit_or_sanctioned)
        per_card[card.account_number_masked] = round(pct, 1)
        severity = utilisation_severity(pct)
        if severity:
            target = int(card.limit_or_sanctioned * GOOD_UTILISATION / 100)
            found.append((Issue(
                id=f"utilisation:{card.account_number_masked}",
                category="utilisation",
                severity=severity,
                account_ref=card.account_number_masked,
                title=f"{name(card)}: high utilisation",
                evidence=f"{inr(card.current_balance)} used of a {inr(card.limit_or_sanctioned)} limit ({pct:.0f}%). "
                "Common guidance is to stay under 30%.",
                fix=f"Pay {inr(card.current_balance - target)} before the statement date to bring it to "
                f"{inr(target)} (30%). The balance on the statement date is what gets reported.",
            ), report_date))
        else:
            strengths.append(Strength(
                title=f"{name(card)}: low utilisation",
                evidence=f"{inr(card.current_balance)} of {inr(card.limit_or_sanctioned)} ({pct:.0f}%), under 30%.",
            ))

    overall: float | None = None
    if cards:
        used = sum(c.current_balance for c in cards)
        limit = sum(c.limit_or_sanctioned for c in cards)
        overall_pct = _pct(used, limit)
        overall = round(overall_pct, 1)
        severity = utilisation_severity(overall_pct)
        if severity:
            target = int(limit * GOOD_UTILISATION / 100)
            found.append((Issue(
                id="utilisation:overall",
                category="utilisation",
                severity=severity,
                account_ref=None,
                title="Overall card utilisation",
                evidence=f"{inr(used)} used of {inr(limit)} across {len(cards)} cards ({overall_pct:.1f}%).",
                fix=f"Pay down {inr(used - target)} in total across your cards before their statement dates "
                f"to get under 30% overall.",
            ), report_date))

    # Enquiries (credit applications)
    past = [e for e in report.enquiries if date.fromisoformat(e.date) <= report_date]
    last_6m = sorted(
        (e for e in past if date.fromisoformat(e.date) >= shift_months(report_date, -6)),
        key=lambda e: e.date, reverse=True,
    )
    last_30d = [e for e in past if date.fromisoformat(e.date) >= report_date - timedelta(days=30)]
    enquiry_severity: Severity | None = "High" if len(last_6m) >= 5 else "Medium" if len(last_6m) >= 3 else None
    if enquiry_severity:
        listed = ", ".join(f"{e.lender} ({month_name(e.date[:7])})" for e in last_6m)
        found.append((Issue(
            id="enquiries",
            category="enquiries",
            severity=enquiry_severity,
            account_ref=None,
            title="Too many credit applications",
            evidence=f"{len(last_6m)} applications in the last 6 months, {len(last_30d)} of them in the last 30 days: {listed}.",
            fix="Stop applying for new credit for a few months. To compare offers, use soft pre-approval checks, "
            "which don't create an enquiry.",
        ), date.fromisoformat(last_6m[0].date)))

    # Oldest account
    if report.accounts:
        oldest = min(report.accounts, key=lambda a: a.date_opened)
        opened = date.fromisoformat(oldest.date_opened)
        months = (report_date.year - opened.year) * 12 + report_date.month - opened.month - (report_date.day < opened.day)
        if months >= OLD_ACCOUNT_YEARS * 12:
            strengths.insert(0, Strength(
                title="Long credit history",
                evidence=f"Your oldest account, {name(oldest)}, is {months // 12} years {months % 12} months old "
                f"(opened {month_name(oldest.date_opened[:7])}). Keep it open.",
            ))

    found.sort(key=lambda pair: (RANK[pair[0].severity], -pair[1].toordinal()))
    return Analysis(
        card_utilisation_overall=overall,
        per_card_utilisation=per_card,
        issues=[issue for issue, _ in found],
        strengths=strengths,
        enquiries_last_30d=len(last_30d),
        enquiries_last_6m=len(last_6m),
    )
