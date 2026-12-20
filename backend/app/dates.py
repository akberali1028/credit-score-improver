from calendar import monthrange
from datetime import date


def shift_months(d: date, n: int) -> date:
    """date(2026, 12, 15), -6 -> date(2026, 6, 15). Clamps the day (Mar 31 - 1 month -> Feb 28)."""
    years, month0 = divmod(d.month - 1 + n, 12)
    year, month = d.year + years, month0 + 1
    return d.replace(year=year, month=month, day=min(d.day, monthrange(year, month)[1]))


def months_back(month: str, report_date: date) -> int:
    """How many months before the report's month: ("2026-08", 15 Dec 2026) -> 4."""
    y, m = map(int, month.split("-"))
    return (report_date.year * 12 + report_date.month) - (y * 12 + m)


def month_name(month: str) -> str:
    """"2026-08" -> "Aug 2026"."""
    y, m = map(int, month.split("-"))
    return date(y, m, 1).strftime("%b %Y")
