"""Compare the AI reading with the labels. Spec: specs/error-report.md"""

import csv
import math
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from medbot.parsing import same_value

FIELDS = ("name", "strength", "frequency", "duration", "instructions", "action")
COLUMNS = ("document", "page", "line", "handwritten", "name", "strength", "frequency", "duration", "instructions", "action")
UNCLEAR = "UNCLEAR"


@dataclass(frozen=True)
class LabelRow:
    document: str
    page: int
    line: int
    name: str | None
    strength: str | None
    frequency: str | None
    duration: str | None
    instructions: str | None = None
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
    instructions: str | None = None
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


class _ExtraMedicine(SilentError):
    """A medicine that is not on the page. It has no label, so the upper limit leaves it out."""


def _label(cells: list[str]) -> LabelRow:
    if len(cells) != len(COLUMNS):
        raise ValueError("wrong number of columns")
    row = {column: cell.strip() for column, cell in zip(COLUMNS, cells)}
    for column in ("name", "strength", "frequency", "duration", "instructions"):
        if row[column].upper() == UNCLEAR:
            row[column] = UNCLEAR
    if not row["document"] or not row["name"]:
        raise ValueError("document and name are required")
    page, line = int(row["page"]), int(row["line"])
    if page < 1 or line < 1:
        raise ValueError("page and line start at 1")
    handwritten = row["handwritten"].lower()
    if handwritten not in ("yes", "no"):
        raise ValueError("handwritten must be yes or no")
    action = row["action"].lower() or "take"
    if action not in ("take", "stop"):
        raise ValueError("action must be take or stop")
    return LabelRow(
        row["document"], page, line,
        row["name"], row["strength"] or None, row["frequency"] or None, row["duration"] or None,
        row["instructions"] or None, action, handwritten == "yes",
    )


def load_labels(path: Path) -> list[LabelRow]:
    labels, seen = [], set()
    with open(path, encoding="utf-8-sig", newline="") as file:
        rows = csv.reader(file)
        if tuple(next(rows, ())) != COLUMNS:
            raise ValueError("row 1: the column names do not match the template")
        for number, cells in enumerate(rows, start=2):
            if not any(cell.strip() for cell in cells):
                continue
            try:
                label = _label(cells)
                place = (label.document, label.page, label.line)
                if place in seen:
                    raise ValueError("this document, page and line appear twice")
            except ValueError as error:
                # int() quotes its input, which may be a cell in the wrong column
                reason = "page and line must be numbers" if "int()" in str(error) else str(error)
                raise ValueError(f"row {number}: {reason}") from None
            seen.add(place)
            labels.append(label)
    return labels


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, " ".join(a.casefold().split()), " ".join(b.casefold().split())).ratio()


def _pair(labels: list[LabelRow], reads: list[ReadRow]) -> tuple[list[tuple[LabelRow, ReadRow]], list, list]:
    """Pair the rows of one page. Returns the pairs, the missed labels and the extra readings."""
    pairs, labels, reads = [], list(labels), list(reads)

    def take(score):
        candidates = [
            (-value, abs(label.line - read.line), i, j)
            for i, label in enumerate(labels)
            for j, read in enumerate(reads)
            if (value := score(label, read)) is not None
        ]
        used_labels, used_reads = set(), set()
        for *_, i, j in sorted(candidates):
            if i not in used_labels and j not in used_reads:
                used_labels.add(i)
                used_reads.add(j)
                pairs.append((labels[i], reads[j]))
        labels[:] = [label for i, label in enumerate(labels) if i not in used_labels]
        reads[:] = [read for j, read in enumerate(reads) if j not in used_reads]

    def named(label, read):
        return label.name != UNCLEAR and read.name is not None

    take(lambda label, read: 1 if named(label, read) and same_value("name", label.name, read.name) else None)
    take(lambda label, read: ratio if named(label, read) and (ratio := _similarity(label.name, read.name)) >= 0.6 else None)
    take(lambda label, read: 1 if not named(label, read) and label.line == read.line else None)
    return pairs, labels, reads


def build_report(labels: list[LabelRow], reads: list[ReadRow], documents_read: set[str]) -> Report:
    labelled_documents = {label.document for label in labels}
    compared = labelled_documents & documents_read
    labels = [label for label in labels if label.document in compared]
    reads = [read for read in reads if read.document in compared]
    report = Report(
        fields={name: FieldCounts() for name in FIELDS},
        labelled=len(labels),
        read=len(reads),
        read_flagged=sum(read.flagged for read in reads),
        not_run=sorted(labelled_documents - documents_read),
    )
    for document, page in sorted({(row.document, row.page) for row in [*labels, *reads]}):
        pairs, missed, extra = _pair(
            [row for row in labels if (row.document, row.page) == (document, page)],
            [row for row in reads if (row.document, row.page) == (document, page)],
        )
        report.missed += len(missed)
        report.extra += len(extra)
        for label, read in pairs:
            for name in FIELDS:
                expected, got = getattr(label, name), getattr(read, name)
                unclear = expected == UNCLEAR
                right = read.flagged and got is None if unclear else same_value(name, expected, got)
                counts = report.fields[name]
                if right and read.flagged and not unclear:
                    counts.false_alarm += 1
                elif right:
                    counts.correct += 1
                elif read.flagged:
                    counts.flagged_error += 1
                else:
                    counts.silent_error += 1
                    report.silent_errors.append(SilentError(document, page, label.line, name))
        report.silent_errors += [SilentError(document, page, label.line, "medicine") for label in missed]
        report.silent_errors += [_ExtraMedicine(document, page, read.line, "medicine") for read in extra if not read.flagged]
    report.silent_errors.sort(key=lambda e: (e.document, e.page, e.line))
    return report


def upper_bound(errors: int, total: int) -> float:
    if errors >= total:
        return 1.0

    def at_most(rate: float) -> float:
        return sum(math.comb(total, k) * rate**k * (1 - rate) ** (total - k) for k in range(errors + 1))

    low, high = 0.0, 1.0
    for _ in range(50):
        middle = (low + high) / 2
        if at_most(middle) > 0.05:
            low = middle
        else:
            high = middle
    return high


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def format_report(report: Report) -> str:
    not_run = ["", "Labelled but not read yet:", *(f"  {name}" for name in report.not_run)] if report.not_run else []
    if not report.labelled:
        return "\n".join(["Nothing compared: no labelled medicine has been read.", *not_run])

    errors = len(report.silent_errors)
    wrong_medicines = len({
        (e.document, e.page, e.line) for e in report.silent_errors if not isinstance(e, _ExtraMedicine)
    })
    summary = f"{_count(errors, 'silent error')} in {_count(report.labelled, 'medicine')}"
    lines = [
        f"FAIL: {summary}" if errors else summary,
        f"95% upper limit for medicines with a silent error: {upper_bound(wrong_medicines, report.labelled):.1%}",
        "",
        f"{'field':<12}{'correct':>9}{'false alarm':>13}{'flagged error':>15}{'silent error':>14}",
        *(
            f"{name:<12}{c.correct:>9}{c.false_alarm:>13}{c.flagged_error:>15}{c.silent_error:>14}"
            for name, c in report.fields.items()
        ),
        "",
        f"Missed: {report.missed}. Extra: {report.extra}. Entries flagged: {report.read_flagged} of {report.read}.",
    ]
    if report.silent_errors:
        lines += ["", "Silent errors:"]
        lines += [f"  {e.document}, page {e.page}, line {e.line}: {e.field}" for e in report.silent_errors]
    return "\n".join([*lines, *not_run])
