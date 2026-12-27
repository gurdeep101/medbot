"""More than one person. Spec: specs/family.md"""

import re

import pytest
from conftest import image_bytes, medicine
from test_6_review_app import Browser

from medbot.db import connect

ZYN = medicine()


@pytest.fixture
def b(tmp_path):
    """One person, called Parent, exists at the start."""
    return Browser(tmp_path, ZYN)


def add_person(b, name="Second Made Up", **data) -> str:
    r = b.http.post("/people", data={"name": name, **data})
    assert r.status_code == 200, r.text
    return re.search(r"/people/(\d+)$", str(r.url)).group(1)


def upload(b, person=None, data=None, name="a.jpg"):
    form = {} if person is None else {"person_id": person}
    return b.http.post("/documents", data=form, files={"file": (name, data or image_bytes())})


def finish_one(b, person, data):
    r = upload(b, person, data)
    b.doc = re.search(r"/documents/(\d+)/review$", str(r.url)).group(1)
    b.basics(1)
    [(e, _)] = b.entries()
    b.post(e, "accept")
    return b.finish()


def test_add_a_person_and_see_them_on_the_first_page(b):
    person = add_person(b, date_of_birth="05 MAR 1960", sex="female")
    assert "Second Made Up" in b.http.get("/").text
    page = b.http.get(f"/people/{person}").text
    assert "05 MAR 1960" in page and "female" in page


@pytest.mark.parametrize("data", [
    {"name": " "}, {"name": "parent"}, {"name": "X", "date_of_birth": "05/03/1960"},
    {"name": "X", "date_of_birth": "05 MAR 2999"}, {"name": "X", "sex": "maybe"},
    {"name": "X", "blood_group": "A+"},
])
def test_unusable_details_are_refused(b, data):
    before = len(connect(b.data_dir).execute("SELECT * FROM people").fetchall())
    assert b.http.post("/people", data=data).status_code == 400
    assert len(connect(b.data_dir).execute("SELECT * FROM people").fetchall()) == before


def test_details_can_be_changed(b):
    r = b.http.post("/people/1", data={"name": "First Made Up", "blood_group": "O+", "blood_group_source": "card, 2020"})
    assert r.status_code == 200
    assert "First Made Up" in r.text and "O+" in r.text and "card, 2020" in r.text


def test_an_unknown_person_is_404(b):
    assert b.http.get("/people/99").status_code == 404


def test_with_one_person_the_upload_needs_no_choice(b):
    assert upload(b).status_code == 200


def test_with_two_people_the_choice_is_required_and_not_made_for_you(b):
    person = add_person(b)
    r = upload(b)
    assert r.status_code == 400 and b.reader.calls == 0
    assert "checked" not in b.http.get("/").text and "selected" not in b.http.get("/").text
    assert upload(b, person).status_code == 200
    assert connect(b.data_dir).execute("SELECT person_id FROM documents").fetchone()[0] == int(person)


def test_an_upload_for_an_unknown_person_is_refused(b):
    assert upload(b, 99).status_code == 400
    assert b.reader.calls == 0


def test_a_file_already_filed_for_someone_else_is_refused_and_not_sent(b):
    person = add_person(b)
    upload(b, 1)
    r = upload(b, person, name="copy.jpg")
    assert r.status_code == 409 and "Parent" in r.text
    assert b.reader.calls == 1
    assert connect(b.data_dir).execute("SELECT count(*) FROM documents").fetchone()[0] == 1


def test_the_review_page_says_whose_paper_it_is(b):
    person = add_person(b)
    assert "Second Made Up" in upload(b, person).text


def test_a_paper_can_be_moved_until_it_is_finished(b):
    person = add_person(b)
    r = upload(b, 1)
    b.doc = re.search(r"/documents/(\d+)/review$", str(r.url)).group(1)
    assert b.http.post(f"/documents/{b.doc}/person", data={"person_id": person}).status_code == 200
    b.basics(1)
    [(e, _)] = b.entries()
    b.post(e, "accept")
    b.finish()
    assert b.http.post(f"/documents/{b.doc}/person", data={"person_id": 1}).status_code == 409
    assert "Zyntrol" in b.http.get(f"/medicines?person={person}").text
    assert "Zyntrol" not in b.http.get("/medicines?person=1").text


def test_medicines_of_two_people_are_never_in_one_list(b):
    person = add_person(b)
    finish_one(b, 1, image_bytes(size=(300, 400)))
    finish_one(b, person, image_bytes(size=(310, 400)))
    page = b.http.get("/medicines").text
    assert len(re.findall(r'<table data-person="\d+"', page)) == 2
    assert page.index("Parent") < page.index("Zyntrol") < page.index("Second Made Up")


def test_contacts_are_kept_in_calling_order(b):
    for name, order in (("Zed Later", 2), ("Amy First", 1)):
        r = b.http.post("/people/1/contacts", data={
            "name": name, "relation": "family", "phone": "+91 00000 00000", "call_order": order})
        assert r.status_code == 200
    page = b.http.get("/people/1").text
    assert page.index("Amy First") < page.index("Zed Later")


@pytest.mark.parametrize("change", [{"phone": "call me"}, {"phone": "12"}, {"name": ""}, {"relation": ""}, {"call_order": "0"}])
def test_an_unusable_contact_is_refused(b, change):
    good = {"name": "Amy", "relation": "family", "phone": "+91 00000 00000", "call_order": "1"}
    assert b.http.post("/people/1/contacts", data={**good, **change}).status_code == 400


def test_a_contact_can_be_removed(b):
    b.http.post("/people/1/contacts", data={"name": "Amy", "relation": "family", "phone": "+91 00000 00000", "call_order": "1"})
    assert b.http.post("/contacts/1/remove").status_code == 200
    assert "Amy" not in b.http.get("/people/1").text


def test_the_first_page_warns_when_there_is_no_backup(b):
    assert 'data-backup="none"' in b.http.get("/").text
    conn = connect(b.data_dir)
    with conn:
        conn.execute("INSERT INTO backups (made_at, file_name) VALUES ('2026-12-26T10:00:00', 'x.dmg')")
    page = b.http.get("/").text
    assert 'data-backup="none"' not in page and "26 DEC 2026" in page
