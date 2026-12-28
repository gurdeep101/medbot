"""Many files, sorted before anything is sent. Spec: specs/upload.md"""

import io
import re
import sqlite3

import pytest
from conftest import image_bytes, medicine
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from test_6_review_app import Browser
from test_7_migrations import old_database

from medbot.db import connect


def pdf_bytes(pages=5, first=101) -> bytes:
    """Page 1 is 101 wide, page 2 is 102 wide: a page can be recognised later."""
    out, writer = io.BytesIO(), PdfWriter()
    for n in range(pages):
        writer.add_blank_page(first + n, 200)
    writer.write(out)
    return out.getvalue()


def widths(data) -> list[int]:
    return [int(p.mediabox.width) for p in PdfReader(io.BytesIO(data)).pages]


def picture(size=(300, 400), quality=90, shift=0) -> bytes:
    image = Image.new("RGB", (300, 400), "white")
    draw = ImageDraw.Draw(image)
    for n in range(8):
        left = 20 + (n * 67 + shift) % 180
        draw.rectangle([left, 20 + n * 45, left + 70, 45 + n * 45], fill="black")
    out = io.BytesIO()
    image.resize(size).save(out, "JPEG", quality=quality)
    return out.getvalue()


class Uploads(Browser):
    def __init__(self, tmp_path, *medicines):
        super().__init__(tmp_path, *medicines)
        self.sent = []
        read = self.reader.__call__

        def remember(data, media_type):
            self.sent.append((data, media_type))
            return read(data, media_type)
        from medbot.app import create_app
        from medbot.config import Settings
        from fastapi.testclient import TestClient
        self.http = TestClient(create_app(Settings(data_dir=tmp_path), remember), base_url="http://127.0.0.1")

    def add(self, *files, person="1"):
        return self.http.post("/upload", data={"person_id": person},
                              files=[("files", (name, data)) for name, data in files])

    def paper(self, file=1, **values):
        form = {"person_id": "1", "kind": "prescription", "title": "Paper", "date": "05 DEC 2026", "pages": "1", "may_send": "1"}
        return self.http.post(f"/files/{file}/papers", data=form | values)

    def aside(self, pages, reason, file=1, **more):
        return self.http.post(f"/files/{file}/aside", data={"pages": pages, "reason": reason, **more})

    def rows(self, sql):
        return [tuple(r) for r in connect(self.data_dir).execute(sql).fetchall()]


@pytest.fixture
def b(tmp_path):
    return Uploads(tmp_path, medicine())


def test_many_files_are_stored_and_nothing_is_sent(b):
    r = b.add(("a.jpg", picture()), ("b.pdf", pdf_bytes(3)), ("c.png", image_bytes("PNG")))
    assert r.status_code == 200
    assert re.findall(r'data-result="([\w ]+)"', r.text) == ["stored"] * 3
    assert b.rows("SELECT page_count FROM files ORDER BY id") == [(1,), (3,), (1,)]
    assert b.sent == [] and b.rows("SELECT * FROM documents") == []


def test_one_bad_file_does_not_stop_the_others(b):
    r = b.add(("a.txt", b"hello"), ("b.jpg", picture()), ("c.pdf", b"%PDF-1.7 broken"), ("d.jpg", picture()))
    assert re.findall(r'data-result="([\w ]+)"', r.text) == ["refused", "stored", "refused", "already here"]
    assert "JPEG" in r.text
    assert len(b.rows("SELECT * FROM files")) == 1


def test_a_locked_pdf_says_what_to_do(b):
    out, writer = io.BytesIO(), PdfWriter()
    writer.add_blank_page(100, 200)
    writer.encrypt("secret", algorithm="RC4-128")
    writer.write(out)
    r = b.add(("a.pdf", out.getvalue()))
    assert 'data-result="refused"' in r.text and "password" in r.text


def test_the_person_is_needed_when_there_are_two(b):
    b.http.post("/people", data={"name": "Second Made Up"})
    assert b.add(("a.jpg", picture()), person="").status_code == 400
    assert b.rows("SELECT * FROM files") == []


def test_unsorted_pages_are_counted_on_the_first_page(b):
    b.add(("b.pdf", pdf_bytes(3)))
    assert 'data-unsorted="3"' in b.http.get("/").text
    b.paper(pages="1-2")
    assert 'data-unsorted="1"' in b.http.get("/").text
    b.aside("3", "blank")
    assert "data-unsorted" not in b.http.get("/").text


def test_one_pdf_becomes_two_papers_that_show_only_their_own_pages(b):
    b.add(("b.pdf", pdf_bytes(5)))
    b.paper(pages="1-2", title="First")
    b.paper(pages="3,5", title="Second", kind="lab_report")
    assert widths(b.http.get("/documents/1/file").content) == [101, 102]
    assert widths(b.http.get("/documents/2/file").content) == [103, 105]


def test_only_the_pages_of_the_paper_are_sent_and_only_when_asked(b):
    b.add(("b.pdf", pdf_bytes(5)))
    b.paper(pages="2-3")
    assert b.sent == []
    assert b.http.post("/documents/1/extract").status_code == 200
    [(data, media_type)] = b.sent
    assert media_type == "application/pdf" and widths(data) == [102, 103]


def test_a_whole_file_is_shown_byte_for_byte(b):
    b.add(("b.pdf", original := pdf_bytes(2)), ("a.jpg", photo := picture()))
    b.paper(pages="1-2")
    b.paper(file=2)
    assert b.http.get("/documents/1/file").content == original
    assert b.http.get("/documents/2/file").content == photo


def test_two_photos_become_one_paper_in_the_chosen_order(b):
    b.add(("a.jpg", image_bytes(size=(300, 400))), ("b.jpg", image_bytes(size=(500, 400))))
    b.paper(file=2)
    assert b.http.post("/files/1/papers", data={"add_to": "1", "pages": "1"}).status_code == 200
    b.http.post("/documents/1/extract")
    [(data, media_type)] = b.sent
    first, second = PdfReader(io.BytesIO(data)).pages
    assert media_type == "application/pdf"
    assert first.mediabox.width > first.mediabox.height and second.mediabox.width < second.mediabox.height


def test_a_paper_that_was_read_cannot_get_more_pages(b):
    b.add(("b.pdf", pdf_bytes(3)))
    b.paper(pages="1")
    b.http.post("/documents/1/extract")
    assert b.http.post("/files/1/papers", data={"add_to": "1", "pages": "2"}).status_code == 409


@pytest.mark.parametrize("change", [
    {"pages": "0"}, {"pages": "4"}, {"pages": "3-1"}, {"pages": "x"}, {"pages": ""}, {"kind": "novel"}, {"title": " "},
    {"date": "05/12/2026"}, {"person_id": "9"},
])
def test_unusable_sorting_is_refused(b, change):
    b.add(("b.pdf", pdf_bytes(3)))
    assert b.paper(**change).status_code == 400
    assert b.rows("SELECT * FROM documents") == []


def test_a_page_belongs_to_one_place_only(b):
    b.add(("b.pdf", pdf_bytes(3)))
    b.paper(pages="1-2")
    assert b.paper(pages="2-3").status_code == 409
    assert b.aside("1", "blank").status_code == 409
    b.aside("3", "identity")
    assert b.paper(pages="3").status_code == 409


def test_a_page_set_aside_can_be_taken_back(b):
    b.add(("b.pdf", pdf_bytes(1)))
    b.aside("1", "advert")
    assert b.http.post("/files/1/take-back", data={"pages": "1"}).status_code == 200
    assert b.paper(pages="1").status_code == 200


@pytest.mark.parametrize("kind", ["bill", "insurance", "directive", "vaccination", "other"])
def test_some_kinds_can_never_be_sent(b, kind):
    b.add(("a.jpg", picture()))
    assert b.paper(kind=kind).status_code == 400
    assert b.paper(kind=kind, may_send="").status_code == 200
    assert b.http.post("/documents/1/extract").status_code == 409
    assert b.sent == []


def test_without_permission_nothing_is_sent_until_it_is_given(b):
    b.add(("a.jpg", picture()))
    b.paper(may_send="")
    assert b.http.post("/documents/1/extract").status_code == 409
    with pytest.raises(sqlite3.IntegrityError):
        connect(b.data_dir).execute("INSERT INTO extractions (document_id, created_at, model, prompt_version, status) VALUES (1, 'x', 'm', '1', 'ok')")
    assert b.http.post("/documents/1/allow").status_code == 200
    assert b.http.post("/documents/1/extract").status_code == 200
    assert len(b.sent) == 1


def test_the_permission_is_not_ticked_in_advance(b):
    b.add(("a.jpg", picture()))
    page = b.http.get("/files/1").text
    assert 'name="may_send"' in page and "checked" not in page


def test_a_similar_photo_is_suggested_and_never_set_aside_by_the_app(b):
    b.add(("a.jpg", picture()), ("again.jpg", picture(size=(240, 320), quality=60)), ("other.jpg", picture(shift=90)))
    assert 'data-looks-like="1:1"' in b.http.get("/files/2").text
    assert "data-looks-like" not in b.http.get("/files/3").text
    assert b.rows("SELECT count(*) FROM file_pages WHERE set_aside IS NOT NULL") == [(0,)]
    assert b.aside("1", "repeat", file=2).status_code == 400
    assert b.aside("1", "repeat", file=2, repeat_of="1:1").status_code == 200
    assert b.aside("1", "repeat", file=3, repeat_of="3:1").status_code == 400


def test_the_original_can_always_be_opened(b):
    b.add(("b.pdf", original := pdf_bytes(2)))
    r = b.http.get("/files/1/original")
    assert r.content == original and r.headers["x-content-type-options"] == "nosniff"


def test_the_quick_upload_of_one_prescription_still_works_and_keeps_every_page(b):
    b.upload(pdf_bytes(2), name="q.pdf")
    assert widths(b.sent[0][0]) == [101, 102]
    assert b.rows("SELECT count(*) FROM document_pages") == [(2,)]


def test_a_file_from_the_inbox_is_not_filed_again_by_the_quick_upload(b):
    b.add(("a.jpg", data := picture()))
    r = b.http.post("/documents", files={"file": ("a.jpg", data)})
    assert r.status_code == 200 and str(r.url).endswith("/files/1")
    assert b.sent == []


def test_the_review_of_a_prescription_from_the_inbox_is_the_same(b):
    b.add(("a.jpg", picture()))
    b.paper()
    b.http.post("/documents/1/extract")
    b.doc = "1"
    b.basics(1)
    [(e, _)] = b.entries()
    b.post(e, "accept")
    assert b.finish().status_code == 200
    assert "Zyntrol" in b.medicines()


def test_old_records_survive_the_change(tmp_path):
    old_database(tmp_path)
    (tmp_path / "files").mkdir()
    (tmp_path / "files" / "x").write_bytes(pdf_bytes(3))
    conn = sqlite3.connect(tmp_path / "medbot.db")
    with conn:
        conn.execute("UPDATE documents SET media_type = 'application/pdf'")
    conn.close()
    b = Uploads(tmp_path, medicine())
    assert "Zyntrol" in b.medicines()
    assert widths(b.http.get("/documents/1/file").content) == [101, 102, 103]
    assert b.rows("SELECT page_count FROM files") == [(3,)]
    assert b.rows("SELECT count(*) FROM document_pages") == [(3,)]


def test_the_doctor_and_the_hospital_are_kept_as_written(b):
    b.add(("b.pdf", pdf_bytes(2)))
    b.paper(pages="1", doctor="Dr. Made  Up", hospital="Invented Clinic")
    b.paper(pages="2", doctor=" ", hospital="")
    assert b.rows("SELECT doctor, hospital FROM documents ORDER BY id") == [("Dr. Made  Up", "Invented Clinic"), (None, None)]
    assert "Invented Clinic" in b.http.get("/documents/1").text


def test_the_doctor_can_be_added_later(b):
    b.upload(pdf_bytes(1), name="q.pdf")
    assert b.http.post("/documents/1/doctor", data={"doctor": "Dr Made Up", "hospital": ""}).status_code == 200
    assert b.rows("SELECT doctor, hospital FROM documents") == [("Dr Made Up", None)]


def test_the_database_keeps_a_page_in_one_place(tmp_path):
    conn = connect(tmp_path)
    conn.executescript("""
        INSERT INTO files (id, sha256, original_name, media_type, storage_key, uploaded_for, page_count, uploaded_at)
          VALUES (1, 'x', 'a.pdf', 'application/pdf', 'files/x', 1, 2, '2026-12-24');
        INSERT INTO file_pages (file_id, page) VALUES (1, 1), (1, 2);
        INSERT INTO documents (id, person_id, kind, original_name, may_send, uploaded_at)
          VALUES (1, 1, 'other', 'a', 0, '2026-12-24'), (2, 1, 'other', 'b', 0, '2026-12-24');
        INSERT INTO document_pages VALUES (1, 1, 1, 1);
        UPDATE file_pages SET set_aside = 'blank' WHERE page = 2;
    """)
    for sql in ("INSERT INTO document_pages VALUES (2, 1, 1, 1)", "INSERT INTO document_pages VALUES (2, 1, 1, 2)",
                "UPDATE file_pages SET set_aside = 'blank' WHERE page = 1"):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(sql)
