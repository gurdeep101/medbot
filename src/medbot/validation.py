"""Layers 1 and 2. They flag. They never correct. Spec: specs/validation.md"""

from dataclasses import dataclass
from datetime import date

from medbot.extraction_schema import ReadPrescription


@dataclass(frozen=True)
class Flag:
    field: str
    code: str
    message: str


def blank_unclear(reading: ReadPrescription) -> ReadPrescription:
    raise NotImplementedError


def check_medicines(reading: ReadPrescription) -> list[list[Flag]]:
    raise NotImplementedError


def check_document(reading: ReadPrescription, today: date) -> list[Flag]:
    raise NotImplementedError
