"""Allergies, conditions, operations and other facts. Spec: specs/health-facts.md"""

import re
import sqlite3

import pytest
from conftest import image_bytes, medicine
from test_6_review_app import Browser

from medbot.db import connect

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


# ---------- The database refuses it too, whatever the app does ----------
NEEDED = {
    "allergies": {"substance": "Brolax", "certainty": "confirmed"},
    "conditions": {"name": "made up condition", "status": "active"},
    "procedures": {"name": "made up implant", "done_on": "2015-04"},
    "questions": {"question": "Restart date?"},
    "policies": {"insurer": "Made Up Insurance", "policy_number": "P-1"},
    "directives": {"state": "draft, not signed", "written_on": "2020", "kept_at": "blue folder"},
}
MEDICINE = {"medications": {"name": "Zyntrol", "site": "mouth", "frequency": "1-0-1"}}


@pytest.fixture
def conn(tmp_path):
    """Two people. Paper 1 is of person 1."""
    conn = connect(tmp_path)
    conn.executescript("""
        INSERT INTO people (id, name) VALUES (2, 'Second Made Up');
        INSERT INTO documents (id, person_id, kind, original_name, may_send, uploaded_at)
          VALUES (1, 1, 'other', 'a', 0, '2026-12-24');
    """)
    return conn


def insert(conn, table, person=1, paper=None):
    row = (NEEDED | MEDICINE)[table] | {"person_id": person, "source": "letter", "document_id": paper, "entered_at": "2026-12-24"}
    conn.execute(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))


def refused(conn, sql):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(sql)


def stored_status(conn):
    return tuple(conn.execute("SELECT allergy_status, allergy_status_source FROM people WHERE id = 1").fetchone())


@pytest.mark.parametrize("table", NEEDED)
def test_a_fact_can_only_be_closed_once_with_a_reason(conn, table):
    insert(conn, table)
    refused(conn, f"DELETE FROM {table}")
    refused(conn, f"UPDATE {table} SET source = 'x'")
    refused(conn, f"UPDATE {table} SET closed_at = '2026-12-25'")
    refused(conn, f"UPDATE {table} SET closed_at = '2026-12-25', close_reason = ' '")
    refused(conn, f"UPDATE {table} SET closed_at = '2026-12-25', close_reason = 'wrong', source = 'x'")
    conn.execute(f"UPDATE {table} SET closed_at = '2026-12-25', close_reason = 'wrong'")
    refused(conn, f"UPDATE {table} SET close_reason = 'other'")
    refused(conn, f"UPDATE {table} SET closed_at = NULL, close_reason = NULL")
    refused(conn, f"DELETE FROM {table}")


@pytest.mark.parametrize("table", [*NEEDED, *MEDICINE])
def test_a_fact_and_its_paper_belong_to_one_person(conn, table):
    with pytest.raises(sqlite3.IntegrityError):
        insert(conn, table, person=2, paper=1)
    insert(conn, table, person=2)
    insert(conn, table, person=1, paper=1)
    refused(conn, "UPDATE documents SET person_id = 2")


def test_the_allergy_status_follows_the_allergies(conn):
    refused(conn, "UPDATE people SET allergy_status = 'listed' WHERE id = 1")
    refused(conn, "UPDATE people SET allergy_status = 'none known' WHERE id = 1")
    conn.execute("UPDATE people SET allergy_status = 'none known', allergy_status_source = 'asked her' WHERE id = 1")
    insert(conn, "allergies")
    insert(conn, "allergies")
    assert stored_status(conn) == ("listed", None)
    refused(conn, "UPDATE people SET allergy_status = 'none known', allergy_status_source = 'x' WHERE id = 1")
    refused(conn, "UPDATE people SET allergy_status = 'not asked' WHERE id = 1")
    conn.execute("UPDATE allergies SET closed_at = '2026-12-25', close_reason = 'wrong' WHERE id = 1")
    assert stored_status(conn) == ("listed", None)
    conn.execute("UPDATE allergies SET closed_at = '2026-12-25', close_reason = 'wrong' WHERE id = 2")
    assert stored_status(conn) == ("not asked", None)


def test_a_warning_about_a_suggestion_is_read_only(conn):
    conn.executescript("""
        UPDATE documents SET kind = 'consultation', may_send = 1;
        INSERT INTO extractions (id, document_id, created_at, model, prompt_version, status) VALUES (1, 1, 'x', 'm', '1', 'ok');
        INSERT INTO paper_facts (id, extraction_id, kind, source_page, line_text) VALUES (1, 1, 'allergy', 1, 'x');
        INSERT INTO paper_flags (paper_fact_id, field, code, message) VALUES (1, 'name', 'unclear', 'x');
    """)
    refused(conn, "UPDATE paper_flags SET code = 'x'")
    refused(conn, "DELETE FROM paper_flags")
