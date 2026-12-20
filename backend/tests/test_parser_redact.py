import pytest

from app.parser import pdf_to_text
from app.redact import MASK, redact


def test_sample_pdf_tables_come_out_clean(sample_pdf):
    text = pdf_to_text(sample_pdf)
    assert "Report Date: 15-12-2026" in text
    assert "Account 1 | Account Number: XXXXXXXXXXXX4821" in text
    assert "| Credit Limit | 1,00,000 | Current Balance | 84,000 | Amount Overdue | 0 |" in text
    # no watermark letters leaking into the HDFC payment row
    assert "| 000 | 000 | 000 | 030 | 000 | 000 | 000 | 000 | 000 | 000 | 000 | 000 |" in text
    assert "| AU SMALL FINANCE BANK | 07-09-2026 | Credit Card | 50,000 |" in text
    # account number line comes before its table (page order kept)
    assert text.index("XXXXXXXXXXXX4821") < text.index("HDFC BANK")


@pytest.mark.parametrize("content", [b"hello", b"PK\x03\x04 a zip file", b"%PDF-1.4 damaged"])
def test_rejects_non_pdf(content):
    with pytest.raises(ValueError, match="PDF"):
        pdf_to_text(content)


def test_redacts_personal_info_and_keeps_the_rest(sample_pdf):
    text = redact(pdf_to_text(sample_pdf))
    for secret in ("ROHAN", "MEHTA", "14-03-1996", "XXXXX4321X"):
        assert secret not in text
    assert f"| Name | {MASK} | Date of Birth | {MASK} | PAN | {MASK} |" in text
    for kept in ("HDFC BANK", "02-12-2026", "XXXXXXXXXXXX4821", "1,32,800"):
        assert kept in text


def test_redacts_plain_lines_and_repeats():
    text = redact("Name: Asha Rao\nDOB - 01-01-1990\nReport prepared for Asha Rao\nPAN ABCDE1234F")
    assert "Asha" not in text and "01-01-1990" not in text and "ABCDE1234F" not in text
