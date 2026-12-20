import pytest

from app.money import inr


@pytest.mark.parametrize("amount, text", [
    (0, "₹0"), (999, "₹999"), (1000, "₹1,000"), (84000, "₹84,000"), (132800, "₹1,32,800"),
    (5000000, "₹50,00,000"), (49255470, "₹4,92,55,470"), (-54000, "₹-54,000"), (41356.45, "₹41,356"),
])
def test_indian_grouping(amount, text):
    assert inr(amount) == text
