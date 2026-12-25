# Extraction

**`extract(data, media_type, client, model, effort) -> ExtractionResult`** makes one call with `client.messages.parse`:

- `model` and `effort` as passed in, with effort in `output_config`
- `max_tokens=16000`, `output_format=ReadPrescription`
- one user message: the file block first (`image`, or `document` for a PDF, base64), then `PROMPT` as text

Send nothing else. The file name and the person's name are not part of the request.

**The answer is used only if `stop_reason` is `end_turn` and `parsed_output` is present.** Then pass it through `blank_unclear`. In every other case raise `ExtractionFailed` with a short code:

| Case | Code |
|---|---|
| Any other `stop_reason` | that stop reason |
| No parsed output | `empty` |
| `pydantic.ValidationError` | `invalid_answer` |
| `anthropic.APIError` and its subclasses | `api_error` |

The code must never contain text from the page. A pydantic error message quotes its input, so raise with `from None`.

The SDK repeats failed connections by itself. Do not add another retry loop. The person repeats a failed reading with a button.

**Record** the model that answered, `PROMPT_VERSION`, the token counts and the full reading as `blank_unclear` returns it. Unclear values are not kept: the person types them from the page.

**Cost:** probably under $0.15 for a one-page prescription at $4 and $20 per million tokens. This is an estimate, not a measurement. Check it in the first real run.
