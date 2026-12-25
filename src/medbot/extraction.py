"""Send one prescription to Claude and return a checked reading. Spec: specs/extraction.md"""

import base64
from dataclasses import dataclass

import anthropic

from medbot.extraction_schema import ReadPrescription
from medbot.prompt import PROMPT
from medbot.validation import blank_unclear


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
    file_block = {
        "type": "document" if media_type == "application/pdf" else "image",
        "source": {"type": "base64", "media_type": media_type, "data": base64.standard_b64encode(data).decode()},
    }
    try:
        response = client.messages.parse(
            model=model,
            max_tokens=16000,
            output_format=ReadPrescription,
            output_config={"effort": effort},
            messages=[{"role": "user", "content": [file_block, {"type": "text", "text": PROMPT}]}],
        )
    except ValueError:
        # Includes pydantic's ValidationError, which quotes the page: drop the cause
        raise ExtractionFailed("invalid_answer") from None
    except anthropic.APIError:
        raise ExtractionFailed("api_error") from None

    if response.stop_reason != "end_turn":
        raise ExtractionFailed(str(response.stop_reason))
    if response.parsed_output is None:
        raise ExtractionFailed("empty")
    return ExtractionResult(
        blank_unclear(response.parsed_output),
        response.model,
        response.usage.input_tokens,
        response.usage.output_tokens,
    )
