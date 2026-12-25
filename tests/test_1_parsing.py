"""First group to make pass. Spec: specs/validation.md"""

from datetime import date

import pytest

from medbot.parsing import (
    Duration, Frequency, Strength, parse_duration, parse_frequency, parse_indian_date, parse_strength, same_value,
)


@pytest.mark.parametrize("text, slots, times", [
    ("1-0-1", (1, 0, 1), 2),
    ("1-1-1", (1, 1, 1), 3),
    ("0-0-1", (0, 0, 1), 1),
    ("1-0-0", (1, 0, 0), 1),
    ("2-0-2", (2, 0, 2), 2),
    ("1-1-1-1", (1, 1, 1, 1), 4),
    (" 1 - 0 - 1 ", (1, 0, 1), 2),
    ("1\u20130\u20131", (1, 0, 1), 2),
    ("1+0+1", (1, 0, 1), 2),
    ("1/2-0-1/2", (0.5, 0, 0.5), 2),
    ("\u00bd-0-\u00bd", (0.5, 0, 0.5), 2),
])
def test_slot_notation(text, slots, times):
    f = parse_frequency(text)
    assert (f.kind, f.slots, f.times_per_day) == ("daily", slots, times)


@pytest.mark.parametrize("text, times", [
    ("OD", 1), ("o.d.", 1), ("once a day", 1), ("once daily", 1),
    ("BD", 2), ("B.D.", 2), ("BID", 2), ("twice a day", 2), ("every 12 hours", 2),
    ("TDS", 3), ("TID", 3), ("t.d.s.", 3), ("three times a day", 3), ("8 hourly", 3),
    ("QID", 4), ("QDS", 4), ("every 6 hours", 4),
])
def test_daily_words(text, times):
    f = parse_frequency(text)
    assert (f.kind, f.times_per_day) == ("daily", times)


def test_bedtime_is_not_the_same_as_once_a_day():
    assert parse_frequency("HS") == parse_frequency("0-0-1")
    assert parse_frequency("HS") != parse_frequency("OD")


@pytest.mark.parametrize("text", ["once a week", "once weekly", "weekly", "Weekly"])
def test_weekly_is_never_daily(text):
    assert parse_frequency(text) == Frequency(kind="interval", every_days=7)


def test_other_kinds():
    assert parse_frequency("alternate days") == Frequency(kind="interval", every_days=2)
    assert parse_frequency("SOS") == Frequency(kind="as_needed")
    assert parse_frequency("PRN") == Frequency(kind="as_needed")
    assert parse_frequency("STAT") == Frequency(kind="once")


@pytest.mark.parametrize("text", [
    "", "1-1", "0-0-0", "1-0", "1-0-?", "1-0-1 SOS", "QOD", "QD", "OW", "as directed", "daily weekly", "1-0-1-0-1",
])
def test_unknown_frequency_is_not_guessed(text):
    assert parse_frequency(text) is None


@pytest.mark.parametrize("text, expected", [
    ("500 mg", Strength(((500, "mg"),))),
    ("500MG", Strength(((500, "mg"),))),
    ("2.5 mg", Strength(((2.5, "mg"),))),
    ("1 gm", Strength(((1, "g"),))),
    ("25 mcg", Strength(((25, "mcg"),))),
    ("25 \u00b5g", Strength(((25, "mcg"),))),
    ("60,000 IU", Strength(((60000, "iu"),))),
    ("60000 IU", Strength(((60000, "iu"),))),
    ("5%", Strength(((5, "%"),))),
    ("500 mg + 125 mg", Strength(((500, "mg"), (125, "mg")))),
    ("500mg/125mg", Strength(((500, "mg"), (125, "mg")))),
    ("250 mg/5 ml", Strength(((250, "mg"),), per=(5, "ml"))),
    ("10 mg/ml", Strength(((10, "mg"),), per=(1, "ml"))),
])
def test_strength(text, expected):
    assert parse_strength(text) == expected


@pytest.mark.parametrize("text", ["", "500", "40/12.5", "40/12.5 mg", "5 ml", ".5 mg", "40 U", "5OO mg", "500 mg?", "forte"])
def test_unknown_strength_is_not_guessed(text):
    assert parse_strength(text) is None


@pytest.mark.parametrize("text, expected", [
    ("5 days", Duration(days=5)), ("x 5 days", Duration(days=5)), ("for 5 days", Duration(days=5)),
    ("1 day", Duration(days=1)), ("1 week", Duration(days=7)), ("2 weeks", Duration(days=14)),
    ("1 month", Duration(days=30)), ("3 months", Duration(days=90)),
    ("continue", Duration(ongoing=True)), ("to continue", Duration(ongoing=True)), ("ongoing", Duration(ongoing=True)),
])
def test_duration(text, expected):
    assert parse_duration(text) == expected


@pytest.mark.parametrize("text", ["", "5", "5/7", "1/12", "0 days", "till review", "few days"])
def test_unknown_duration_is_not_guessed(text):
    assert parse_duration(text) is None


@pytest.mark.parametrize("text", ["05/03/2026", "5-3-26", "5.3.2026", "5 Mar 2026", "5th March 2026"])
def test_dates_are_day_first(text):
    assert parse_indian_date(text) == date(2026, 3, 5)


@pytest.mark.parametrize("text", ["", "03/25/2026", "31/02/2026", "March 2026", "5/3"])
def test_unknown_date_is_not_guessed(text):
    assert parse_indian_date(text) is None


@pytest.mark.parametrize("field, a, b, same", [
    ("strength", "500mg", "500 MG", True),
    ("strength", "500 mg", "500 mcg", False),
    ("strength", "500", " 500 ", True),
    ("frequency", "BD", "twice a day", True),
    ("frequency", "1-0-1", "1 - 0 - 1", True),
    ("frequency", "1-0-1", "1-1-0", False),
    ("frequency", "BD", "1-0-1", False),
    ("duration", "x 7 days", "1 week", True),
    ("name", "Zyntrol  Plus", "zyntrol plus", True),
    ("name", "Zyntrol", "Zyntrel", False),
    ("name", None, None, True),
    ("name", None, "Zyntrol", False),
])
def test_same_value(field, a, b, same):
    assert same_value(field, a, b) is same


# Forms added to specs/validation.md after the tests above were written.


@pytest.mark.parametrize("text, same_as", [
    ("H.S.", "HS"), ("at bedtime", "HS"), ("S.O.S.", "SOS"), ("P.R.N.", "PRN"), ("as needed", "SOS"),
    ("STAT.", "STAT"), ("every other day", "alternate days"), ("alternate day", "alternate days"),
    ("weekly once", "weekly"), ("q8h", "every 8 hours"), ("8hrly", "every 8 hours"),
    ("every 8 hrs", "every 8 hours"), ("0.5-0-0.5", "1/2-0-1/2"),
])
def test_added_frequency_forms(text, same_as):
    assert parse_frequency(text) is not None
    assert parse_frequency(text) == parse_frequency(same_as)


@pytest.mark.parametrize("text", [
    "twice a week", "every 5 hours", "BD after food", "10-0-10", "1.5-0-0", "1\u00bd-0-0", "1/4-0-0",
    "1 0 1", "1.0.1", "1/0/1", "1-0+1", "1-0-1.", "0-0-0-0", "od.", "o.d",
])
def test_added_unknown_frequency(text):
    assert parse_frequency(text) is None


@pytest.mark.parametrize("text", [
    "x5 days", "5days", "five days", "5 day", "5 d", "\u00d75 days",
])
def test_added_duration_forms(text):
    assert parse_duration(text) == Duration(days=5)


def test_cont_is_ongoing():
    assert parse_duration("cont.") == Duration(ongoing=True)


@pytest.mark.parametrize("text", ["1 days", "0 days", "5/52", "5/7"])
def test_added_unknown_duration(text):
    assert parse_duration(text) is None


def test_added_strength_forms():
    assert parse_strength("500 mg.") == parse_strength("500 mg")
    assert parse_strength("250 mg per 5 ml") == parse_strength("250 mg/5 ml")
    assert parse_strength("0 mg") == Strength(((0, "mg"),))


@pytest.mark.parametrize("text", [
    "05 mg", "ug", "5 ug", "5 mgs", "5 gms", "5 I.U.", "1,00,000 IU", "10 mg per ml", "5% w/v",
    "250 mg + 125 mg/5 ml", "250 mg/0 ml",
])
def test_added_unknown_strength(text):
    assert parse_strength(text) is None


@pytest.mark.parametrize("text", [
    "March 5, 2026", "March 5 2026", "5-Mar-2026", "5 Mar. 2026", "2026-03-05",
])
def test_added_date_forms(text):
    assert parse_indian_date(text) == date(2026, 3, 5)


def test_sept():
    assert parse_indian_date("5 Sept 2026") == date(2026, 9, 5)


@pytest.mark.parametrize("text", ["5st March 2026", "5/3-2026", "5/3/026", "2026-25-03"])
def test_added_unknown_date(text):
    assert parse_indian_date(text) is None
