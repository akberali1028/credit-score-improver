"""Home-loan EMI maths. Pure Python: what a better score band *could* save, never a prediction."""
from __future__ import annotations

import json
from pathlib import Path

from .models import SavingsRequest, SavingsResponse, SavingsRow

RATE_BANDS = Path(__file__).resolve().parents[2] / "config" / "rate_bands.json"


def emi(principal: float, annual_rate: float, months: int) -> float:
    """Standard EMI: P*r*(1+r)^n / ((1+r)^n - 1), with r the monthly rate."""
    r = annual_rate / 12 / 100
    growth = (1 + r) ** months
    return principal * r * growth / (growth - 1)


def total_interest(principal: float, annual_rate: float, months: int) -> float:
    return emi(principal, annual_rate, months) * months - principal


def compare(req: SavingsRequest) -> SavingsResponse:
    config = json.loads(RATE_BANDS.read_text(encoding="utf-8"))
    yours = total_interest(req.principal, req.rate, req.months)
    rows = [SavingsRow(
        label="You now", rate=req.rate, emi=round(emi(req.principal, req.rate, req.months)),
        total_interest=round(yours), savings=None,
    )]
    # Only bands above the user's score: the ones they could move up to.
    for band in sorted(config["bands"], key=lambda b: b["min_score"]):
        if req.score is not None and band["min_score"] <= req.score:
            continue
        interest = total_interest(req.principal, band["rate"], req.months)
        rows.append(SavingsRow(
            label=f"If {band['label']}", rate=band["rate"],
            emi=round(emi(req.principal, band["rate"], req.months)), total_interest=round(interest),
            savings=round(yours - interest) if band["rate"] < req.rate else None,
        ))
    return SavingsResponse(rows=rows, lender=config["lender"], source=config["source"], as_of=config["as_of"])
