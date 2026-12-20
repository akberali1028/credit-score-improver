from app.analyzer import analyze
from app.models import ScenarioChange
from app.whatif import apply_changes, diff

HDFC = "XXXXXXXXXXXX4821"


def change(kind, account_ref=None, amount=None, months=None):
    return ScenarioChange(kind=kind, account_ref=account_ref, amount=amount, months=months)


def test_pay_59k_on_hdfc(sample_report):
    """PLAN.md section 14: HDFC 84% -> 25% (issue gone); overall 51.4% -> 17.7%."""
    before = analyze(sample_report)
    scenario, notes = apply_changes(sample_report, [change("pay_down", HDFC, 59_000)])
    after = analyze(scenario)
    assert notes == []
    assert after.per_card_utilisation[HDFC] == 25.0
    assert after.card_utilisation_overall == 17.7
    assert {(d.label, d.before, d.after) for d in diff(sample_report, before, after)} == {
        ("Overall card utilisation", "51.4%", "17.7%"),
        ("HDFC BANK credit card utilisation", "84.0%", "25.0%"),
        ("HDFC BANK credit card: high utilisation", "High impact", "resolved"),
        ("Overall card utilisation", "Medium impact", "resolved"),
    }
    assert sample_report.accounts[0].current_balance == 84_000  # the real report is untouched


def test_changes_stack_and_waiting_ages_enquiries_out(sample_report):
    changes = [change("pay_down", HDFC, 59_000), change("wait_months", months=6)]
    scenario, _ = apply_changes(sample_report, changes)
    after = analyze(scenario)
    assert scenario.report_date == "2027-06-15"
    assert after.card_utilisation_overall == 17.7  # first change still applied
    assert after.enquiries_last_6m == 0  # the 4 enquiries are now older than 6 months
    ids = {i.id: i.severity for i in after.issues}
    assert "enquiries" not in ids
    assert ids[f"late_payment:{HDFC}"] == "High"  # Aug 2026 is still within 12 months: honest


def test_overpaying_and_unknown_accounts_are_explained(sample_report):
    scenario, notes = apply_changes(sample_report, [
        change("pay_down", HDFC, 1_00_000),
        change("set_balance", "NOPE", 0),
    ])
    assert scenario.accounts[0].current_balance == 0
    assert "only has ₹84,000 outstanding" in notes[0]
    assert "Couldn't find the account 'NOPE'" in notes[1]
