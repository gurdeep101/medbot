"""Accept a file, keep the original, prepare a copy for reading. Spec: specs/ingest.md"""


class UnsupportedFile(Exception):
    """The message is shown to the person. It must say what to do next."""


def identify(data: bytes) -> str:
    raise NotImplementedError


def prepare_for_reading(data: bytes, media_type: str) -> tuple[bytes, str]:
    raise NotImplementedError
