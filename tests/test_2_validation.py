import pytest
from conftest import TODAY, medicine, prescription

from medbot.validation import blank_unclear, check_document, check_medicines


def codes(*medicines) -> list[set[tuple[str, str]]]:
    return [{(f.field, f.code) for f in flags} for flags in check_medicines(prescription(*medicines))]


def test_clean_entry_has_no_flags():
    assert codes(medicine()) == [set()]


@pytest.mark.parametrize("changes, expected", [
    ({"name": None}, ("name", "missing")),
    ({"strength": None}, ("strength", "missing")),
    ({"frequency": None, "times_per_day": None}, ("frequency", "missing")),
    ({"strength": "500"}, ("strength", "not_understood")),
    ({"frequency": "as directed", "times_per_day": None}, ("frequency", "not_understood")),
    ({"duration": "5/7"}, ("duration", "not_understood")),
    ({"times_per_day": 1}, ("frequency", "times_per_day_disagrees")),
    ({"times_per_day": None}, ("frequency", "times_per_day_disagrees")),
    ({"frequency": "once a week", "times_per_day": 1}, ("frequency", "times_per_day_disagrees")),
    ({"frequency": "9-0-9"}, ("frequency", "implausible")),
    ({"strength": "0 mg"}, ("strength", "implausible")),
    ({"strength": "5000 mg"}, ("strength", "implausible")),
    ({"strength": "25 g"}, ("strength", "implausible")),
    ({"strength": "9000 mcg"}, ("strength", "implausible")),
    ({"line_text": "Tab Zyntrel 500 mg 1-0-1 5 days"}, ("name", "not_in_line")),
    ({"line_text": "Tab Zyntrol 50 mg 1-0-1 5 days"}, ("strength", "not_in_line")),
    ({"line_text": "Tab Zyntrol 500 mg 1-0-0 5 days"}, ("frequency", "not_in_line")),
    ({"action": "stop"}, ("action", "not_take")),
    ({"action": "unclear"}, ("action", "not_take")),
    ({"form": "Eye drops", "frequency": "OD", "times_per_day": 1}, ("frequency", "od_may_mean_right_eye")),
])
def test_one_problem_gives_one_flag(changes, expected):
    assert codes(medicine(**changes)) == [{expected}]


def test_missing_duration_is_not_flagged():
    assert codes(medicine(duration=None)) == [set()]


def test_weekly_and_as_needed_are_valid():
    assert codes(
        medicine(frequency="once a week", times_per_day=None),
        medicine(name="Brolax", frequency="SOS", times_per_day=None, line=2),
    ) == [set(), set()]


def test_high_dose_vitamin_is_plausible():
    assert codes(medicine(strength="60,000 IU")) == [set()]


def test_same_name_twice_flags_both():
    assert codes(medicine(), medicine(name="ZYNTROL", line=2)) == [{("name", "duplicate")}] * 2


@pytest.mark.parametrize("field", ["name", "strength", "frequency", "duration"])
def test_unclear_value_is_blanked_and_flagged(field):
    before = prescription(medicine(unclear_fields=[field]))
    after = blank_unclear(before)
    assert getattr(after.medicines[0], field) is None
    assert getattr(before.medicines[0], field) is not None
    assert (field, "unclear") in codes(after.medicines[0])[0]
    assert (field, "missing") not in codes(after.medicines[0])[0]


def test_unclear_frequency_also_blanks_times_per_day():
    after = blank_unclear(prescription(medicine(unclear_fields=["frequency"])))
    assert after.medicines[0].times_per_day is None


def test_messages_do_not_reveal_the_reading():
    bad = medicine(strength="5000 mg", frequency="9-0-9", times_per_day=1, action="stop")
    for flag in check_medicines(prescription(bad))[0]:
        assert flag.message
        for value in ("Zyntrol", "5000", "9-0-9"):
            assert value not in flag.message


@pytest.mark.parametrize("changes, code", [
    ({"date_text": None}, "missing"),
    ({"date_text": None, "date_unclear": True}, "unclear"),
    ({"date_text": "03/25/2026"}, "not_understood"),
    ({"date_text": "25/12/2026"}, "in_future"),
])
def test_document_date(changes, code):
    assert [(f.field, f.code) for f in check_document(prescription(medicine(), **changes), TODAY)] == [("date", code)]


def test_no_medicines_is_flagged():
    assert [(f.field, f.code) for f in check_document(prescription(), TODAY)] == [("document", "no_medicines")]


def test_good_document_has_no_flags():
    assert check_document(prescription(medicine()), TODAY) == []


@pytest.mark.parametrize("field, value, line_text", [
    ("strength", "5 mg", "Tab Zyntrol 2.5 mg 1-0-1 5 days"),
    ("strength", "5 mg", "Tab Zyntrol 25 mg 1-0-1 5 days"),
    ("strength", "5 mg", "Tab Zyntrol .5 mg 1-0-1 5 days"),
    ("frequency", "1-0-1", "Tab Zyntrol 500 mg 1-0-1-1 5 days"),
    ("duration", "5 days", "Tab Zyntrol 500 mg 1-0-1 15 days"),
    ("name", "Zyntrol", "Tab Zyntrolex 500 mg 1-0-1 5 days"),
])
def test_a_piece_of_a_longer_word_or_number_is_not_in_the_line(field, value, line_text):
    changes = {field: value, "line_text": line_text}
    assert (field, "not_in_line") in codes(medicine(**changes))[0]


@pytest.mark.parametrize("line_text", [
    "Tab.Zyntrol500mg 1-0-1x5 days",
    "Tab Zyntrol 500 mg, 1 - 0 - 1, 5 days",
])
def test_joined_or_punctuated_writing_is_still_found(line_text):
    assert codes(medicine(line_text=line_text)) == [set()]


@pytest.mark.parametrize("field, value, line_text", [
    ("strength", "500 mg", "Tab Zyntrol 500 mg + 125 mg 1-0-1 5 days"),
    ("strength", "125 mg", "Tab Zyntrol 500 mg + 125 mg 1-0-1 5 days"),
    ("strength", "250 mg", "Tab Zyntrol 250 mg/5 ml 1-0-1 5 days"),
    ("name", "Zyntrol", "Tab Zyntrol + Brolax 500 mg 1-0-1 5 days"),
])
def test_one_part_of_a_combination_is_flagged(field, value, line_text):
    assert (field, "not_in_line") in codes(medicine(**{field: value, "line_text": line_text}))[0]


def test_a_slash_in_front_of_a_name_is_not_a_combination():
    assert codes(medicine(line_text="T/Zyntrol 500 mg 1-0-1 5 days")) == [set()]


def test_an_unclear_instruction_is_blanked_and_flagged():
    after = blank_unclear(prescription(medicine(unclear_fields=["instructions"])))
    assert after.medicines[0].instructions is None
    assert codes(after.medicines[0]) == [{("instructions", "unclear")}]


def test_an_instruction_must_be_in_the_line():
    changes = {"instructions": "before food", "line_text": "Tab Zyntrol 500 mg 1-0-1 5 days after food"}
    assert codes(medicine(**changes)) == [{("instructions", "not_in_line")}]


def test_a_missing_instruction_is_not_flagged():
    assert codes(medicine(instructions=None)) == [set()]
