"""The history of one person. Spec: specs/timeline.md"""

import re

import pytest
from conftest import medicine
from test_10_upload import Uploads, picture
from test_11_current_medicines import ZYN, add
from test_12_health_facts import CONDITION, OPERATION, close, fact


@pytest.fixture
def b(tmp_path):
    return Uploads(tmp_path, medicine())


def history(b, person=1, more=""):
    return b.http.get(f"/people/{person}/timeline{more}").text


def test_newest_first_with_partial_and_unknown_dates(b):
    for since in ("unknown", "2011", "DEC 2020", "05 DEC 2020", "2020", "01 JAN 2020"):
        fact(b, "procedures", **{**OPERATION, "done_on": since})
    assert re.findall(r'data-on="([\w-]+)"', history(b)) == ["2020", "2020-12", "2020-12-05", "2020-01-01", "2011", "unknown"]


def test_every_kind_of_event_is_there(b):
    fact(b, "conditions", **CONDITION)
    fact(b, "procedures", **OPERATION)
    add(b, **ZYN, started_on="05 MAR 2020")
    b.http.post("/current/1/stop", data={"stopped_on": "05 MAR 2021", "stop_reason": "x"})
    b.add(("a.jpg", picture()))
    b.paper(kind="imaging", title="Made up scan")
    page = history(b)
    for text in ("made up condition", "made up implant, right", "medicine started", "medicine stopped", "Made up scan"):
        assert text in page
    assert "/documents/1/review" in page


def test_a_closed_fact_is_not_there(b):
    fact(b, "conditions", **CONDITION)
    close(b, "conditions", 1)
    assert "made up condition" not in history(b)


def test_bills_are_hidden_and_counted(b):
    b.add(("a.jpg", picture()))
    b.paper(kind="bill", title="Made up bill", may_send="")
    assert "Made up bill" not in history(b) and 'data-hidden="1"' in history(b)
    assert "Made up bill" in history(b, more="?all=1")


def test_two_people_never_share_a_history(b):
    b.http.post("/people", data={"name": "Second Made Up"})
    fact(b, "conditions", **CONDITION)
    assert "made up condition" not in history(b, 2)
    assert b.http.get("/people/99/timeline").status_code == 404
