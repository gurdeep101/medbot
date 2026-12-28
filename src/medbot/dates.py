"""Dates as people type and see them. Spec: specs/review.md"""

import re
from datetime import date

from medbot.parsing import parse_indian_date


def typed_date(text: str) -> date | None:
    """None for anything else, also for all-number dates that could be read two ways."""
    text = text.strip()
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None
    if re.fullmatch(r"[0-9]{1,2}[ -][A-Za-z]+[.]?[ -][0-9]{4}", text):
        return parse_indian_date(text)
    return None


def show_date(stored: str | None) -> str:
    """05 MAR 2026: a month in letters cannot be mistaken for the day."""
    try:
        return date.fromisoformat(stored).strftime("%d %b %Y").upper()
    except (TypeError, ValueError):
        return stored or ""


def age_on(born: str | None, today: date) -> int | None:
    if born is None:
        return None
    birth = date.fromisoformat(born)
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
