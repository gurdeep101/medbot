"""Every patient, doctor and medicine here is made up. Never add real records to this folder."""

import io
from datetime import date

import pytest
from PIL import Image

from medbot.extraction_schema import ReadMedicine, ReadPrescription

TODAY = date(2026, 12, 24)


def medicine(**changes) -> ReadMedicine:
    values = dict(
        source_page=1, line=1, line_text="Tab Zyntrol 500 mg 1-0-1 x 5 days after food",
        name="Zyntrol", strength="500 mg", form="Tab", frequency="1-0-1", times_per_day=2,
        duration="5 days", instructions="after food", action="take", unclear_fields=[],
    )
    values.update(changes)
    if "line_text" in changes and "instructions" not in changes:
        values["instructions"] = None
    if "line_text" not in changes:
        written = [values["form"], values["name"], values["strength"], values["frequency"], values["duration"], values["instructions"]]
        values["line_text"] = " ".join(v for v in written if v) or "[?]"
    return ReadMedicine(**values)


def prescription(*medicines, **changes) -> ReadPrescription:
    values = dict(date_text="05/12/2026", date_unclear=False, doctor_name="Dr Made Up", medicines=list(medicines))
    values.update(changes)
    return ReadPrescription(**values)


def image_bytes(fmt="JPEG", size=(300, 400), orientation=None) -> bytes:
    out = io.BytesIO()
    image = Image.new("RGB", size, "white")
    exif = Image.Exif()
    if orientation:
        exif[0x0112] = orientation
    image.save(out, fmt, exif=exif)
    return out.getvalue()


@pytest.fixture
def jpeg() -> bytes:
    return image_bytes()
