# Lab reports (step 6)

Tables: `later/step-6/006_labs.sql`. Code: `lab_schema.py`, `lab_prompt.py`, `lab_validation.py`, `labs.py`. The reader for prescriptions does not change. **There are no tests yet. Write them first, from the list below, and stop for review.**

## Read

One row for each result: page, line, the line as printed, test name, value, unit, reference range, the laboratory's own mark, the sampling date if the row has one, and unclear fields. General text around the results is not copied. The rules of `specs/extraction.md` apply. A report over 10 pages is sent in parts of up to 10 pages. If one part fails, the document is not read.

## Flags on a row

| Field | Code | When |
|---|---|---|
| any | `unclear`, `not_in_line` | as in `specs/validation.md` |
| test name, value | `missing` | |
| value | `not_understood` | not a number, `<` or `>` and a number, a range, or a known word (positive, negative, reactive, non-reactive, nil, absent, present, trace) |
| unit | `missing` | the value is a number and the line has no unit |
| lab mark | `mark_disagrees` | the printed range is understood, and the value is outside it without a mark, or inside it with one |
| value | `differs_from_reprint` | an older result printed in this report differs from the confirmed one |

`mark_disagrees` finds reading mistakes, such as a lost decimal point. **The app does not say that a result is good or bad.** It shows the laboratory's range and mark.

## Review, one page at a time

1. The person counts the results on the page **before** seeing the reading.
2. Flagged rows are typed blind: the value, then compared.
3. **Up to two unflagged rows on each page, chosen at random, are typed blind too.** The page does not say which are spot checks.
4. If all typed values agree and the count matches, the other rows are shown beside the page and accepted together with one button.
5. **If one spot check disagrees, the page cannot be accepted together.** Every row needs its own decision.

There is no button that accepts a whole report.

## After review

- **Trends.** Each laboratory writes names differently. A person links a written name to a test. The app may suggest, never link. Results with different units are shown in separate tables and never converted.
- A result printed again as history is linked to the first one and not counted twice.
- A chart is an SVG made on the server, always with the table of values, dates, ranges and laboratories below it.
- A report can be marked "results to follow", and a later version replaces it. Both files are kept.

## Gate for daily use

Label 10 real reports from at least 4 laboratories, about 300 rows, before reading them. Extend `medbot report`. **Zero silent errors in test name, value and unit.** With 300 rows, zero errors gives an upper limit of about 1%.

## Acceptance

1. A flagged value, or one chosen as a spot check, is not in the HTML.
2. A spot check that disagrees removes the button that accepts the page.
3. A wrong count blocks the page.
4. `9.9` without a mark for the range `2.0 - 4.0` is flagged `mark_disagrees`.
5. `<0.5` is understood and never charted as 0.5.
6. Results in `mg/dL` and `mmol/L` are never in one series.
7. A reprinted result appears once in a trend.
8. A failed part leaves no rows.
9. `confirmed_lab_results` has only rows of finished documents.
10. The report prints no values.
11. A row of `lab_flags` cannot be changed or deleted, also not with SQL.

OPEN: which laboratories print pages that need more than 10 pages for each part. Measure the time and cost of the first real report.
