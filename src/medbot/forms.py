"""Checks on typed text that several pages need. Spec: specs/family.md"""

import re

from starlette.exceptions import HTTPException


def needed(text: str, message: str) -> str:
    if not text.strip():
        raise HTTPException(400, message)
    return text.strip()


def optional(text: str) -> str | None:
    return text.strip() or None


def chosen_person(text: str, people) -> int:
    """A choice may be left out only if there is one person. The app never picks one of several."""
    text = text.strip()
    if not text and len(people) == 1:
        return people[0]["id"]
    if re.fullmatch(r"[0-9]{1,9}", text) and int(text) in {person["id"] for person in people}:
        return int(text)
    raise HTTPException(400, "Choose whose paper this is.")
