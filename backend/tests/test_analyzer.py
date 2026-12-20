"""The expected results for the sample report, from PLAN.md section 14."""
import pytest

from app.analyzer import analyze, utilisation_severity

HDFC, SBI, HERO = "XXXXXXXXXXXX4821", "XXXXXXXXXXXX1107", "TW2401XXXX7765"


def test_sample_numbers(sample_report):
    a = analyze(sample_report)
    assert a.per_card_utilisation == {HDFC: 84.0, SBI: 8.0}
    assert a.card_utilisation_overall == 51.4
    assert a.enquiries_last_6m == 4
    assert a.enquiries_last_30d == 2


def test_sample_issues_ranked(sample_report):
    issues = analyze(sample_report).issues
    assert [(i.id, i.severity) for i in issues] == [
        (f"utilisation:{HDFC}", "High"),  # High first; utilisation is "now", newer than Aug
        (f"late_payment:{HDFC}", "High"),  # 30 days late within the last 12 months
        ("utilisation:overall", "Medium"),  # 51.4%
        ("enquiries", "Medium"),  # 4 in 6 months
    ]
    hdfc_util, hdfc_late = issues[0], issues[1]
    assert "₹54,000" in hdfc_util.fix and "₹30,000" in hdfc_util.fix
    assert hdfc_late.evidence == "30 days late in Aug 2026."


def test_sample_strengths(sample_report):
    titles = [s.title for s in analyze(sample_report).strengths]
    assert titles == [
        "Long credit history",
        "STATE BANK OF INDIA credit card: clean payment history",
        "HERO FINCORP LTD two-wheeler loan: clean payment history",
        "STATE BANK OF INDIA credit card: low utilisation",
    ]
    assert "7 years 5 months" in analyze(sample_report).strengths[0].evidence


@pytest.mark.parametrize("pct, severity", [
    (84, "High"), (75.1, "High"), (75, "Medium"), (51.4, "Medium"), (50, "Low"), (30.1, "Low"), (30, None), (8, None),
])
def test_utilisation_thresholds(pct, severity):
    assert utilisation_severity(pct) == severity


def test_old_late_payment_is_medium_but_60_days_is_high(sample_report):
    sbi = sample_report.accounts[1]
    sbi.payment_history[11].month = "2025-11"  # 13 months before Dec 2026
    sbi.payment_history[11].code = "030"
    late = {i.id: i for i in analyze(sample_report).issues}[f"late_payment:{SBI}"]
    assert late.severity == "Medium"
    sbi.payment_history[11].code = "060"
    late = {i.id: i for i in analyze(sample_report).issues}[f"late_payment:{SBI}"]
    assert late.severity == "High"


def test_sma_counts_as_late_and_several_months_make_one_card(sample_report):
    hdfc = sample_report.accounts[0]
    hdfc.payment_history[8].code = "SMA"  # Mar 2026
    late = [i for i in analyze(sample_report).issues if i.category == "late_payment"]
    assert len(late) == 1
    assert late[0].evidence == "30 days late in Aug 2026, flagged SMA (payment overdue) in Mar 2026."


def test_overdue_is_high_and_removes_clean_strength(sample_report):
    sample_report.accounts[2].amount_overdue = 3500
    a = analyze(sample_report)
    overdue = {i.id: i for i in a.issues}[f"overdue:{HERO}"]
    assert overdue.severity == "High" and "₹3,500" in overdue.fix
    assert not any("HERO" in s.title for s in a.strengths)


def test_five_enquiries_is_high(sample_report):
    extra = sample_report.enquiries[0].model_copy()
    sample_report.enquiries.append(extra)
    assert {i.id: i for i in analyze(sample_report).issues}["enquiries"].severity == "High"


def test_young_oldest_account_is_not_a_strength(sample_report):
    for acc in sample_report.accounts:
        acc.date_opened = "2025-01-01"
    assert "Long credit history" not in [s.title for s in analyze(sample_report).strengths]
