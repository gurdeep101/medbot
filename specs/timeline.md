# History

`GET /people/{id}/timeline`: one list for each person, newest first, with a heading for each year. View: `005_timeline.sql`. Code: `timeline.py`.

It joins papers, operations, conditions, and medicines started and stopped. It is worked out, never stored, so it cannot disagree with the records.

- A year alone comes before the months of that year, and a month before its days, because it could be the end of it. `unknown` comes last, under "No date".
- Bills and insurance papers are hidden. `data-hidden="N"` counts them, and `?all=1` shows them.
- A closed fact is not shown. A stopped medicine shows its start and its stop.
- A paper links to its page.
- **No summary text.** The app does not describe the history in its own words.

For the tests, each row has `data-on="DATE"`.

**Tests:** `test_15_timeline.py`

**Not here:** grouping by illness or admission, measurements such as weight or eye pressure, vaccinations as facts. The papers are in the list. OPEN: add these after three months of use.
