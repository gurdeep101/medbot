"""The emergency screen. Spec: specs/emergency-screen.md"""

import re

import pytest
from conftest import medicine
from test_10_upload import Uploads, picture
from test_11_current_medicines import PEN, ZYN, add, check, finish_prescription
from test_12_health_facts import ALLERGY, CONDITION, OPERATION, QUESTION, close, fact


@pytest.fixture
def b(tmp_path):
    return Uploads(tmp_path, medicine(name="Quorvex"))


def emergency(b, person=1):
    r = b.http.get(f"/people/{person}/emergency")
    assert r.status_code == 200
    return r.text


def section(html, name):
    text = re.search(rf'<section data-section="{name}"[^>]*>(.*?)</section>', html, re.S).group(1)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))


def test_nothing_recorded_is_said_in_every_section(b):
    html = emergency(b)
    order = re.findall(r'data-section="(\w+)"', html)
    assert order == ["person", "allergies", "attention", "medicines", "conditions", "operations", "directive", "contacts", "insurance"]
    assert "not been asked" in section(html, "allergies")
    assert "none" not in section(html, "allergies").lower()
    for name in ("medicines", "conditions", "operations", "directive", "contacts", "insurance"):
        assert "Not recorded" in section(html, name)
    assert "date of birth: not recorded" in section(html, "person").lower()


def test_no_known_allergies_needs_a_source(b):
    assert b.http.post("/people/1/allergies-none", data={"source": ""}).status_code == 400
    assert b.http.post("/people/1/allergies-none", data={"source": "asked her, 14 FEB 2025"}).status_code == 200
    text = section(emergency(b), "allergies")
    assert "No known allergies" in text and "asked her" in text


def test_an_allergy_is_shown_as_written_with_its_certainty(b):
    fact(b, "allergies", **ALLERGY)
    fact(b, "allergies", **{**ALLERGY, "substance": "Brolaxx", "certainty": "to be checked"})
    text = section(emergency(b), "allergies")
    assert "Brolax " in text and "Brolaxx" in text and "TO BE CHECKED" in text and "rash" in text


def test_none_known_and_a_listed_allergy_cannot_both_be_true(b):
    fact(b, "allergies", **ALLERGY)
    assert b.http.post("/people/1/allergies-none", data={"source": "x"}).status_code == 409
    close(b, "allergies", 1)
    assert "not been asked" in section(emergency(b), "allergies")


def test_facts_are_shown(b):
    fact(b, "conditions", **CONDITION)
    fact(b, "procedures", **OPERATION)
    fact(b, "questions", **QUESTION)
    fact(b, "policies", insurer="Made Up Insurance", policy_number="P-1", helpline="1800 000", source="card")
    html = emergency(b)
    assert "made up condition" in section(html, "conditions") and "2011" in section(html, "conditions")
    for text in ("made up implant", "right", "APR 2015", "Implantron", "SN-1", "MRI at 1.5 T only"):
        assert text in section(html, "operations")
    assert "Restart date of Zyntrol?" in section(html, "attention") and "Dr Made Up" in section(html, "attention")
    assert "P-1" in section(html, "insurance")


def test_a_device_without_an_mri_note_says_it_is_not_recorded(b):
    fact(b, "procedures", **{**OPERATION, "mri_note": ""})
    assert "MRI safety: not recorded" in section(emergency(b), "operations")


def test_papers_that_disagree_are_shown_as_such(b):
    fact(b, "conditions", **{**CONDITION, "status": "papers disagree"})
    assert "PAPERS DISAGREE" in section(emergency(b), "conditions")


def test_a_fact_kept_off_the_page_is_counted_for_the_family_only(b):
    fact(b, "conditions", **CONDITION, off_page="1")
    assert "made up condition" not in emergency(b)
    assert 'data-off-page="1"' in b.http.get("/people/1").text
    assert "off the page" not in emergency(b).lower()


def test_high_risk_medicines_come_first_with_each_amount(b):
    add(b, **ZYN)
    add(b, **{**PEN, "name": "Zzarivex"})  # last by name, so only the mark can put it first
    text = section(emergency(b), "medicines")
    assert text.index("Zzarivex") < text.index("Zyntrol")
    assert "HIGH RISK" in text and "morning: 10 units" in text


def test_a_paused_medicine_needs_attention_and_is_not_shown_as_taken(b):
    add(b, **ZYN)
    b.http.post("/current/1/pause", data={"paused_on": "05 DEC 2026", "told_by": "Dr Made Up"})
    html = emergency(b)
    assert "PAUSED" in section(html, "medicines")
    attention = section(html, "attention")
    assert "Zyntrol" in attention and "No restart date recorded" in attention


def test_a_checked_empty_list_is_different_from_no_list(b):
    check(b)
    assert "takes no regular medicines" in section(emergency(b), "medicines")


def test_a_living_will_is_named_but_never_summarised(b):
    fact(b, "directives", state="draft, not signed", written_on="JAN 2024", kept_at="blue folder", source="e-mail")
    text = section(emergency(b), "directive")
    assert "DRAFT, NOT SIGNED" in text and "blue folder" in text


def test_who_decides_is_shown_only_with_a_signed_directive(b):
    b.http.post("/people/1/contacts", data={
        "name": "Amy", "relation": "wife", "phone": "+91 00000 00000", "call_order": "1", "decision_order": "1"})
    assert "Amy" in section(emergency(b), "contacts")
    assert "Amy" not in section(emergency(b), "directive")
    fact(b, "directives", state="signed and attested", written_on="JAN 2024", kept_at="blue folder", source="original")
    assert "Amy" in section(emergency(b), "directive")


def test_a_closed_fact_is_gone(b):
    fact(b, "conditions", **CONDITION)
    close(b, "conditions", 1)
    assert "made up condition" not in emergency(b)


def test_medicines_come_from_the_current_list_only(b):
    finish_prescription(b)
    assert "Quorvex" not in emergency(b)
    add(b, **ZYN)
    text = section(emergency(b), "medicines")
    assert "Zyntrol" in text and "500 mg" in text and "NEVER CHECKED" in text


def test_papers_that_nobody_checked_are_counted_and_not_described(b):
    assert "data-waiting" not in emergency(b)
    b.add(("secret title.jpg", picture()))
    assert 'data-waiting="1"' in emergency(b)
    b.paper(kind="consultation", title="secret title", may_send="")
    assert 'data-waiting="1"' in emergency(b) and "secret title" not in emergency(b)
    b.http.post("/papers/1/finish")
    assert "data-waiting" not in emergency(b)


def test_a_bill_does_not_make_the_screen_incomplete(b):
    b.add(("a.jpg", picture()))
    b.paper(kind="bill", may_send="")
    assert "data-waiting" not in emergency(b)


def test_the_screen_loads_nothing_from_outside_and_makes_no_file(b):
    html = emergency(b)
    assert "not a prescription" in html
    assert "http://" not in html and "https://" not in html
    assert "window.print" not in html and "download" not in html


def test_screens_of_two_people_are_separate(b):
    b.http.post("/people", data={"name": "Second Made Up"})
    fact(b, "allergies", **ALLERGY)
    b.add(("a.jpg", picture()))
    assert "Brolax" not in emergency(b, 2) and "data-waiting" not in emergency(b, 2)
    assert b.http.get("/people/99/emergency").status_code == 404
