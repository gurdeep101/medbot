import base64
from types import SimpleNamespace

import pytest
from conftest import medicine, prescription
from pydantic import ValidationError

from medbot.extraction import ExtractionFailed, extract
from medbot.extraction_schema import ReadPrescription
from medbot.prompt import PROMPT


class FakeClient:
    """Stands in for anthropic.Anthropic(). No test may call the real API."""

    def __init__(self, reading=None, stop_reason="end_turn", error=None):
        self.reading, self.stop_reason, self.error, self.calls = reading, stop_reason, error, []
        self.messages = SimpleNamespace(parse=self.parse)

    def parse(self, **request):
        self.calls.append(request)
        if self.error:
            raise self.error
        return SimpleNamespace(
            stop_reason=self.stop_reason, parsed_output=self.reading, model="model-that-answered",
            usage=SimpleNamespace(input_tokens=10, output_tokens=20),
        )


def run(client, data=b"abc", media_type="image/jpeg"):
    return extract(data, media_type, client, model="m", effort="medium")


def test_result():
    result = run(FakeClient(prescription(medicine())))
    assert result.reading.medicines[0].name == "Zyntrol"
    assert (result.model, result.input_tokens, result.output_tokens) == ("model-that-answered", 10, 20)


@pytest.mark.parametrize("media_type, block", [("image/jpeg", "image"), ("application/pdf", "document")])
def test_request(media_type, block):
    client = FakeClient(prescription(medicine()))
    run(client, media_type=media_type)
    [request] = client.calls
    assert request["model"] == "m"
    assert request["output_format"] is ReadPrescription
    assert request["output_config"] == {"effort": "medium"}
    assert request["max_tokens"] >= 16000
    [message] = request["messages"]
    file_block, text_block = message["content"]
    assert file_block == {"type": block, "source": {
        "type": "base64", "media_type": media_type, "data": base64.standard_b64encode(b"abc").decode()}}
    assert text_block == {"type": "text", "text": PROMPT}


def test_unclear_values_are_blanked():
    result = run(FakeClient(prescription(medicine(unclear_fields=["strength"]))))
    assert result.reading.medicines[0].strength is None


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal", "schema_enforcement_failed", "something_new"])
def test_incomplete_answer_is_never_used(stop_reason):
    with pytest.raises(ExtractionFailed) as e:
        run(FakeClient(prescription(medicine()), stop_reason=stop_reason))
    assert e.value.code == stop_reason


def test_empty_answer_is_a_failure():
    with pytest.raises(ExtractionFailed) as e:
        run(FakeClient(None))
    assert e.value.code == "empty"


def test_cut_off_json_is_a_failure_without_document_text():
    try:
        ReadPrescription.model_validate_json('{"doctor_name": "Dr Made Up"')
    except ValidationError as error:
        client = FakeClient(error=error)
    with pytest.raises(ExtractionFailed) as e:
        run(client)
    assert e.value.code == "invalid_answer"
    assert "Made Up" not in str(e.value)


def test_api_error_is_a_failure():
    import anthropic
    import httpx2

    error = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://example.invalid"))
    with pytest.raises(ExtractionFailed) as e:
        run(FakeClient(error=error))
    assert e.value.code == "api_error"
