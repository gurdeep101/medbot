"""Turn written text into values that code can compare. Spec: specs/validation.md"""

import re
from dataclasses import dataclass
from datetime import date
from typing import Literal


@dataclass(frozen=True)
class Frequency:
    kind: Literal["daily", "as_needed", "once", "interval"]
    times_per_day: int | None = None
    slots: tuple[float, ...] | None = None
    every_days: int | None = None


@dataclass(frozen=True)
class Strength:
    parts: tuple[tuple[float, str], ...]
    per: tuple[float, str] | None = None


@dataclass(frozen=True)
class Duration:
    days: int | None = None
    ongoing: bool = False


def _normalise(text: str) -> str:
    return " ".join(text.casefold().split())


def _short_forms(word: str) -> tuple[str, str]:
    """A full stop after every letter or none."""
    return word, "".join(letter + "." for letter in word)


_BEDTIME = Frequency("daily", times_per_day=1, slots=(0, 0, 1))

_FREQUENCY_WORDS = {
    form: meaning
    for forms, meaning in (
        ((*_short_forms("od"), "once a day", "once daily"), Frequency("daily", times_per_day=1)),
        ((*_short_forms("bd"), *_short_forms("bid"), "twice a day"), Frequency("daily", times_per_day=2)),
        ((*_short_forms("tds"), *_short_forms("tid"), "three times a day"), Frequency("daily", times_per_day=3)),
        ((*_short_forms("qid"), *_short_forms("qds")), Frequency("daily", times_per_day=4)),
        ((*_short_forms("hs"), "at bedtime"), _BEDTIME),
        (("once a week", "once weekly", "weekly", "weekly once"), Frequency("interval", every_days=7)),
        (("alternate days", "alternate day", "every other day"), Frequency("interval", every_days=2)),
        ((*_short_forms("sos"), *_short_forms("prn"), "as needed"), Frequency("as_needed")),
        (("stat", "stat."), Frequency("once")),
    )
    for form in forms
}

_HOURS = "(4|6|8|12|24)"
_EVERY_HOURS = re.compile(rf"every {_HOURS} ?(?:hours|hrs)|{_HOURS} ?(?:hourly|hrly)|q{_HOURS}h")

_SLOT_VALUES = {**{str(n): n for n in range(10)}, "1/2": 0.5, "\u00bd": 0.5, "0.5": 0.5}
_SLOT = "(?:1/2|0[.]5|[0-9]|\u00bd)"
# The backreference refuses mixed separators such as 1-0+1
_SLOTS = re.compile(rf"{_SLOT} ?([-+\u2013]) ?{_SLOT}(?: ?\1 ?{_SLOT}){{1,2}}")

# No leading zero and no bare ".5": both are easily misread
_NUMBER = r"(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|(?:0|[1-9][0-9]*)(?:[.][0-9]+)?)"
# casefold turns the micro sign into the Greek letter mu
_UNITS = {"gm": "g", "\u03bcg": "mcg"}
_STRENGTH_PART = rf"({_NUMBER}) ?(mg|gm|g|mcg|\u03bcg|iu|%)"
_PART = re.compile(_STRENGTH_PART)
_PER_VOLUME = re.compile(rf"{_STRENGTH_PART}(?: ?/ ?(?:({_NUMBER}) ?)?ml| per ({_NUMBER}) ?ml)")


def _number(text: str) -> float:
    return float(text.replace(",", ""))


_ONGOING = {"continue", "cont.", "to continue", "ongoing"}
_NUMBER_WORDS = {
    word: n
    for n, word in enumerate(
        "one two three four five six seven eight nine ten eleven twelve".split(), start=1
    )
}
_DAYS_IN = {"d": 1, "w": 7, "m": 30}
_DURATION = re.compile(
    rf"(?:x ?|\u00d7 ?|for )?(?:([1-9][0-9]{{0,4}}) ?|({'|'.join(_NUMBER_WORDS)}) )(days?|d|weeks?|months?)"
)

_MONTH_NAMES = "january february march april may june july august september october november december".split()
_MONTHS = {
    form: n for n, name in enumerate(_MONTH_NAMES, start=1) for form in (name, name[:3])
} | {"sept": 9}
_DAY = "(?P<day>[0-9]{1,2})"
_MONTH = rf"(?P<month>{'|'.join(_MONTHS)})[.]?"
_YEAR = "(?P<year>[0-9]{4}|[0-9]{2})"
_DATES = tuple(
    re.compile(pattern)
    for pattern in (
        rf"{_DAY} ?(?P<sep>[-/.]) ?(?P<month>[0-9]{{1,2}}) ?(?P=sep) ?{_YEAR}",
        rf"(?P<year>[0-9]{{4}})-(?P<month>[0-9]{{1,2}})-{_DAY}",
        rf"{_DAY}(?P<suffix>st|nd|rd|th)? {_MONTH} {_YEAR}",
        rf"{_DAY}-{_MONTH}-{_YEAR}",
        rf"{_MONTH} {_DAY},? {_YEAR}",
    )
)


def _ordinal_suffix(day: int) -> str:
    if day in (11, 12, 13):
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")


def parse_frequency(text: str) -> Frequency | None:
    text = _normalise(text)
    if text in _FREQUENCY_WORDS:
        return _FREQUENCY_WORDS[text]
    if match := _EVERY_HOURS.fullmatch(text):
        hours = int(next(group for group in match.groups() if group))
        return Frequency("daily", times_per_day=24 // hours)
    if _SLOTS.fullmatch(text):
        slots = tuple(_SLOT_VALUES[token] for token in re.findall(_SLOT, text))
        if any(slots):
            return Frequency("daily", times_per_day=sum(slot > 0 for slot in slots), slots=slots)
    return None


def parse_strength(text: str) -> Strength | None:
    text = _normalise(text).removesuffix(".")
    if match := _PER_VOLUME.fullmatch(text):
        number, unit, after_slash, after_per = match.groups()
        volume = _number(after_slash or after_per or "1")
        if not volume:
            return None
        return Strength(((_number(number), _UNITS.get(unit, unit)),), per=(volume, "ml"))
    parts = []
    for piece in re.split(r" ?[+/] ?", text):
        match = _PART.fullmatch(piece)
        if not match:
            return None
        number, unit = match.groups()
        parts.append((_number(number), _UNITS.get(unit, unit)))
    return Strength(tuple(parts))


def parse_duration(text: str) -> Duration | None:
    text = _normalise(text)
    if text in _ONGOING:
        return Duration(ongoing=True)
    match = _DURATION.fullmatch(text)
    if not match:
        return None
    digits, word, unit = match.groups()
    count = int(digits) if digits else _NUMBER_WORDS[word]
    if count == 1 and unit.endswith("s"):
        return None
    return Duration(days=count * _DAYS_IN[unit[0]])


def parse_indian_date(text: str) -> date | None:
    text = _normalise(text)
    for pattern in _DATES:
        if match := pattern.fullmatch(text):
            break
    else:
        return None
    found = match.groupdict()
    day = int(found["day"])
    if found.get("suffix") and found["suffix"] != _ordinal_suffix(day):
        return None
    month = found["month"]
    year = int(found["year"])
    try:
        return date(
            year + 2000 if len(found["year"]) == 2 else year,
            int(month) if month.isdigit() else _MONTHS[month],
            day,
        )
    except ValueError:
        return None


def same_value(field: str, a: str | None, b: str | None) -> bool:
    if a is None or b is None:
        return a is b
    if parse := _PARSERS.get(field):
        first, second = parse(a), parse(b)
        if first is not None and second is not None:
            return first == second
    return _normalise(a) == _normalise(b)


_PARSERS = {"strength": parse_strength, "frequency": parse_frequency, "duration": parse_duration}
