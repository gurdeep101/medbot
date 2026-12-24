"""Turn written text into values that code can compare. Spec: specs/validation.md"""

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


def parse_frequency(text: str) -> Frequency | None:
    raise NotImplementedError


def parse_strength(text: str) -> Strength | None:
    raise NotImplementedError


def parse_duration(text: str) -> Duration | None:
    raise NotImplementedError


def parse_indian_date(text: str) -> date | None:
    raise NotImplementedError


def same_value(field: str, a: str | None, b: str | None) -> bool:
    raise NotImplementedError
