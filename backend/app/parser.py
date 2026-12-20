from __future__ import annotations

from io import BytesIO

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException

MAX_PDF_BYTES = 5 * 1024 * 1024


def _not_watermark(obj: dict) -> bool:
    # Watermark letters are huge (>30pt) and leak into table cells; real text is ~8-12pt.
    return not (obj.get("object_type") == "char" and obj.get("size", 0) > 30)


def _row(cells: list[str | None]) -> str:
    return "| " + " | ".join((c or "").replace("\n", " ").strip() for c in cells) + " |"


def pdf_to_text(content: bytes) -> str:
    """Tables as `| a | b |` rows plus the text outside tables, in page order (top to bottom)."""
    if not content.startswith(b"%PDF"):
        raise ValueError("Please upload a PDF file.")
    if len(content) > MAX_PDF_BYTES:
        raise ValueError("Please upload a PDF under 5 MB.")

    try:
        blocks = _blocks(content)
    except PdfminerException as exc:  # damaged, or password-protected
        raise ValueError("We couldn't open this PDF. It may be damaged or password-protected.") from exc
    text = "\n".join(b[2] for b in sorted(blocks, key=lambda b: (b[0], b[1]))).strip()
    if not text:
        raise ValueError(
            "This PDF has no readable text. It may be a scan; download the report as a PDF from the bureau instead."
        )
    return text


def _blocks(content: bytes) -> list[tuple[int, float, str]]:
    blocks: list[tuple[int, float, str]] = []  # (page number, distance from top, text)
    with pdfplumber.open(BytesIO(content)) as pdf:
        for number, page in enumerate(pdf.pages):
            page = page.filter(_not_watermark)
            tables = page.find_tables()
            outside = page
            for table in tables:
                rows = "\n".join(_row(r) for r in table.extract())
                blocks.append((number, table.bbox[1], rows))
                outside = outside.outside_bbox(table.bbox)
            # Lines like "Account 1 | Account Number: XXXX4821" and the report date sit outside tables.
            for line in outside.extract_text_lines():
                blocks.append((number, line["top"], line["text"]))
    return blocks
