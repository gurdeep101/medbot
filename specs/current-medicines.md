# Current medicines

What a person takes **now**. Papers suggest it, and a person confirms it against the strip, bottle or pen. Tables: `004_history.sql`. Code: `current.py`. SQL: `db_health.py`.

**The app suggests. It never adds, stops or changes an entry by itself.** An old prescription does not prove what is taken today. The view `medicines_on_paper` says what papers said. The view `current_medications` says what a person takes.

## An entry

| Field | Rule |
|---|---|
| name | needed. The brand on the pack. |
| composition | optional, as printed on the pack |
| strength | optional, as printed |
| site | needed: mouth, left eye, right eye, both eyes, skin, injection, inhaled, other |
| frequency | as written, such as `1-0-1` |
| amount for morning, noon, evening, night | when the amount differs by time, such as insulin. A number and a word: `10 units`. A number alone is refused. |
| instructions, reason | optional |
| high risk | ticked by the person. The app never decides it. |
| started, planned end | optional dates. Only the planned end may be in the future. |
| source | needed: strip, bottle, or the paper and its date |

Frequency or at least one amount is needed.

**An entry is never edited.** To change a dose, stop the entry and add a new one. Triggers in the database enforce this.

## What the page adds

| Case | The page shows |
|---|---|
| strength missing or not understood by `parse_strength` | `data-check="strength"`: check the strength on the pack |
| frequency given and not understood by `parse_frequency` | `data-check="frequency"` |
| planned end has passed | `data-check="planned_end"`: ask if it is still taken. **The entry stays.** |
| frequency every N days | "once every N days, NOT DAILY" |
| frequency with slots, or amounts | the words too: "morning: 1, night: 1", "morning: 10 units" |
| high risk | HIGH RISK |

A check never blocks saving and never changes the text. No message says that a dose is right or wrong.

## Suggestions from papers

`medicines_on_paper` has every line of a finished prescription, and every medicine accepted from another paper. For each medicine name, ignoring case, **only the newest paper counts**. Papers without a date come last. A name that is `unclear` is left out.

| The newest paper with this name | The page shows |
|---|---|
| says take, and the name is not on the list | `data-suggestion="KEY"`: "Takes this now" and "Does not take it now" |
| says take, but the person stopped it on or after that date | nothing |
| says stop or is crossed out, and the name is not on the list | nothing |
| says stop, or has another strength or frequency than the list | `data-notice="KEY"`: what the paper writes, "Check which is right", and "I checked this" |
| agrees with the list, or the entry came from it | nothing |

- "Takes this now" opens the form at `?from=KEY`, filled in, with the paper and its date as the source. A value that is `unclear` stays empty. **Nothing is saved until the person sends the form.** The entry then keeps the link to the paper.
- "Does not take it now" and "I checked this" go to `POST /people/{id}/current/answer` with `key`. They hide the line and change nothing else.
- Names are compared as text. Two spellings of one medicine are two suggestions. The app does not guess that they are the same.

## Stop, pause, restart

- **Stop** needs a date and a reason. Stopped entries are listed below the current ones.
- **Pause** needs a date and who said so. The restart date is optional. Without it, the page says "No restart date recorded". One open pause at a time.
- **Restart** needs a date, not before the pause.

A step that the state does not allow answers 409.

## "I checked the whole list"

Needs who checked it, and against what: strips and bottles, the person, a doctor. It stores today's date and a copy of the list (`list_json`).

| State, in this order | `data-list` |
|---|---|
| no check | `never checked` |
| the list differs from the copy | `changed since the check` |
| over 30 days old | `check is old` |
| otherwise | `checked` |

An empty list says that nothing is recorded and that this does **not** mean that the person takes nothing. Only a check of an empty list means "takes no regular medicines".

## Routes

`GET` and `POST /people/{id}/current`; `POST /people/{id}/current/check` (`checked_by`, `checked_against`); `POST /current/{id}/stop` (`stopped_on`, `stop_reason`), `/pause` (`paused_on`, `told_by`, `restart_planned`), `/restart` (`restarted_on`).

Field names are the column names. Amounts are `dose_morning`, `dose_noon`, `dose_evening`, `dose_night`. `high_risk` is `1` when ticked.

**For the tests:** each current entry has `data-med-id="N" data-state="active|paused"`, in that order.

**Tests:** `test_11_current_medicines.py`

**Not here:** reminders, interactions between medicines, stock.
