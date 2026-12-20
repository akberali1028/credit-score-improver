from app.validate import find_problems


def test_sample_extraction_has_no_problems(sample_report):
    assert find_problems(sample_report) == []


def test_flags_bad_codes_months_and_dates(sample_report):
    hdfc = sample_report.accounts[0]
    hdfc.payment_history[3].code = "3O"  # letter O instead of zero
    hdfc.payment_history[0].month = "NOV-26"
    sample_report.enquiries[0].date = "02-12-2026"
    fields = {p.field for p in find_problems(sample_report)}
    assert fields == {
        "accounts.0.payment_history.3.code",
        "accounts.0.payment_history.0.month",
        "enquiries.0.date",
    }


def test_flags_balances_not_matching_summary(sample_report):
    sample_report.accounts[0].current_balance = 8400  # misread 84,000
    problems = find_problems(sample_report)
    assert len(problems) == 1 and "₹1,32,800" in problems[0].message


def test_flags_missing_limit_and_lender(sample_report):
    sample_report.accounts[1].limit_or_sanctioned = 0
    sample_report.accounts[2].lender = ""
    fields = {p.field for p in find_problems(sample_report)}
    assert fields == {"accounts.1.limit_or_sanctioned", "accounts.2.lender"}
