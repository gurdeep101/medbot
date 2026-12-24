import io

import pytest
from conftest import image_bytes
from PIL import Image

from medbot.ingest import UnsupportedFile, identify, prepare_for_reading


@pytest.mark.parametrize("data, expected", [
    (image_bytes("JPEG"), "image/jpeg"), (image_bytes("PNG"), "image/png"),
    (image_bytes("WEBP"), "image/webp"), (b"%PDF-1.7\n...", "application/pdf"),
])
def test_type_comes_from_the_content(data, expected):
    assert identify(data) == expected


@pytest.mark.parametrize("data, hint", [
    (b"", "empty"), (b"hello", "JPEG"), (b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00", "HEIC"),
    (b"\xff\xd8\xff" + b"0" * 20_000_001, "20 MB"),
])
def test_unusable_file_says_what_to_do(data, hint):
    with pytest.raises(UnsupportedFile, match=hint):
        identify(data)


def test_damaged_image_is_refused():
    with pytest.raises(UnsupportedFile):
        prepare_for_reading(b"\xff\xd8\xff" + b"0" * 100, "image/jpeg")


def test_sideways_phone_photo_is_turned_upright():
    data, media_type = prepare_for_reading(image_bytes(size=(400, 300), orientation=6), "image/jpeg")
    assert Image.open(io.BytesIO(data)).size == (300, 400)
    assert media_type == "image/jpeg"


def test_large_photo_is_reduced_and_small_photo_is_not_enlarged():
    large, _ = prepare_for_reading(image_bytes(size=(4000, 3000)), "image/jpeg")
    assert max(Image.open(io.BytesIO(large)).size) == 2576
    small, _ = prepare_for_reading(image_bytes(size=(300, 400)), "image/jpeg")
    assert Image.open(io.BytesIO(small)).size == (300, 400)


def test_location_is_removed_from_the_copy():
    out = io.BytesIO()
    exif = Image.Exif()
    exif.get_ifd(0x8825)[1] = "N"
    exif[0x010F] = "PhoneMaker"
    Image.new("RGB", (50, 50)).save(out, "JPEG", exif=exif)
    data, _ = prepare_for_reading(out.getvalue(), "image/jpeg")
    assert not dict(Image.open(io.BytesIO(data)).getexif())


def test_pdf_is_unchanged():
    assert prepare_for_reading(b"%PDF-1.7\nx", "application/pdf") == (b"%PDF-1.7\nx", "application/pdf")
