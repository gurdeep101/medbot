"""What a person takes now, typed by hand. Spec: specs/current-medicines.md"""

import re
import sqlite3
from datetime import date, timedelta

import pytest
from conftest import image_bytes, medicine, prescription
from test_6_review_app import Browser

from medbot.db import connect

ZYN = dict(name="Zyntrol", strength="500 mg", site="mouth", frequency="1-0-1", source="strip")
PEN = dict(name="Glarivex", site="injection", dose_morning="10 units", dose_evening="6 units", high_risk="1", source="pen")


@pytest.fixture
def b(tmp_path):
    return Browser(tmp_path, medicine(name="Quorvex"))


def add(b, person=1, **values):
    return b.http.post(f"/people/{person}/current", data=values)


def rows(b, person=1):
    return re.findall(r'data-med-id="(\d+)" data-state="(\w+)"', b.http.get(f"/people/{person}/current").text)


def page(b, person=1):
    return b.http.get(f"/people/{person}/current").text


def check(b, **changes):
    return b.http.post("/people/1/current/check", data={"checked_by": "Made Up", "checked_against": "strips and bottles", **changes})


def test_an_empty_list_does_not_say_that_nothing_is_taken(b):
    assert "does not mean" in page(b)


def test_add_a_medicine(b):
    assert add(b, **ZYN).status_code == 200
    assert rows(b) == [("1", "active")]
    for text in ("Zyntrol", "500 mg", "1-0-1", "strip"):
        assert text in page(b)


def test_amounts_that_differ_by_time_are_shown_with_the_time(b):
    add(b, **PEN)
    text = re.sub(r"<[^>]+>|\s+", " ", page(b))
    text = re.sub(r" +", " ", text)
    assert "morning: 10 units" in text and "evening: 6 units" in text
    assert "noon:" not in text and "HIGH RISK" in text


@pytest.mark.parametrize("change", [
    {"name": ""}, {"source": ""}, {"frequency": ""}, {"site": ""}, {"site": "ear"},
    {"started_on": "05/03/2026"}, {"started_on": "05 MAR 2999"}, {"dose_morning": "10"},
])
def test_unusable_entries_are_refused(b, change):
    assert add(b, **{**ZYN, **change}).status_code == 400
    assert rows(b) == []


@pytest.mark.parametrize("change, hint", [({"strength": "75"}, "strength"), ({"strength": ""}, "strength"), ({"frequency": "12-10-14"}, "frequency")])
def test_text_the_app_does_not_understand_is_kept_and_marked(b, change, hint):
    assert add(b, **{**ZYN, **change}).status_code == 200
    assert f'data-check="{hint}"' in page(b)


def test_an_interval_is_never_shown_as_daily(b):
    add(b, **{**ZYN, "frequency": "once a week"})
    assert "NOT DAILY" in page(b)


def test_a_dose_change_is_a_stop_and_a_new_entry(b):
    add(b, **ZYN)
    assert b.http.post("/current/1/stop", data={"stopped_on": "05 DEC 2026", "stop_reason": "dose changed"}).status_code == 200
    add(b, **{**ZYN, "strength": "250 mg"})
    assert rows(b) == [("2", "active")]
    assert "dose changed" in page(b)
    assert b.http.post("/current/1/stop", data={"stopped_on": "05 DEC 2026", "stop_reason": "x"}).status_code == 409


def test_a_stop_needs_a_date_and_a_reason(b):
    add(b, **ZYN)
    assert b.http.post("/current/1/stop", data={"stopped_on": "05 DEC 2026", "stop_reason": " "}).status_code == 400
    assert b.http.post("/current/1/stop", data={"stopped_on": "", "stop_reason": "x"}).status_code == 400
    assert rows(b) == [("1", "active")]


def test_entries_cannot_be_edited_or_deleted_in_the_database(b):
    add(b, **ZYN)
    conn = connect(b.data_dir)
    for sql in ("UPDATE medications SET strength = '5 mg'", "UPDATE medications SET high_risk = 1", "DELETE FROM medications"):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(sql)


def test_a_pause_without_a_restart_date_says_so(b):
    add(b, **ZYN)
    assert b.http.post("/current/1/pause", data={"paused_on": "05 DEC 2026", "told_by": "Dr Made Up"}).status_code == 200
    assert rows(b) == [("1", "paused")]
    assert "No restart date recorded" in page(b) and "Dr Made Up" in page(b)
    assert b.http.post("/current/1/pause", data={"paused_on": "06 DEC 2026", "told_by": "x"}).status_code == 409
    assert b.http.post("/current/1/restart", data={"restarted_on": "10 DEC 2026"}).status_code == 200
    assert rows(b) == [("1", "active")]
    assert b.http.post("/current/1/restart", data={"restarted_on": "10 DEC 2026"}).status_code == 409


def test_a_restart_before_the_pause_is_refused(b):
    add(b, **ZYN)
    b.http.post("/current/1/pause", data={"paused_on": "05 DEC 2026", "told_by": "Dr Made Up"})
    assert b.http.post("/current/1/restart", data={"restarted_on": "01 DEC 2026"}).status_code == 400


def test_a_passed_end_date_asks_and_does_not_remove(b):
    add(b, **ZYN, planned_end="05 DEC 2025")
    assert rows(b) == [("1", "active")]
    assert 'data-check="planned_end"' in page(b)


def test_the_check_of_the_whole_list(b):
    add(b, **ZYN)
    assert 'data-list="never checked"' in page(b)
    assert check(b).status_code == 200
    assert 'data-list="checked"' in page(b)
    add(b, **PEN)
    assert 'data-list="changed since the check"' in page(b)
    check(b)
    assert 'data-list="checked"' in page(b)
    b.http.post("/current/1/pause", data={"paused_on": "05 DEC 2026", "told_by": "Dr Made Up"})
    assert 'data-list="changed since the check"' in page(b)


def test_an_old_check_is_marked_old(b):
    add(b, **ZYN)
    check(b)
    conn = connect(b.data_dir)
    for days, state in ((30, "checked"), (31, "check is old")):
        with conn:
            conn.execute("UPDATE medication_checks SET checked_on = ?", ((date.today() - timedelta(days=days)).isoformat(),))
        assert f'data-list="{state}"' in page(b)


@pytest.mark.parametrize("change", [{"checked_by": ""}, {"checked_against": "memory"}])
def test_a_check_says_who_and_against_what(b, change):
    assert check(b, **change).status_code == 400


def finish_prescription(b, date="2026-12-05", size=(300, 400), person="1", **changes):
    """Confirms one made-up line of a new prescription. Returns its document number."""
    b.reader.answer = prescription(medicine(**{"name": "Quorvex", **changes}))
    r = b.http.post("/documents", data={"person_id": person}, files={"file": ("a.jpg", image_bytes(size=size))})
    b.doc = re.search(r"/documents/(\d+)/review$", str(r.url)).group(1)
    b.basics(1, date)
    [(e, state)] = b.entries()
    values = dict(name="Quorvex", strength="500 mg", frequency="1-0-1", duration="5 days", instructions="after food", action="take") | changes
    b.post(e, "accept") if state == "ready" else b.post(e, "type", **values)
    assert b.finish().status_code == 200
    return b.doc


def keys(b, what, person=1):
    return re.findall(rf'data-{what}="([\w-]+)"', page(b, person))


def test_a_prescription_suggests_and_never_changes_the_list(b):
    finish_prescription(b)
    assert rows(b) == []
    [key] = keys(b, "suggestion")
    form = b.http.get(f"/people/1/current?from={key}").text
    assert f'data-form="{key}"' in form
    for text in ('value="Quorvex"', 'value="500 mg"', 'value="1-0-1"', "05 DEC 2026"):
        assert text in form
    assert rows(b) == []


def test_a_suggestion_becomes_an_entry_only_through_the_form(b):
    doc = finish_prescription(b)
    [key] = keys(b, "suggestion")
    add(b, **{**ZYN, "name": "Quorvex", "from": key, "source": "a.jpg"})
    assert len(rows(b)) == 1 and keys(b, "suggestion") == []
    assert str(connect(b.data_dir).execute("SELECT document_id FROM medications").fetchone()[0]) == doc


def test_not_taken_now_removes_the_suggestion_and_nothing_else(b):
    finish_prescription(b)
    [key] = keys(b, "suggestion")
    assert b.http.post("/people/1/current/answer", data={"key": key}).status_code == 200
    assert keys(b, "suggestion") == [] and "Quorvex" in b.medicines()
    assert b.http.post("/people/1/current/answer", data={"key": "rx-99"}).status_code == 404


def test_only_the_newest_paper_counts_for_each_medicine(b):
    finish_prescription(b, "2025-01-05", (300, 400), strength="250 mg")
    finish_prescription(b, "2026-12-05", (310, 400))
    [key] = keys(b, "suggestion")
    assert 'value="500 mg"' in b.http.get(f"/people/1/current?from={key}").text


def test_a_medicine_that_the_newest_paper_stops_is_not_suggested(b):
    finish_prescription(b, "2025-01-05", (300, 400))
    finish_prescription(b, "2026-12-05", (310, 400), action="stop")
    assert keys(b, "suggestion") == []


@pytest.mark.parametrize("changes", [{"action": "stop"}, {"strength": "250 mg"}, {"frequency": "1-0-0", "times_per_day": 1}])
def test_a_newer_paper_that_differs_gives_a_notice_and_changes_nothing(b, changes):
    add(b, **{**ZYN, "name": "quorvex"})
    finish_prescription(b, **changes)
    assert rows(b) == [("1", "active")]
    [key] = keys(b, "notice")
    b.http.post("/people/1/current/answer", data={"key": key})
    assert keys(b, "notice") == []


def test_a_paper_that_agrees_gives_no_notice(b):
    add(b, **{**ZYN, "name": "Quorvex"})
    finish_prescription(b)
    assert keys(b, "notice") == [] and keys(b, "suggestion") == []


def test_a_medicine_stopped_after_the_paper_is_not_suggested_again(b):
    add(b, **{**ZYN, "name": "Quorvex"})
    b.http.post("/current/1/stop", data={"stopped_on": "10 DEC 2026", "stop_reason": "x"})
    finish_prescription(b, "2026-12-05")
    assert keys(b, "suggestion") == []


def test_lists_of_two_people_are_separate(b):
    b.http.post("/people", data={"name": "Second Made Up"})
    add(b, 2, **ZYN)
    assert rows(b, 1) == [] and len(rows(b, 2)) == 1


def test_typed_text_is_escaped(b):
    add(b, **{**ZYN, "name": "<script>x</script>"})
    assert "<script>x" not in page(b)
