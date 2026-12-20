import pytest
from pydantic import ValidationError

from app.models import SavingsRequest
from app.savings import compare, emi, total_interest


def test_emi_formula_plan_numbers():
    """PLAN.md section 9: ₹50,00,000 over 240 months."""
    assert round(emi(5_000_000, 7.85, 240)) == 41_356
    assert round(total_interest(5_000_000, 7.85, 240)) == 49_25_547
    assert round(emi(5_000_000, 7.50, 240)) == 40_280
    assert round(total_interest(5_000_000, 7.50, 240)) == 46_67_118
    saved = total_interest(5_000_000, 7.85, 240) - total_interest(5_000_000, 7.50, 240)
    assert round(saved) == 2_58_429


def test_compare_for_sample_score():
    result = compare(SavingsRequest(rate=8.75, principal=5_000_000, months=240, score=728))
    assert [(r.label, r.rate, r.emi) for r in result.rows] == [
        ("You now", 8.75, 44_186),
        ("If 750-779", 8.35, 42_918),
        ("If 780-824", 8.25, 42_603),
        ("If 825+", 8.00, 41_822),
    ]
    assert result.rows[0].savings is None
    assert [r.savings for r in result.rows[1:]] == [3_04_293, 3_79_741, 5_67_248]
    assert result.as_of == "2026-12-19"


def test_only_bands_above_your_score():
    result = compare(SavingsRequest(rate=8.75, principal=5_000_000, months=240, score=790))
    assert [r.label for r in result.rows] == ["You now", "If 825+"]


def test_no_savings_when_your_rate_is_already_lower():
    result = compare(SavingsRequest(rate=7.9, principal=5_000_000, months=240, score=None))
    assert all(r.savings is None for r in result.rows)


@pytest.mark.parametrize("bad", [dict(rate=0), dict(principal=-1), dict(months=0), dict(months=600)])
def test_rejects_bad_inputs(bad):
    with pytest.raises(ValidationError):
        SavingsRequest(**{"rate": 8.5, "principal": 100000, "months": 120, **bad})
