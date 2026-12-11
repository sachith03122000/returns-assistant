"""Rule-based date expression parser, resolved against a fixed reference date.

Supports: today / tomorrow / day after tomorrow, weekday names (optionally with this/next/coming),
'in N days', '14 dec', '14th december', 'dec 14', ISO '2026-12-14', '14/12' and '14/12/2026'.
'Friday' and 'next Friday' both mean the first Friday strictly after the reference date
(documented simplification; see report, Limitations).
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

WEEKDAYS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thurs": 3, "friday": 4, "fri": 4, "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}
MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4,
    "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9,
    "sep": 9, "sept": 9, "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}
_MON = "|".join(sorted(MONTHS, key=len, reverse=True))
_WD = "|".join(sorted(WEEKDAYS, key=len, reverse=True))


@dataclass
class DateParse:
    value: date | None
    raw: str
    valid: bool


def _future_year(today: date, month: int, day: int) -> date:
    d = date(today.year, month, day)
    return d if d >= today else date(today.year + 1, month, day)


def parse_date(text: str, today: date) -> DateParse | None:
    """Return the first date expression in `text` (already normalised), or None if there is none."""
    t = text
    m = re.search(r"\bday after tomorrow\b", t)
    if m:
        return DateParse(today + timedelta(days=2), m.group(0), True)
    m = re.search(r"\btomorrow\b", t)
    if m:
        return DateParse(today + timedelta(days=1), m.group(0), True)
    m = re.search(r"\btoday\b", t)
    if m:
        return DateParse(today, m.group(0), True)
    m = re.search(r"\bin (\d{1,2}) days?\b", t)
    if m:
        return DateParse(today + timedelta(days=int(m.group(1))), m.group(0), True)

    # ISO yyyy-mm-dd
    m = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t)
    if m:
        return _safe(lambda: date(int(m.group(1)), int(m.group(2)), int(m.group(3))), m.group(0))
    # dd/mm(/yyyy) or dd-mm-yyyy
    m = re.search(r"\b(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{4}))?\b", t)
    if m and not re.search(r"\b(ord|ret)[-\s]?\d", t[max(0, m.start() - 4):m.end()]):
        d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        if y:
            return _safe(lambda: date(int(y), mo, d), m.group(0))
        return _safe(lambda: _future_year(today, mo, d), m.group(0))
    # 14 dec / 14th of december
    m = re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({_MON})\b", t)
    if m:
        return _safe(lambda: _future_year(today, MONTHS[m.group(2)], int(m.group(1))), m.group(0))
    # dec 14 / december 14th
    m = re.search(rf"\b({_MON}) (\d{{1,2}})(?:st|nd|rd|th)?\b", t)
    if m:
        return _safe(lambda: _future_year(today, MONTHS[m.group(1)], int(m.group(2))), m.group(0))
    # weekday names
    m = re.search(rf"\b(?:(this|next|coming) )?({_WD})\b", t)
    if m:
        target = WEEKDAYS[m.group(2)]
        delta = (target - today.weekday()) % 7 or 7
        return DateParse(today + timedelta(days=delta), m.group(0), True)
    return None


def _safe(fn, raw: str) -> DateParse:
    try:
        return DateParse(fn(), raw, True)
    except ValueError:
        return DateParse(None, raw, False)
