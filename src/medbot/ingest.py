"""Accept a file, keep the original, prepare a copy for reading. Spec: specs/ingest.md"""

import io

from PIL import Image, ImageOps

MAX_BYTES = 20_000_000
LONG_EDGE = 2576
_HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1"}


class UnsupportedFile(Exception):
    """The message is shown to the person. It must say what to do next."""


def identify(data: bytes) -> str:
    if not data:
        raise UnsupportedFile("The file is empty. Choose the file again.")
    if len(data) > MAX_BYTES:
        raise UnsupportedFile("The file is over 20 MB. Take a smaller photo or split the PDF.")
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data[4:8] == b"ftyp" and data[8:12] in _HEIC_BRANDS:
        raise UnsupportedFile("This is a HEIC photo. Export it as JPEG and upload that.")
    raise UnsupportedFile("This file type cannot be read. Upload a JPEG, PNG, WebP or PDF.")


def prepare_for_reading(data: bytes, media_type: str) -> tuple[bytes, str]:
    if media_type == "application/pdf":
        return data, media_type
    try:
        upright = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGBA")
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise UnsupportedFile("The image is damaged or too large. Take the photo again.") from None
    # A new image carries no metadata. White behind it, or transparent areas turn black.
    clean = Image.new("RGB", upright.size, "white")
    clean.paste(upright, mask=upright)
    clean.thumbnail((LONG_EDGE, LONG_EDGE))
    out = io.BytesIO()
    clean.save(out, "JPEG", quality=92)
    return out.getvalue(), "image/jpeg"
