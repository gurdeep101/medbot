"""The full path in a browser, with a fake reader. Spec: specs/review.md"""

import re
import sqlite3

import pytest
from conftest import image_bytes, medicine, prescription
from fastapi.testclient import TestClient

from medbot.app import create_app
from medbot.config import Settings
from medbot.db import connect, read_rows
from medbot.extraction import ExtractionFailed, ExtractionResult

CLEAN = medicine()
FLAGGED = medicine(name="Brolax", strength="40", frequency="0-0-1", times_per_day=1, duration="7 days", line=2)
TYPED = dict(name="brolax", strength="40", frequency="0-0-1", duration="7 days", instructions="after food", action="take")


class Reader:
    def __init__(self, *medicines):
        self.answer, self.calls = prescription(*medicines), 0

    def __call__(self, data, media_type):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return ExtractionResult(self.answer, "m", 1, 1)


class Browser:
    def __init__(self, tmp_path, *medicines):
        self.reader = Reader(*medicines)
        self.data_dir = tmp_path
        self.http = TestClient(create_app(Settings(data_dir=tmp_path), self.reader), base_url="http://127.0.0.1")

    def upload(self, data=None, name="a.jpg"):
        r = self.http.post("/documents", files={"file": (name, data or image_bytes())})
        assert r.status_code == 200, r.text
        self.doc = re.search(r"/documents/(\d+)/review$", str(r.url)).group(1)
        return r

    def basics(self, count, date="2026-12-05"):
        return self.http.post(f"/documents/{self.doc}/basics", data={"medicine_count": count, "date": date})

    def page(self):
        return self.http.get(f"/documents/{self.doc}/review").text

    def entries(self):
        return re.findall(r'data-entry-id="(\d+)" data-state="(\w+)"', self.page())

    def post(self, entry, step, /, **data):
        return self.http.post(f"/entries/{entry}/{step}", data=data)

    def finish(self):
        return self.http.post(f"/documents/{self.doc}/finish")

    def medicines(self):
        return self.http.get("/medicines").text


@pytest.fixture
def open_app(tmp_path):
    def start(*medicines, count=None):
        b = Browser(tmp_path, *medicines)
        b.upload()
        if count is not None:
            assert b.basics(count).status_code == 200
        return b
    return start


def test_reading_is_hidden_until_the_person_has_counted(open_app):
    b = open_app(CLEAN)
    assert b.entries() == []
    assert "Zyntrol" not in b.page()
    b.basics(1)
    assert [s for _, s in b.entries()] == ["ready"]
    assert "Zyntrol" in b.page() and "500 mg" in b.page()


def test_flagged_reading_is_not_in_the_page_at_all(open_app):
    b = open_app(CLEAN, FLAGGED, count=2)
    assert [s for _, s in b.entries()] == ["ready", "needs_typing"]
    for value in ("Brolax", "0-0-1", "7 days"):
        assert value not in b.page()


def test_accept_a_clean_entry(open_app):
    b = open_app(CLEAN, count=1)
    [(e, _)] = b.entries()
    assert b.post(e, "accept").status_code == 200
    assert "Zyntrol" not in b.medicines()
    assert b.finish().status_code == 200
    assert "Zyntrol" in b.medicines()


def test_flagged_entry_cannot_be_accepted_or_saved_without_typing(open_app):
    b = open_app(FLAGGED, count=1)
    [(e, _)] = b.entries()
    assert b.post(e, "accept").status_code == 409
    assert b.post(e, "save", **TYPED).status_code == 409


def test_matching_typed_values_confirm_the_entry(open_app):
    b = open_app(FLAGGED, count=1)
    [(e, _)] = b.entries()
    b.post(e, "type", **TYPED)
    assert b.entries() == [(e, "done")]
    b.finish()
    assert "Brolax" in b.medicines()


def test_different_typed_values_show_both_and_need_a_decision(open_app):
    b = open_app(FLAGGED, count=1)
    [(e, _)] = b.entries()
    b.post(e, "type", **{**TYPED, "name": "Brolex", "strength": "40 mg"})
    assert b.entries() == [(e, "disagreed")]
    assert "Brolax" in b.page() and "Brolex" in b.page()
    assert b.finish().status_code == 409
    b.post(e, "save", **{**TYPED, "name": "Brolex", "strength": "40 mg"})
    b.finish()
    assert "Brolex" in b.medicines() and "Brolax" not in b.medicines()


def test_typing_is_final_once_the_reading_was_shown(open_app):
    b = open_app(FLAGGED, count=1)
    [(e, _)] = b.entries()
    b.post(e, "type", **{**TYPED, "name": "Brolex"})
    assert b.post(e, "type", **TYPED).status_code == 409


def test_both_unclear_is_kept_as_unclear(open_app):
    b = open_app(medicine(strength=None, unclear_fields=["strength"], line_text="Tab Zyntrol [?] 1-0-1 5 days"), count=1)
    [(e, state)] = b.entries()
    assert state == "needs_typing"
    b.post(e, "type", name="Zyntrol", strength="unclear", frequency="1-0-1", duration="5 days", action="take")
    assert b.entries() == [(e, "done")]
    b.finish()
    assert "unclear" in b.medicines()


def test_stopped_medicine_is_shown_as_stopped(open_app):
    b = open_app(medicine(action="stop"), count=1)
    [(e, _)] = b.entries()
    b.post(e, "type", name="Zyntrol", strength="500 mg", frequency="1-0-1", duration="5 days", instructions="after food", action="stop")
    b.finish()
    assert re.search(r'data-action="stop"', b.medicines())


def test_correct_a_clean_entry(open_app):
    b = open_app(CLEAN, count=1)
    [(e, _)] = b.entries()
    b.post(e, "save", name="Zyntrol", strength="250 mg", frequency="1-0-1", duration="5 days", instructions="after food", action="take")
    b.finish()
    assert "250 mg" in b.medicines() and "500 mg" not in b.medicines()


def test_name_is_required(open_app):
    b = open_app(CLEAN, count=1)
    [(e, _)] = b.entries()
    assert b.post(e, "save", name=" ", strength="", frequency="", duration="", instructions="after food", action="take").status_code == 400


def test_missed_medicine_blocks_finish_until_added(open_app):
    b = open_app(CLEAN, count=2)
    [(e, _)] = b.entries()
    b.post(e, "accept")
    assert b.finish().status_code == 409
    b.http.post(f"/documents/{b.doc}/entries", data={**TYPED, "name": "Quorvex"})
    assert b.finish().status_code == 200
    assert "Quorvex" in b.medicines()


def test_invented_medicine_can_be_rejected_without_seeing_it(open_app):
    b = open_app(CLEAN, FLAGGED, count=1)
    (first, _), (second, _) = b.entries()
    b.post(first, "accept")
    assert b.post(second, "reject").status_code == 200
    assert b.finish().status_code == 200
    assert "Brolax" not in b.medicines()


def test_finish_needs_every_entry_and_the_basics(open_app):
    b = open_app(CLEAN)
    assert b.finish().status_code == 409
    b.basics(1)
    assert b.finish().status_code == 409


def test_finished_document_is_closed(open_app):
    b = open_app(CLEAN, count=1)
    [(e, _)] = b.entries()
    b.post(e, "accept")
    b.finish()
    assert b.post(e, "reject").status_code == 409
    assert b.basics(3).status_code == 409


@pytest.mark.parametrize("count, date", [("-1", "2026-12-05"), ("x", "2026-12-05"), ("1", "05/12/2026"), ("1", "")])
def test_bad_basics(open_app, count, date):
    assert open_app(CLEAN).basics(count, date).status_code == 400


def test_unknown_date_is_allowed(open_app):
    assert open_app(CLEAN).basics(1, "unknown").status_code == 200


def test_original_is_kept_unchanged_and_shown(open_app):
    b = Browser(open_app().data_dir / "second", CLEAN)
    original = image_bytes(size=(400, 300), orientation=6)
    b.upload(original, name="../../dad's photo.jpg")
    shown = b.http.get(f"/documents/{b.doc}/file")
    assert shown.content == original
    assert shown.headers["content-type"] == "image/jpeg"
    assert shown.headers["x-content-type-options"] == "nosniff"
    stored = [p for p in b.data_dir.rglob("*") if p.is_file() and p.read_bytes() == original]
    assert len(stored) == 1 and "photo" not in stored[0].name


def test_same_file_twice_is_read_once(open_app):
    b = open_app(CLEAN)
    first = b.doc
    b.upload(name="copy.jpg")
    assert b.doc == first and b.reader.calls == 1


def test_unsupported_file_is_explained(open_app):
    r = open_app(CLEAN).http.post("/documents", files={"file": ("a.txt", b"hello")})
    assert r.status_code == 400 and "JPEG" in r.text


def test_failed_reading_keeps_the_file_and_can_be_repeated(tmp_path):
    b = Browser(tmp_path, CLEAN)
    good, b.reader.answer = b.reader.answer, ExtractionFailed("refusal")
    b.upload()
    assert "could not be read" in b.page()
    b.reader.answer = good
    assert b.http.post(f"/documents/{b.doc}/extract").status_code == 200
    b.basics(1)
    assert [s for _, s in b.entries()] == ["ready"]
    assert b.http.post(f"/documents/{b.doc}/extract").status_code == 409


def test_text_from_the_page_is_escaped(open_app):
    b = open_app(medicine(name="<script>x</script>"), count=1)
    assert "<script>x" not in b.page()


def test_other_host_names_are_refused(open_app):
    assert open_app(CLEAN).http.get("/", headers={"host": "evil.example"}).status_code == 400


def test_report_uses_the_reading_and_not_the_correction(open_app):
    b = open_app(CLEAN, FLAGGED, count=2)
    first = b.entries()[0][0]
    b.post(first, "save", name="Changed", strength="1 mg", frequency="OD", duration="", instructions="after food", action="take")
    rows, documents = read_rows(connect(b.data_dir))
    assert documents == {"a.jpg"}
    assert [(r.name, r.flagged) for r in rows] == [("Zyntrol", False), ("Brolax", True)]


def test_data_survives_a_restart(open_app, tmp_path):
    b = open_app(CLEAN, count=1)
    again = TestClient(create_app(Settings(data_dir=tmp_path), b.reader), base_url="http://127.0.0.1")
    assert "Zyntrol" in again.get(f"/documents/{b.doc}/review").text


def test_reading_in_the_database_is_protected(open_app):
    b = open_app(CLEAN)
    with pytest.raises(sqlite3.IntegrityError):
        connect(b.data_dir).execute("UPDATE extracted_medicines SET name = 'x'")


@pytest.mark.parametrize("origin", ["http://evil.example", "null", "http://127.0.0.1:9999"])
def test_a_post_from_another_website_is_refused(tmp_path, origin):
    b = Browser(tmp_path, CLEAN)
    r = b.http.post("/documents", files={"file": ("a.jpg", image_bytes())}, headers={"origin": origin})
    assert r.status_code == 403
    assert b.reader.calls == 0


def test_a_post_from_the_app_itself_is_accepted(tmp_path):
    b = Browser(tmp_path, CLEAN)
    r = b.http.post("/documents", files={"file": ("a.jpg", image_bytes())}, headers={"origin": "http://127.0.0.1"})
    assert r.status_code == 200
    assert r.headers["x-frame-options"] == "SAMEORIGIN"


def test_a_confirmed_instruction_is_listed(open_app):
    b = open_app(CLEAN, count=1)
    [(e, _)] = b.entries()
    assert "after food" in b.page()
    b.post(e, "accept")
    b.finish()
    assert "after food" in b.medicines()


def test_an_unclear_instruction_is_hidden_until_typed(open_app):
    hidden = medicine(instructions="before breakfast", unclear_fields=["instructions"])
    b = open_app(hidden, count=1)
    [(_, state)] = b.entries()
    assert state == "needs_typing"
    assert "before breakfast" not in b.page()


def test_dates_are_typed_and_shown_with_the_month_in_letters(open_app):
    b = open_app(CLEAN)
    assert b.basics(1, "05 dec 2026").status_code == 200
    assert "05 DEC 2026" in b.page()
    [(e, _)] = b.entries()
    b.post(e, "accept")
    b.finish()
    assert "05 DEC 2026" in b.medicines() and "2026-12-05" not in b.medicines()


@pytest.mark.parametrize("date", ["05-12-2026", "5 DEC 26", "31 NOV 2026"])
def test_a_date_that_could_be_misread_is_refused(open_app, date):
    assert open_app(CLEAN).basics(1, date).status_code == 400


def test_only_a_stopped_medicine_says_so(open_app):
    b = open_app(CLEAN, count=1)
    [(e, _)] = b.entries()
    b.post(e, "accept")
    b.finish()
    assert "STOPPED" not in b.medicines()


def test_the_stop_tick_box_marks_a_medicine_stopped(open_app):
    b = open_app(CLEAN, count=1)
    [(e, _)] = b.entries()
    values = dict(name="Zyntrol", strength="500 mg", frequency="1-0-1", duration="5 days", instructions="after food")
    b.post(e, "save", **values, action="stop")
    b.finish()
    assert "STOPPED" in b.medicines()


def test_an_unticked_box_means_take(open_app):
    b = open_app(CLEAN, count=1)
    [(e, _)] = b.entries()
    values = dict(name="Zyntrol", strength="500 mg", frequency="1-0-1", duration="5 days", instructions="after food")
    b.post(e, "save", **values)
    b.finish()
    assert 'data-action="take"' in b.medicines()
