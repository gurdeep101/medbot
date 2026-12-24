"""Compare the AI reading with the labels. Spec: specs/error-report.md"""

from dataclasses import dataclass, field
from pathlib import Path

FIELDS = ("name", "strength", "frequency", "duration", "action")


@dataclass(frozen=True)
class LabelRow:
    document: str
    page: int
    line: int
    name: str | None
    strength: str | None
    frequency: str | None
    duration: str | None
    action: str = "take"
    handwritten: bool = False


@dataclass(frozen=True)
class ReadRow:
    document: str
    page: int
    line: int
    name: str | None
    strength: str | None
    frequency: str | None
    duration: str | None
    action: str = "take"
    flagged: bool = False


@dataclass
class FieldCounts:
    correct: int = 0
    false_alarm: int = 0
    flagged_error: int = 0
    silent_error: int = 0


@dataclass(frozen=True)
class SilentError:
    document: str
    page: int
    line: int
    field: str


@dataclass
class Report:
    fields: dict[str, FieldCounts]
    labelled: int = 0
    missed: int = 0
    extra: int = 0
    read: int = 0
    read_flagged: int = 0
    silent_errors: list[SilentError] = field(default_factory=list)
    not_run: list[str] = field(default_factory=list)


def load_labels(path: Path) -> list[LabelRow]:
    raise NotImplementedError


def build_report(labels: list[LabelRow], reads: list[ReadRow], documents_read: set[str]) -> Report:
    raise NotImplementedError


def upper_bound(errors: int, total: int) -> float:
    raise NotImplementedError


def format_report(report: Report) -> str:
    raise NotImplementedError
