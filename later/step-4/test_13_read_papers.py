"""Facts that the app suggests from a paper and a person decides. Spec: specs/read-papers.md"""

import re
import sqlite3
from types import SimpleNamespace

import pytest
from conftest import image_bytes
from fastapi.testclient import TestClient
from test_10_upload import picture
from test_12_health_facts import ALLERGY, CONDITION, facts_page, fact, status

from medbot.app import create_app
from medbot.config import Settings
from medbot.db import connect
from medbot.extraction import ExtractionFailed, ExtractionResult, extract_paper
from medbot.paper_prompt import PAPER_PROMPT
from medbot.paper_schema import ReadFact, ReadPaper
from medbot.paper_validation import check_facts


def read(kind="condition", line="Known case of made up fever since 2011", name="made up fever", **more) -> ReadFact:
    values = dict(kind=kind, source_page=1, line_text=line, name=name, date_text=None, side=None, reaction=None, device=None,
                  strength=None, frequency=None, unclear_fields=[])
    return ReadFact(**values | more)


FEVER = read(date_text="2011")
RASH = read("allergy", "Allergic to Brolax - rash", "Brolax", reaction="rash")
NO_ALLERGY = read("no_known_allergies", "No known drug allergies", None)
IMPLANT = read("operation", "Made up repair left knee, APR 2015, Implantron fitted", "Made up repair", side="left", date_text="APR 2015", device="Implantron")
TABLET = read("medicine", "Tab Quorvex 500 mg 1-0-1", "Quorvex", strength="500 mg", frequency="1-0-1")


class Papers:
    """One consultation note of the person called Parent."""

    def __init__(self, tmp_path):
        self.data_dir, self.calls, self.answer = tmp_path, 0, None
        self.http = TestClient(create_app(Settings(data_dir=tmp_path), paper_reader=self), base_url="http://127.0.0.1")

    def __call__(self, data, media_type):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        return ExtractionResult(self.answer, "m", 1, 1)

    def paper(self, *facts, name="Parent", kind="consultation", photo=None, date="05 DEC 2026", read_it=True):
        self.answer = ReadPaper(patient_name=name, date_text=None, facts=list(facts))
        self.http.post("/upload", data={"person_id": "1"}, files=[("files", ("a.jpg", photo or picture()))])
        file = self.sql("SELECT max(id) FROM files")
        self.http.post(f"/files/{file}/papers", data={"person_id": "1", "kind": kind, "title": "Made up note", "date": date, "pages": "1", "may_send": "1"})
        self.doc = self.sql("SELECT max(id) FROM documents")
        if read_it:
            self.http.post(f"/documents/{self.doc}/extract")
        return self

    def sql(self, text):
        return connect(self.data_dir).execute(text).fetchone()[0]

    def page(self):
        return self.http.get(f"/papers/{self.doc}").text

    def allergy(self, answer="not mentioned"):
        return self.http.post(f"/papers/{self.doc}/allergy", data={"answer": answer})

    def facts(self):
        return re.findall(r'data-fact-id="(\d+)" data-state="(\w+)"', self.page())

    def post(self, number, step, /, **data):
        return self.http.post(f"/paper-facts/{number}/{step}", data=data)

    def finish(self):
        return self.http.post(f"/papers/{self.doc}/finish")


@pytest.fixture
def b(tmp_path):
    return Papers(tmp_path)


# ---------- reading ----------

def test_the_paper_prompt_and_shape_are_used_and_unclear_values_are_emptied():
    sent = {}
    reading = ReadPaper(patient_name="X", date_text=None, facts=[read(name="guess", unclear_fields=["name"])])

    def parse(**options):
        sent.update(options)
        return SimpleNamespace(stop_reason="end_turn", parsed_output=reading, model="m", usage=SimpleNamespace(input_tokens=1, output_tokens=1))
    client = SimpleNamespace(messages=SimpleNamespace(parse=parse))
    result = extract_paper(b"%PDF-", "application/pdf", client, "m", "high")
    assert sent["output_format"] is ReadPaper
    assert sent["messages"][0]["content"][1]["text"] == PAPER_PROMPT
    assert result.reading.facts[0].name is None


@pytest.mark.parametrize("fact_, codes", [
    (FEVER, []), (IMPLANT, []), (TABLET, []), (NO_ALLERGY, []), (RASH, []),
    (read(name=None, unclear_fields=["name"]), ["unclear"]),
    (read(name=None), ["missing"]),
    (read(name="other fever"), ["not_in_line"]),
    (read(line="No made up fever"), ["may_be_denied"]),
    (read(line="made up fever: denied"), ["may_be_denied"]),
    (read(line="made up fever -ve"), ["may_be_denied"]),
    (read(line="Mother had made up fever"), ["may_be_relative"]),
    (read(line="F/H: made up fever"), ["may_be_relative"]),
    (read(line="? made up fever"), ["may_be_unsure"]),
    (read(line="made up fever, r/o"), ["may_be_unsure"]),
    (read("operation", "Advised made up fever repair", "made up fever repair"), ["may_be_planned"]),
    (read("medicine", "Tab Quorvex 500 1-0-1", "Quorvex", strength="500", frequency="1-0-1"), ["not_understood"]),
    (read("medicine", "Quorvex 12-10-14", "Quorvex", frequency="12-10-14"), ["not_understood"]),
    (read(line="Known nodule, made up fever", name="made up fever"), []),
])
def test_flags(fact_, codes):
    [flags] = check_facts(ReadPaper(patient_name=None, date_text=None, facts=[fact_]))
    assert [f.code for f in flags] == codes


def test_a_failed_reading_can_be_repeated(b):
    b.paper(FEVER, read_it=False)
    good, b.answer = b.answer, ExtractionFailed("refusal")
    b.http.post(f"/documents/{b.doc}/extract")
    assert "could not be read" in b.page()
    b.answer = good
    b.http.post(f"/documents/{b.doc}/extract")
    b.allergy()
    assert len(b.facts()) == 1
    assert b.http.post(f"/documents/{b.doc}/extract").status_code == 409


def test_what_was_read_cannot_be_changed(b):
    b.paper(FEVER)
    conn = connect(b.data_dir)
    for sql in ("UPDATE paper_facts SET name = 'x'", "DELETE FROM paper_facts"):
        with pytest.raises(sqlite3.IntegrityError, match="read-only"):
            conn.execute(sql)


# ---------- the questions at the top ----------

def test_nothing_is_suggested_before_the_allergy_question_is_answered(b):
    b.paper(FEVER)
    assert 'data-question="allergy"' in b.page()
    assert b.facts() == [] and "made up fever" not in b.page()
    assert b.post(1, "accept", name="made up fever", status="active").status_code == 409
    b.allergy()
    assert b.facts() == [("1", "ready")]


def test_an_unknown_name_must_be_explained_first(b):
    b.paper(FEVER, name="P. Arent")
    assert 'data-question="name"' in b.page() and "P. Arent" in b.page()
    b.allergy()
    assert b.facts() == []
    assert b.post(1, "accept", name="made up fever", status="active").status_code == 409
    b.http.post(f"/papers/{b.doc}/name", data={"answer": "same person"})
    assert len(b.facts()) == 1
    b.paper(FEVER, name="p arent", photo=image_bytes(size=(320, 400)))
    assert 'data-question="name"' not in b.page()


def test_a_paper_of_someone_else_is_moved(b):
    b.http.post("/people", data={"name": "Second Made Up"})
    b.paper(FEVER, name="SECOND MADE UP")
    assert 'data-question="name"' in b.page()
    b.http.post(f"/papers/{b.doc}/name", data={"answer": "other person", "person_id": "2"})
    assert 'data-question="name"' not in b.page()
    b.allergy()
    b.post(1, "accept", name="made up fever", status="active")
    assert "made up fever" in facts_page(b, 2) and "made up fever" not in facts_page(b, 1)


def test_a_paper_without_a_name_says_so(b):
    b.paper(FEVER, name=None)
    assert "No name was found" in b.page()


# ---------- decisions ----------

def test_a_suggestion_is_not_a_fact_until_it_is_accepted(b):
    b.paper(FEVER)
    b.allergy()
    assert "made up fever" not in facts_page(b)
    assert b.post(1, "accept", name="made up fever", status="active", since="2011").status_code == 200
    page = facts_page(b)
    assert "made up fever" in page and "Made up note, 05 DEC 2026, page 1" in page
    assert b.facts() == [("1", "done")]


def test_the_person_must_say_if_a_condition_is_active(b):
    b.paper(FEVER)
    b.allergy()
    assert b.post(1, "accept", name="made up fever", status="").status_code == 400
    assert b.facts() == [("1", "ready")]


def test_an_operation_keeps_side_date_and_device(b):
    b.paper(IMPLANT)
    b.allergy()
    page = b.page()
    assert 'value="Implantron"' in page and 'value="APR 2015"' in page
    b.post(1, "accept", name="Made up repair", side="left", done_on="APR 2015", device="Implantron")
    for text in ("Made up repair", "left", "APR 2015", "Implantron"):
        assert text in facts_page(b)


def test_an_allergy_is_always_typed_before_the_reading_is_shown(b):
    b.paper(RASH)
    b.allergy("names one")
    assert b.facts() == [("1", "needs_typing")]
    assert "Brolax" not in b.page() and "rash" not in b.page()
    assert b.post(1, "accept", name="Brolax", certainty="confirmed").status_code == 409
    b.post(1, "type", name="brolax")
    assert b.facts() == [("1", "ready")]
    b.post(1, "accept", name="Brolax", reaction="rash", certainty="confirmed")
    assert status(b) == "listed" and "Brolax" in facts_page(b)


def test_a_flagged_suggestion_is_hidden_until_typed(b):
    b.paper(read(name="made up fewer"))
    b.allergy()
    assert b.facts() == [("1", "needs_typing")]
    assert "fewer" not in b.page() and "made up fever" not in b.page()
    b.post(1, "type", name="made up fever")
    assert b.facts() == [("1", "disagreed")]
    assert "made up fewer" in b.page() and "made up fever" in b.page()


def test_a_warning_about_the_line_stays_visible(b):
    b.paper(read(line="No made up fever"))
    b.allergy()
    assert "does not have this" in b.page() and "No made up fever" in b.page()


def test_the_same_fact_from_a_second_paper_is_not_doubled(b):
    b.paper(FEVER)
    b.allergy()
    b.post(1, "accept", name="made up fever", status="active")
    b.paper(read(name="Made up Fever", line="Made up Fever"), photo=image_bytes(size=(320, 400)))
    b.allergy()
    assert 'data-same-as="1"' in b.page()
    assert b.post(2, "same", fact_id="99").status_code == 400
    assert b.post(2, "same", fact_id="1").status_code == 200
    assert b.sql("SELECT count(*) FROM conditions") == 1


def test_a_rejected_suggestion_leaves_no_fact(b):
    b.paper(FEVER)
    b.allergy()
    assert b.post(1, "reject").status_code == 200
    assert b.sql("SELECT count(*) FROM conditions") == 0
    assert b.post(1, "accept", name="x", status="active").status_code == 409


def test_no_known_allergies_on_paper(b):
    b.paper(NO_ALLERGY)
    b.allergy("says none")
    assert b.post(1, "accept").status_code == 200
    assert status(b) == "none known" and "Made up note" in facts_page(b)


def test_a_paper_that_says_none_never_removes_a_listed_allergy(b):
    fact(b, "allergies", **ALLERGY)
    b.paper(NO_ALLERGY)
    b.allergy("says none")
    assert b.post(1, "accept").status_code == 409
    assert status(b) == "listed"
    b.post(1, "reject")
    assert b.finish().status_code == 200


def test_a_medicine_from_a_paper_is_only_suggested_for_the_current_list(b):
    b.paper(TABLET)
    b.allergy()
    b.post(1, "accept", name="Quorvex", strength="500 mg", frequency="1-0-1")
    page = b.http.get("/people/1/current").text
    assert "data-med-id" not in page
    assert re.findall(r'data-suggestion="([\w-]+)"', page) == ["paper-1"]


# ---------- finish ----------

def test_finish_needs_every_decision(b):
    b.paper(FEVER, IMPLANT)
    b.allergy()
    b.post(1, "accept", name="made up fever", status="active")
    assert b.finish().status_code == 409
    b.post(2, "reject")
    assert b.finish().status_code == 200
    assert b.allergy().status_code == 409


def test_a_missed_allergy_blocks_finish_until_it_is_added(b):
    b.paper(FEVER)
    b.allergy("names one")
    b.post(1, "reject")
    assert b.finish().status_code == 409
    fact(b, "allergies", **ALLERGY, document_id=str(b.doc))
    assert b.finish().status_code == 200


def test_an_allergy_kept_from_a_paper_that_mentions_none_blocks_finish(b):
    b.paper(RASH)
    b.allergy("not mentioned")
    b.post(1, "type", name="Brolax")
    b.post(1, "accept", name="Brolax", certainty="confirmed")
    assert b.finish().status_code == 409
    b.allergy("names one")
    assert b.finish().status_code == 200


def test_a_paper_with_decisions_cannot_be_moved(b):
    b.http.post("/people", data={"name": "Second Made Up"})
    b.paper(FEVER)
    b.allergy()
    b.post(1, "accept", name="made up fever", status="active")
    assert b.http.post(f"/documents/{b.doc}/person", data={"person_id": "2"}).status_code == 409


@pytest.mark.parametrize("kind", ["bill", "vaccination"])
def test_a_paper_that_is_only_kept_can_be_finished_without_reading(b, kind):
    b.http.post("/upload", data={"person_id": "1"}, files=[("files", ("a.jpg", picture()))])
    b.http.post("/files/1/papers", data={"person_id": "1", "kind": kind, "title": "t", "date": "unknown", "pages": "1"})
    b.doc = 1
    assert b.finish().status_code == 200 and b.calls == 0


def test_text_from_the_page_is_escaped(b):
    b.paper(read(name="<script>x</script>", line="<script>x</script>"))
    b.allergy()
    assert "<script>x" not in b.page()
