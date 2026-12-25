from pathlib import Path

import pytest

from medbot.report import LabelRow, ReadRow, build_report, format_report, load_labels, upper_bound

V = dict(name="Zyntrol", strength="500 mg", frequency="1-0-1", duration="5 days")


def label(line=1, **c):
    return LabelRow(**{"document": "a.jpg", "page": 1, "line": line, **V, **c})


def read(line=1, **c):
    return ReadRow(**{"document": "a.jpg", "page": 1, "line": line, **V, **c})


def counts(report, field):
    c = report.fields[field]
    return c.correct, c.false_alarm, c.flagged_error, c.silent_error


def run(labels, reads):
    return build_report(labels, reads, {"a.jpg"})


def test_all_correct():
    r = run([label()], [read(strength="500mg")])
    assert all(counts(r, f) == (1, 0, 0, 0) for f in r.fields)
    assert set(r.fields) == {"name", "strength", "frequency", "duration", "instructions", "action"}
    assert (r.labelled, r.read, r.missed, r.extra, r.silent_errors) == (1, 1, 0, 0, [])


def test_wrong_and_not_flagged_is_silent():
    r = run([label()], [read(strength="50 mg")])
    assert counts(r, "strength") == (0, 0, 0, 1)
    assert [(e.document, e.line, e.field) for e in r.silent_errors] == [("a.jpg", 1, "strength")]


def test_a_flag_covers_the_whole_entry_because_all_fields_are_retyped():
    r = run([label()], [read(strength="50 mg", flagged=True)])
    assert counts(r, "strength") == (0, 0, 1, 0)
    assert counts(r, "name") == (0, 1, 0, 0)
    assert r.silent_errors == []
    assert r.read_flagged == 1


def test_missed_medicine_is_a_silent_error():
    r = run([label(), label(2, name="Brolax")], [read()])
    assert r.missed == 1
    assert [(e.line, e.field) for e in r.silent_errors] == [(2, "medicine")]


def test_missed_first_line_does_not_shift_the_rest():
    r = run([label(1, name="Brolax"), label(2)], [read(1)])
    assert r.missed == 1
    assert counts(r, "name") == (1, 0, 0, 0)


def test_similar_name_is_a_name_error_not_a_missed_medicine():
    r = run([label()], [read(name="Zyntrel")])
    assert (r.missed, r.extra) == (0, 0)
    assert counts(r, "name") == (0, 0, 0, 1)


def test_unreadable_name_is_paired_by_line():
    r = run([label()], [read(name=None, flagged=True)])
    assert (r.missed, r.extra) == (0, 0)
    assert counts(r, "name") == (0, 0, 1, 0)


def test_invented_medicine():
    r = run([label()], [read(), read(2, name="Quorvex")])
    assert r.extra == 1
    assert [(e.line, e.field) for e in r.silent_errors] == [(2, "medicine")]


def test_stopped_medicine_read_as_current_is_silent():
    r = run([label(action="stop")], [read()])
    assert counts(r, "action") == (0, 0, 0, 1)


def test_label_unclear():
    unclear = [label(name="UNCLEAR")]
    assert counts(run(unclear, [read(name=None, flagged=True)]), "name") == (1, 0, 0, 0)
    assert counts(run(unclear, [read()]), "name") == (0, 0, 0, 1)


def test_documents_not_read_are_listed_and_not_counted():
    r = run([label(), label(document="b.jpg")], [read()])
    assert r.not_run == ["b.jpg"]
    assert r.labelled == 1


@pytest.mark.parametrize("errors, total, expected", [(0, 25, 0.113), (0, 300, 0.010), (1, 25, 0.176), (25, 25, 1.0)])
def test_upper_bound(errors, total, expected):
    assert upper_bound(errors, total) == pytest.approx(expected, abs=0.001)


def test_upper_bound_with_no_data_is_one():
    assert upper_bound(0, 0) == 1.0


def test_load_labels(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text(
        "document,page,line,handwritten,name,strength,frequency,duration,instructions,action\n"
        "a.jpg,1,1,yes,Zyntrol,500 mg,1-0-1,5 days,,\n"
        "a.jpg,1,2,no,Brolax,,SOS,,,stop\n",
        encoding="utf-8-sig",
    )
    first, second = load_labels(path)
    assert first == label(handwritten=True)
    assert (second.strength, second.duration, second.action, second.handwritten) == (None, None, "stop", False)


@pytest.mark.parametrize("row", ["a.jpg,1,x,yes,Zyntrol,500 mg,1-0-1,5 days,,take", "a.jpg,1,1,yes,,500 mg,1-0-1,5 days,,take"])
def test_bad_label_row_names_the_row(tmp_path, row):
    path = tmp_path / "labels.csv"
    path.write_text("document,page,line,handwritten,name,strength,frequency,duration,instructions,action\n" + row + "\n")
    with pytest.raises(ValueError, match="row 2"):
        load_labels(path)


def test_printed_report_leads_with_the_result_and_states_the_limit():
    text = format_report(run([label()], [read(strength="50 mg")]))
    assert text.splitlines()[0].startswith("FAIL: 1 silent error")
    assert "a.jpg" in text and "strength" in text
    clean = format_report(run([label()], [read()]))
    assert clean.splitlines()[0].startswith("0 silent errors in 1 medicine")
    assert "95%" in clean


def test_nothing_compared_does_not_look_like_a_pass():
    text = format_report(build_report([label()], [], set()))
    assert text.startswith("Nothing compared")
    assert "a.jpg" in text and "0 silent errors" not in text


def test_a_file_without_labels_is_left_out():
    r = build_report([label()], [read(), read(document="b.jpg")], {"a.jpg", "b.jpg"})
    assert (r.read, r.extra, r.silent_errors) == (1, 0, [])


def test_an_extra_medicine_fails_but_does_not_raise_the_limit():
    clean = format_report(run([label()], [read()])).splitlines()
    extra = format_report(run([label()], [read(), read(2, name="Quorvex")])).splitlines()
    assert extra[0].startswith("FAIL") and extra[1] == clean[1]


GOOD_ROW = "a.jpg,1,1,no,Zyntrol,500 mg,1-0-1,5 days,,take"


@pytest.mark.parametrize("second", [
    GOOD_ROW,
    "a.jpg,1,2,maybe,Brolax,,SOS,,,take",
    "a.jpg,1,2,no,Brolax,,SOS,,,stopp",
])
def test_repeated_row_or_typo_names_the_row(tmp_path, second):
    path = tmp_path / "labels.csv"
    header = "document,page,line,handwritten,name,strength,frequency,duration,instructions,action"
    path.write_text("\n".join([header, GOOD_ROW, second]) + "\n")
    with pytest.raises(ValueError, match="row 3"):
        load_labels(path)


def test_the_sample_labels_load():
    assert len(load_labels(Path(__file__).parent.parent / "samples/sample-labels.csv")) == 8


def test_a_wrong_instruction_is_a_silent_error():
    r = run([label(instructions="after food")], [read(instructions="before food")])
    assert counts(r, "instructions") == (0, 0, 0, 1)
