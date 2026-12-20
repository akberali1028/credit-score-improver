"""What-if: apply pretend changes to a COPY of the report, then compare analyses. Pure Python."""
from __future__ import annotations

from datetime import date

from .analyzer import name
from .dates import shift_months
from .models import Analysis, CreditReport, DiffLine, ScenarioChange
from .money import inr


def apply_changes(report: CreditReport, changes: list[ScenarioChange]) -> tuple[CreditReport, list[str]]:
    """All changes, in order, on a copy. The real report is never touched. Notes explain skipped/capped changes."""
    scenario = report.model_copy(deep=True)
    accounts = {a.account_number_masked: a for a in scenario.accounts}
    notes: list[str] = []
    for change in changes:
        if change.kind == "wait_months":
            if not change.months or change.months < 1:
                notes.append("Skipped a 'wait' with no number of months.")
                continue
            # Time passes with no new applications: old enquiries age out of the windows. Nothing is deleted.
            moved = shift_months(date.fromisoformat(scenario.report_date), change.months)
            scenario.report_date = moved.isoformat()
            continue

        acc = accounts.get(change.account_ref or "")
        if acc is None:
            notes.append(f"Couldn't find the account '{change.account_ref}', so that change was skipped.")
            continue
        if change.kind == "clear_overdue":
            acc.amount_overdue = 0
        elif change.amount is None or change.amount < 0:
            notes.append(f"Skipped a change to {name(acc)} with no amount.")
        elif change.kind == "pay_down":
            if change.amount > acc.current_balance:
                notes.append(f"{name(acc)} only has {inr(acc.current_balance)} outstanding, so it's paid off in full.")
            acc.current_balance = max(0, acc.current_balance - change.amount)
        elif change.kind == "set_balance":
            acc.current_balance = change.amount
    return scenario, notes


def describe(change: ScenarioChange, report: CreditReport) -> str:
    """The change in plain words, written by code so the user sees exactly what was applied."""
    if change.kind == "wait_months":
        return f"Wait {change.months} months with no new credit applications"
    acc = next((a for a in report.accounts if a.account_number_masked == change.account_ref), None)
    who = name(acc) if acc else change.account_ref
    if change.kind == "clear_overdue":
        return f"Clear the overdue amount on {who}"
    if change.kind == "pay_down":
        return f"Pay {inr(change.amount or 0)} off {who}"
    return f"Set the {who} balance to {inr(change.amount or 0)}"


def _pct(value: float | None) -> str:
    return "no cards" if value is None else f"{value:.1f}%"


def diff(report: CreditReport, before: Analysis, after: Analysis) -> list[DiffLine]:
    """Only what changed. Labels use names, not numbers, so they read the same before and after."""
    lines: list[DiffLine] = []
    if before.card_utilisation_overall != after.card_utilisation_overall:
        lines.append(DiffLine(label="Overall card utilisation",
                              before=_pct(before.card_utilisation_overall), after=_pct(after.card_utilisation_overall)))
    names = {a.account_number_masked: name(a) for a in report.accounts}
    for ref, pct in before.per_card_utilisation.items():
        new = after.per_card_utilisation.get(ref)
        if new != pct:
            lines.append(DiffLine(label=f"{names.get(ref, ref)} utilisation", before=_pct(pct), after=_pct(new)))
    if before.enquiries_last_6m != after.enquiries_last_6m:
        lines.append(DiffLine(label="Applications in the last 6 months",
                              before=str(before.enquiries_last_6m), after=str(after.enquiries_last_6m)))

    old = {i.id: i for i in before.issues}
    new = {i.id: i for i in after.issues}
    for issue_id in [*old, *(k for k in new if k not in old)]:
        was, now = old.get(issue_id), new.get(issue_id)
        if (was and was.severity) != (now and now.severity):
            lines.append(DiffLine(label=(was or now).title,
                                  before=f"{was.severity} impact" if was else "none",
                                  after=f"{now.severity} impact" if now else "resolved"))
    return lines
