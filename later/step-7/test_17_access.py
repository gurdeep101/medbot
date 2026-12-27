"""Who sees what from another device. Spec: specs/phone-access.md"""

import re

import pytest
from conftest import image_bytes, medicine
from fastapi.testclient import TestClient
from test_6_review_app import Reader
from test_12_health_facts import ALLERGY

from medbot import access
from medbot.app import create_app
from medbot.config import Settings
from medbot.db import connect

HOST = "medbot.made-up.ts.net"
BOSS, WIFE, SON = "boss@example.com", "view@example.com", "emergency@example.com"


class Family:
    def __init__(self, tmp_path):
        self.data_dir, self.reader = tmp_path, Reader(medicine())
        self.app = create_app(Settings(data_dir=tmp_path, family_host=HOST), self.reader)
        conn = connect(tmp_path)
        access.allow(conn, BOSS, "manage", [])
        self.boss = self.phone(BOSS)
        self.boss.post("/people", data={"name": "Second Made Up"})
        access.allow(conn, WIFE, "view", [1])
        access.allow(conn, SON, "emergency", [1])

    def phone(self, login, host=HOST):
        headers = {"tailscale-user-login": login} if login else {}
        return TestClient(self.app, base_url=f"http://{host}", headers=headers | {"origin": f"https://{HOST}"})


@pytest.fixture
def f(tmp_path):
    return Family(tmp_path)


def test_without_the_family_setting_nothing_changes(tmp_path):
    http = TestClient(create_app(Settings(data_dir=tmp_path), Reader(medicine())), base_url="http://127.0.0.1")
    assert http.get("/").status_code == 200
    assert http.get("/", headers={"host": HOST}).status_code == 400


@pytest.mark.parametrize("login", [None, "", "stranger@example.com"])
def test_an_unknown_person_gets_nothing(f, login):
    r = f.phone(login).get("/people/1/emergency")
    assert r.status_code == 403 and "Parent" not in r.text


def test_the_server_itself_is_not_trusted_without_a_sign_in(f):
    assert f.phone(None, "127.0.0.1").get("/").status_code in (400, 403)


def test_a_manager_can_do_everything_behind_the_https_proxy(f):
    assert f.boss.get("/").status_code == 200
    r = f.boss.post("/documents", data={"person_id": "2"}, files={"file": ("a.jpg", image_bytes())})
    assert r.status_code == 200 and f.reader.calls == 1


def test_a_post_from_another_website_is_still_refused(f):
    assert f.boss.post("/people", data={"name": "X"}, headers={"origin": "https://evil.example"}).status_code == 403
    assert f.boss.post("/people", data={"name": "X"}, headers={"origin": f"http://{HOST}"}).status_code == 403


@pytest.mark.parametrize("path, view, emergency", [
    ("/", 200, 200), ("/people/1/emergency", 200, 200), ("/people/1", 200, 403), ("/people/1/facts", 200, 403),
    ("/people/1/current", 200, 403), ("/people/1/timeline", 200, 403), ("/people/2/emergency", 403, 403), ("/people/2", 403, 403),
    ("/upload", 403, 403), ("/medicines", 403, 403), ("/medicines?person=1", 200, 403), ("/medicines?person=2", 403, 403),
    ("/access", 403, 403), ("/files/1", 403, 403), ("/people/99", 403, 403), ("/something-new", 403, 403),
])
def test_each_role_sees_only_its_pages(f, path, view, emergency):
    assert f.phone(WIFE).get(path).status_code == view
    assert f.phone(SON).get(path).status_code == emergency


def test_the_first_page_names_only_the_people_you_may_see(f):
    for login in (WIFE, SON):
        page = f.phone(login).get("/").text
        assert "Parent" in page and "Second Made Up" not in page
        assert "<form" not in page


def test_a_paper_of_someone_else_cannot_be_opened(f):
    f.boss.post("/documents", data={"person_id": "1"}, files={"file": ("a.jpg", image_bytes())})
    f.boss.post("/documents", data={"person_id": "2"}, files={"file": ("b.jpg", image_bytes(size=(320, 400)))})
    for tail in ("file", "review"):
        assert f.phone(WIFE).get(f"/documents/1/{tail}").status_code == 200
        assert f.phone(WIFE).get(f"/documents/2/{tail}").status_code == 403
        assert f.phone(SON).get(f"/documents/1/{tail}").status_code == 403


@pytest.mark.parametrize("path", ["/people/1/facts/allergies", "/people/1/current", "/upload", "/access", "/people"])
def test_only_a_manager_can_change_anything(f, path):
    for login in (WIFE, SON):
        assert f.phone(login).post(path, data=ALLERGY).status_code == 403
    assert connect(f.data_dir).execute("SELECT count(*) FROM allergies").fetchone()[0] == 0


def test_a_manager_adds_and_removes_access_in_the_app(f):
    new = "new@example.com"
    assert f.boss.post("/access", data={"login": new, "role": "emergency", "person_id": ["2"]}).status_code == 200
    assert f.phone("NEW@example.com").get("/people/2/emergency").status_code == 200
    assert f.boss.post("/access/remove", data={"login": new}).status_code == 200
    assert f.phone(new).get("/people/2/emergency").status_code == 403


@pytest.mark.parametrize("data", [{"login": "x", "role": "view", "person_id": ["1"]}, {"login": "a@b.c", "role": "king", "person_id": ["1"]},
                                  {"login": "a@b.c", "role": "view"}, {"login": "a@b.c", "role": "view", "person_id": ["9"]}])
def test_unusable_access_is_refused(f, data):
    assert f.boss.post("/access", data=data).status_code == 400


def test_the_last_manager_cannot_be_removed_or_reduced(f):
    assert f.boss.post("/access/remove", data={"login": BOSS}).status_code == 409
    assert f.boss.post("/access", data={"login": BOSS, "role": "view", "person_id": ["1"]}).status_code == 409


def test_every_visit_is_logged_also_a_refused_one(f):
    f.phone(WIFE).get("/people/1")
    f.phone("stranger@example.com").get("/people/1")
    rows = [tuple(r) for r in connect(f.data_dir).execute("SELECT login, path, status FROM access_log ORDER BY id DESC LIMIT 2")]
    assert rows == [("stranger@example.com", "/people/1", 403), (WIFE, "/people/1", 200)]
    assert WIFE in f.boss.get("/access").text


def test_only_the_emergency_screen_is_kept_on_the_phone(f):
    r = f.phone(SON).get("/offline.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    page = f.phone(SON).get("/people/1/emergency")
    assert "/offline.js" in page.text and re.search(r'data-made="\d{4}-\d\d-\d\dT', page.text)
    assert page.headers["cache-control"] == "no-cache"
    assert f.phone(WIFE).get("/people/1").headers["cache-control"] == "no-store"


def test_a_folder_that_was_moved_to_the_server_is_not_opened_again(tmp_path):
    connect(tmp_path).close()
    (tmp_path / "MOVED").write_text("to the server")
    with pytest.raises(access.Moved):
        create_app(Settings(data_dir=tmp_path), Reader(medicine()))
