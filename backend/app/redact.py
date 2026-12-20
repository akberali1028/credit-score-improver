from __future__ import annotations

import re

MASK = "[REDACTED]"
LABELS = r"(?:Name|Full Name|Consumer Name|Date of Birth|DOB|PAN|PAN Number)"

# "| Name | ROHAN MEHTA |": the cell after a personal-info label.
# The closing pipe is a lookahead so the next cell ("| Date of Birth |") can still match.
TABLE_CELL = re.compile(rf"(\|\s*{LABELS}\s*\|\s*)([^|\n]*?)(?=\s*\|)", re.IGNORECASE)
# "Name: ROHAN MEHTA" on a plain text line.
TEXT_LINE = re.compile(rf"(^\s*{LABELS}\s*[:\-]\s*)(.+)$", re.IGNORECASE | re.MULTILINE)
# Backup: any PAN-shaped string, masked or not (5 letters, 4 digits, 1 letter).
PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")


def redact(text: str) -> str:
    """Mask name, PAN and date of birth before any text is sent to the LLM."""
    found: set[str] = set()

    def mask(match: re.Match) -> str:
        if match.group(2).strip():
            found.add(match.group(2).strip())
        return match.group(1) + MASK

    text = TABLE_CELL.sub(mask, text)
    text = TEXT_LINE.sub(mask, text)
    # The same value can appear elsewhere (e.g. a header "Report for ROHAN MEHTA").
    for value in sorted(found, key=len, reverse=True):
        text = text.replace(value, MASK)
    return PAN.sub(MASK, text)
