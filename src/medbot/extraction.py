"""Send one prescription to Claude and return a checked reading. Spec: specs/extraction.md"""

from dataclasses import dataclass

from medbot.extraction_schema import ReadPrescription


class ExtractionFailed(Exception):
    """code is short and safe to store. It never contains text from the document."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ExtractionResult:
    reading: ReadPrescription
    model: str
    input_tokens: int
    output_tokens: int


def extract(data: bytes, media_type: str, client, model: str, effort: str) -> ExtractionResult:
    raise NotImplementedError
