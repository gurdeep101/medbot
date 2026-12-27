"""Allergies, conditions, operations and other facts. Spec: specs/health-facts.md"""

import re

import pytest
from conftest import image_bytes, medicine
from test_6_review_app import Browser

ALLERGY = dict(substance="Brolax", certainty="confirmed", reaction="rash", source="discharge summary, 2009")
CONDITION = dict(name="made up condition", status="active", since="2011", source="letter")
OPERATION = dict(name="made up implant", side="right", done_on="APR 2015", device="Implantron", device_serial="SN-1",
                 mri_note="MRI at 1.5 T only", source="implant card")
QUESTION = dict(question="Restart date of Zyntrol?", ask_whom="Dr Made Up", source="sheet, 14 FEB 2025")


@pytest.fixture
def b(tmp_path):
    return Browser(tmp_path, medicine(name="Quorvex"))


def fact(b, kind, person=1, /, **values):
    return b.http.post(f"/people/{person}/facts/{kind}", data=values)


def close(b, kind, number, reason="wrong"):
    return b.http.post(f"/facts/{kind}/{number}/close", data={"reason": reason})


def facts_page(b, person=1):
    return b.http.get(f"/people/{person}/facts").text


def status(b, person=1):
    return re.search(r'data-allergies="([\w ]+)"', facts_page(b, person)).group(1)


def test_facts_are_kept_with_their_source(b):
    fact(b, "conditions", **CONDITION)
    fact(b, "procedures", **OPERATION)
    fact(b, "questions", **QUESTION)
    page = facts_page(b)
    for text in ("made up condition", "letter", "made up implant", "APR 2015", "SN-1", "Restart date of Zyntrol?"):
        assert text in page


def test_the_allergy_status_says_if_anyone_asked(b):
    assert status(b) == "not asked"
    assert b.http.post("/people/1/allergies-none", data={"source": ""}).status_code == 400
    b.http.post("/people/1/allergies-none", data={"source": "asked her, 14 FEB 2025"})
    assert status(b) == "none known" and "asked her" in facts_page(b)
    fact(b, "allergies", **ALLERGY)
    assert status(b) == "listed"
    assert b.http.post("/people/1/allergies-none", data={"source": "x"}).status_code == 409
    close(b, "allergies", 1)
    assert status(b) == "not asked"


@pytest.mark.parametrize("kind, values", [
    ("allergies", {**ALLERGY, "source": ""}), ("allergies", {**ALLERGY, "certainty": "maybe"}),
    ("conditions", {**CONDITION, "since": "05/03/2011"}), ("procedures", {**OPERATION, "side": "upper"}),
    ("procedures", {**OPERATION, "done_on": ""}), ("questions", {**QUESTION, "question": " "}),
])
def test_unusable_facts_are_refused(b, kind, values):
    assert fact(b, kind, **values).status_code == 400


def test_an_allergy_cannot_be_kept_off_the_page(b):
    assert fact(b, "allergies", **ALLERGY, off_page="1").status_code == 400


def test_an_unknown_kind_of_fact_is_404(b):
    assert fact(b, "people", name="x").status_code == 404


def test_a_fact_is_closed_with_a_reason_and_stays_in_the_history(b):
    fact(b, "conditions", **CONDITION)
    assert close(b, "conditions", 1, " ").status_code == 400
    assert close(b, "conditions", 1, "typed for the wrong person").status_code == 200
    assert close(b, "conditions", 1).status_code == 409
    assert "typed for the wrong person" in facts_page(b)


def test_facts_of_two_people_are_separate(b):
    b.http.post("/people", data={"name": "Second Made Up"})
    fact(b, "allergies", **ALLERGY)
    assert "Brolax" not in facts_page(b, 2) and status(b, 2) == "not asked"


def test_a_paper_of_another_person_cannot_be_the_source(b):
    b.http.post("/people", data={"name": "Second Made Up"})
    b.http.post("/documents", data={"person_id": "2"}, files={"file": ("a.jpg", image_bytes())})
    assert fact(b, "conditions", **CONDITION, document_id="1").status_code == 400
    assert fact(b, "conditions", 2, **CONDITION, document_id="1").status_code == 200
