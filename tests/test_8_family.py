"""More than one person. Spec: specs/family.md"""

import re
import sqlite3
from datetime import date

import pytest
from conftest import image_bytes, medicine
from test_6_review_app import Browser

from medbot import db
from medbot.dates import age_on
from medbot.db import connect

ZYN = medicine()
CONTACT = {"name": "Amy", "relation": "family", "phone": "+91 00000 00000", "call_order": "1"}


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
    {"name": "X", "blood_group": "A+"}, {"name": "X", "blood_group_source": "card, 2020"},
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


@pytest.mark.parametrize("change", [{"phone": "call me"}, {"phone": "12"}, {"phone": "1234567890123456"}, {"phone": "12+34567"},
                                    {"decision_order": "0"}, {"name": ""}, {"relation": ""}, {"call_order": "0"}])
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


def test_a_name_that_is_taken_is_refused_also_on_a_change(b):
    person = add_person(b)
    assert b.http.post(f"/people/{person}", data={"name": "PARENT"}).status_code == 400
    assert b.http.post(f"/people/{person}", data={"name": "SECOND made up"}).status_code == 200
    assert "SECOND made up" in b.http.get("/").text


def test_age_is_worked_out_on_the_day(b):
    assert age_on("1960-03-05", date(2026, 3, 4)) == 65
    assert age_on("1960-03-05", date(2026, 3, 5)) == 66
    person = add_person(b, date_of_birth="05 MAR 1960")
    assert f"Age</th><td>{age_on('1960-03-05', date.today())}<" in b.http.get(f"/people/{person}").text


def test_a_missing_date_of_birth_is_not_recorded(b):
    page = b.http.get("/people/1").text
    assert "Date of birth</th><td>not recorded<" in page and "Age</th><td>not recorded<" in page


def test_a_person_cannot_be_deleted(b):
    person = add_person(b)
    with pytest.raises(sqlite3.IntegrityError, match="cannot be deleted"):
        connect(b.data_dir).execute("DELETE FROM people WHERE id = ?", (person,))


def test_papers_are_listed_with_their_person(b):
    person = add_person(b)
    upload(b, person, name="paper.jpg")
    assert "paper.jpg" in b.http.get(f"/people/{person}").text
    assert "paper.jpg" not in b.http.get("/people/1").text
    row = next(row for row in b.http.get("/").text.split("<tr>") if "paper.jpg" in row)
    assert "Second Made Up" in row


def test_the_decision_order_is_kept(b):
    b.http.post("/people/1/contacts", data={**CONTACT, "decision_order": "7"})
    assert connect(b.data_dir).execute("SELECT decision_order FROM contacts").fetchone()[0] == 7
    assert "<td>7</td>" in b.http.get("/people/1").text


def test_the_upload_form_offers_each_person(b):
    assert 'name="person_id"' not in b.http.get("/").text
    person = add_person(b)
    assert re.findall(r'name="person_id" value="(\d+)"', b.http.get("/").text) == ["1", person]


@pytest.mark.parametrize("person", [None, 99])
def test_nothing_is_stored_without_a_usable_choice(b, person):
    add_person(b)
    before = set(b.data_dir.rglob("*"))
    assert upload(b, person).status_code == 400
    assert set(b.data_dir.rglob("*")) == before
    assert connect(b.data_dir).execute("SELECT count(*) FROM documents").fetchone()[0] == 0


def test_the_review_page_offers_the_move_only_to_a_known_person(b):
    person = add_person(b)
    r = upload(b, 1)
    move = re.search(r'action="(/documents/\d+/person)"', r.text).group(1)
    assert re.findall(r'name="person_id" value="(\d+)"', r.text) == [person]
    assert b.http.post(move, data={"person_id": 99}).status_code == 400
    assert b.http.post(move).status_code == 400
    assert connect(b.data_dir).execute("SELECT person_id FROM documents").fetchone()[0] == 1


@pytest.fixture
def second_upload_too_early(b, monkeypatch):
    """The first check of the next upload finds nothing, as if the other upload was a moment later."""
    upload(b, 1)
    real, checks = db.find_document, []

    def find(conn, sha256):
        checks.append(sha256)
        return None if len(checks) == 1 else real(conn, sha256)

    monkeypatch.setattr(db, "find_document", find)


def test_two_uploads_at_once_do_not_file_a_paper_for_two_people(b, second_upload_too_early):
    person = add_person(b)
    r = upload(b, person)
    assert r.status_code == 409 and "Parent" in r.text
    assert b.reader.calls == 1
    assert connect(b.data_dir).execute("SELECT count(*) FROM documents").fetchone()[0] == 1


def test_a_double_click_on_upload_opens_the_document(b, second_upload_too_early):
    r = upload(b, 1)
    assert r.status_code == 200 and str(r.url).endswith("/documents/1/review")
    assert b.reader.calls == 1


def test_finishing_goes_to_the_medicines_of_that_person(b):
    person = add_person(b)
    r = finish_one(b, person, image_bytes())
    assert str(r.url).endswith(f"/medicines?person={person}")


@pytest.mark.parametrize("unknown", ["99", "9" * 20, "x"])
@pytest.mark.parametrize("method, path, data", [
    ("GET", "/people/{}", None),
    ("GET", "/medicines?person={}", None),
    ("POST", "/people/{}", {"name": "X"}),
    ("POST", "/people/{}/contacts", CONTACT),
    ("POST", "/contacts/{}/remove", None),
    ("POST", "/documents/{}/person", {"person_id": "1"}),
])
def test_unknown_ids_are_404_with_a_way_back(b, unknown, method, path, data):
    r = b.http.request(method, path.format(unknown), data=data, follow_redirects=False)
    assert r.status_code == 404
    assert '<a href="/">Go back</a>' in r.text


def test_an_upload_without_a_file_is_explained(b):
    r = b.http.post("/documents", data={"person_id": "1"})
    assert r.status_code == 400 and "Choose a photo or PDF" in r.text and "Go back" in r.text


NEW_POSTS = [("/people", {"name": "X"}), ("/people/1", {"name": "X"}), ("/people/1/contacts", CONTACT),
             ("/contacts/1/remove", {}), ("/documents/1/person", {"person_id": "1"})]


@pytest.mark.parametrize("path, data", NEW_POSTS)
def test_new_routes_redirect_with_303_and_refuse_other_websites(b, path, data):
    upload(b, 1)
    b.http.post("/people/1/contacts", data=CONTACT)
    assert b.http.post(path, data=data, headers={"origin": "http://evil.example"}).status_code == 403
    assert b.http.post(path, data=data, headers={"host": "evil.example"}).status_code == 400
    assert b.http.post(path, data=data, follow_redirects=False).status_code == 303
