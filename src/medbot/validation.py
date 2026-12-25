"""Layers 1 and 2. They flag. They never correct. Spec: specs/validation.md"""

import re
from collections import Counter
from dataclasses import dataclass
from datetime import date

from medbot.extraction_schema import ReadMedicine, ReadPrescription
from medbot.parsing import Frequency, Strength, parse_duration, parse_frequency, parse_indian_date, parse_strength

_FIELDS = ("name", "strength", "frequency", "duration", "instructions")
_PARSERS = {"strength": parse_strength, "frequency": parse_frequency, "duration": parse_duration}
_UPPER_LIMITS = {"mg": 2000, "g": 10, "mcg": 2000}
_EYE = re.compile(r"(?<![a-z])(?:eye|e/d)(?![a-z])")

# What may stand right before or after a number and make it part of a longer one
_NUMBER_BEFORE = re.compile(r"(?:[0-9\u00bd][.,/]|[0-9\u00bd]\s*[-+\u2013]\s*|(?<![^\W\d_])[.,])$")
_NUMBER_AFTER = re.compile(r"[.,/][0-9\u00bd]|\s*[-+\u2013]\s*[0-9\u00bd]")
# A combination of which only one part was copied
_JOINED_BEFORE = re.compile(r"[0-9a-z%\u00bd]\s*[+/]\s*$")
_JOINED_AFTER = re.compile(r"\s*[+/]")

_MESSAGES = {
    "unclear": "Check the {field}: it could not be read with certainty",
    "missing": "Check the {field}: none was found",
    "not_in_line": "Check the {field}: it does not match the copied line",
    "not_understood": "Check the {field}: the way it is written is not recognised",
    "duplicate": "Check the name: it appears more than once",
    "implausible": "Check the {field}: it may have been misread",
    "times_per_day_disagrees": "Check the frequency: two readings of it do not agree",
    "od_may_mean_right_eye": "Check the frequency: on an eye medicine the short form may mean the right eye",
    "not_take": "Check this line: it may be crossed out or say to stop",
    "in_future": "Check the date: it is later than today",
    "no_medicines": "Check the page: no medicines were found",
}


@dataclass(frozen=True)
class Flag:
    field: str
    code: str
    message: str


def _flag(field: str, code: str) -> Flag:
    return Flag(field, code, _MESSAGES[code].format(field="comments" if field == "instructions" else field))


def blank_unclear(reading: ReadPrescription) -> ReadPrescription:
    copy = reading.model_copy(deep=True)
    for medicine in copy.medicines:
        for field in medicine.unclear_fields:
            setattr(medicine, field, None)
        if "frequency" in medicine.unclear_fields:
            medicine.times_per_day = None
    return copy


def _is_digit(char: str) -> bool:
    return char in "0123456789\u00bd"


def _cut_out(line: str, start: int, end: int) -> bool:
    """True if line[start:end] is only a piece of a longer word or number."""
    before, after = line[:start], line[end:]
    first, last = line[start], line[end - 1]
    # Not checked before a name: "T/" in front of one is ordinary writing
    if _JOINED_AFTER.match(after) or (_is_digit(first) and _JOINED_BEFORE.search(before)):
        return True
    if first.isalpha() and before[-1:].isalpha():
        return True
    if last.isalpha() and after[:1].isalpha():
        return True
    if _is_digit(first) and (_is_digit(before[-1:] or " ") or _NUMBER_BEFORE.search(before)):
        return True
    return _is_digit(last) and (_is_digit(after[:1] or " ") or bool(_NUMBER_AFTER.match(after)))


def _in_line(value: str, line: str) -> bool:
    line = line.casefold()
    characters = "".join(value.casefold().split())
    pattern = re.compile(r"\s*".join(map(re.escape, characters)))
    for start in range(len(line)):
        match = pattern.match(line, start)
        if match and not _cut_out(line, start, match.end()):
            return True
    return False


def _implausible(parsed: Strength | Frequency) -> bool:
    if isinstance(parsed, Strength):
        return any(n == 0 or n > _UPPER_LIMITS.get(unit, n) for n, unit in parsed.parts)
    return (parsed.times_per_day or 0) > 6 or any(slot > 4 for slot in parsed.slots or ())


def _normalise(name: str) -> str:
    return " ".join(name.casefold().split())


def _is_od_on_eye_medicine(medicine: ReadMedicine) -> bool:
    if _normalise(medicine.frequency) not in ("od", "o.d."):
        return False
    written = (medicine.form, medicine.instructions, medicine.line_text)
    return any(_EYE.search(text.casefold()) for text in written if text)


def _check_medicine(medicine: ReadMedicine, names: Counter) -> list[Flag]:
    flags = []
    for field in _FIELDS:
        value = getattr(medicine, field)
        if field in medicine.unclear_fields:
            flags.append(_flag(field, "unclear"))
            continue
        if value is None or not value.strip():
            if field not in ("duration", "instructions"):
                flags.append(_flag(field, "missing"))
            continue
        if not _in_line(value, medicine.line_text):
            flags.append(_flag(field, "not_in_line"))
        if field == "name":
            if names[_normalise(value)] > 1:
                flags.append(_flag(field, "duplicate"))
            continue
        if field == "instructions":
            continue
        parsed = _PARSERS[field](value)
        if parsed is None:
            flags.append(_flag(field, "not_understood"))
            continue
        if field != "duration" and _implausible(parsed):
            flags.append(_flag(field, "implausible"))
        if field == "frequency":
            if parsed.times_per_day != medicine.times_per_day:
                flags.append(_flag(field, "times_per_day_disagrees"))
            if _is_od_on_eye_medicine(medicine):
                flags.append(_flag(field, "od_may_mean_right_eye"))
    if medicine.action != "take":
        flags.append(_flag("action", "not_take"))
    return flags


def check_medicines(reading: ReadPrescription) -> list[list[Flag]]:
    names = Counter(_normalise(m.name) for m in reading.medicines if m.name)
    return [_check_medicine(medicine, names) for medicine in reading.medicines]


def check_document(reading: ReadPrescription, today: date) -> list[Flag]:
    flags = []
    if reading.date_unclear:
        flags.append(_flag("date", "unclear"))
    elif not reading.date_text:
        flags.append(_flag("date", "missing"))
    elif (written := parse_indian_date(reading.date_text)) is None:
        flags.append(_flag("date", "not_understood"))
    elif written > today:
        flags.append(_flag("date", "in_future"))
    if not reading.medicines:
        flags.append(_flag("document", "no_medicines"))
    return flags
