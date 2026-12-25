# Error report

Compares the **original reading** with the labels. Corrections made in review do not count.

## Labels

`~/medbot-data/labels.csv`, one row for each medicine, made **before** the app reads the file. Start from `samples/labels-template.csv`.

| Column | Value |
|---|---|
| document | exact file name as uploaded. Two documents must not share a name: stop with a clear message if they do. |
| page, line | numbers from 1. Line counts the medicines on the page, not the lines of text. |
| handwritten | yes or no |
| name, strength, frequency, duration, instructions | exactly as written. Blank = not written. `UNCLEAR` = you cannot read it. Name is required. |
| action | take (default) or stop |

A bad row raises `ValueError` with the row number, where the header is row 1. A typo in `handwritten` or `action` is a bad row, and so is a second row with the same document, page and line. Accept the byte mark that Excel adds.

## Pairing, within a page

1. Same name.
2. Most similar name first (`difflib` ratio of at least 0.6).
3. Same line number, if the reading has no name or the label name is `UNCLEAR`.

A file that was read but has no label is left out of all counts.

A label left over is a **missed** medicine. A reading left over is an **extra** one.

## Counting, for each of name, strength, frequency, duration, instructions and action

A value is right if `same_value` says it matches the label, as on the review page: `500mg` matches `500 MG` and `BD` matches `twice a day`, but `BD` does not match `1-0-1`.

| | Entry not flagged | Entry has a flag |
|---|---|---|
| Value is right | correct | false alarm |
| Value is wrong | **silent error** | flagged error |

One flag covers the entry, because the person types all fields. If the label is `UNCLEAR`, the only right answer is a flagged entry with no value, counted as correct.

A missed medicine is a silent error, field `medicine`. So is an extra one without a flag.

## Upper limit

`upper_bound(errors, total)` is the exact one-sided 95% limit (Clopper-Pearson): the rate at which `errors` or fewer would appear 5% of the time. Use bisection and `math.comb`. No new dependency. It assumes independent entries, so prescriptions from one doctor give a limit that looks better than it is.

## Printed report

- First line: `FAIL: 1 silent error in 12 medicines`, or `0 silent errors in 12 medicines`. If no labelled medicine has been read, it starts `Nothing compared` and there is no limit or table.
- Second line: the upper limit, with "95%". `errors` here is the number of labelled medicines with at least one silent error.
- Table: field, correct, false alarm, flagged error, silent error.
- Missed, extra, and how many entries were flagged. An app that flags everything is useless.
- Each silent error: document, page, line, field. No values, so that the report can be shared.
- Documents with labels that were not read yet.
