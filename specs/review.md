# Review (layer 5)

The page image is always beside the entries, large enough to read, with a link to open it full size. A PDF is shown by the browser.

## Order

1. **Count and date first.** Before this is sent, the page shows only the image and this form: how many medicines are written, including stopped ones, and the date on the page (such as `05 MAR 2026`, or `unknown`). It does not say that a reading exists or how many entries it has. Once sent, the count is locked (see "Miscounted").
2. **Each entry in turn.** Warnings about the whole page (the date, or no medicines found) are shown above the entries. There is no "confirm all" button, and there must never be one.
3. **Finish.** Allowed only when every entry is done and the number of entries that were not rejected equals the count. If not, answer 409 and state both numbers. Finishing closes the document.

If the typed date and the date read by the AI differ, show both. The typed date is the one that is kept, and it can be sent again until the document is finished.

## Miscounted

A count that could be lowered quietly would hide a missed medicine. To change it, the person uses a separate "I miscounted" step. It shows their count and the number of entries that are not rejected, asks them to check the page again, and takes the new count.

`basics` stores the count in both `medicine_count` and `first_medicine_count`. A recount changes only `medicine_count`, so the first answer is kept.

## State of an entry

| State | What the page shows | What the person can do |
|---|---|---|
| `needs_typing` (has a flag) | page, line, flag messages, an empty form. **No value from the reading anywhere in the HTML.** | type, reject |
| `disagreed` | what they typed and what was read, side by side, and a form | save, reject |
| `ready` (no flag) | the reading | accept, save a correction, reject |
| `done` | the final values | nothing |

After typing, compare all six fields with `same_value`. If all match, the entry is confirmed. If not, it is `disagreed`. Typing happens once: after the reading was shown, it is no longer blind.

A blank field means "not written". The word `unclear` means "written, but I cannot read it". A field in `unclear_fields` counts as `unclear` in the comparison. A confirmed value can be `unclear`, and `/medicines` then shows "unclear: ask the doctor or pharmacist".

On screen `instructions` is one column called "comments", compared as text, ignoring case and extra spaces. `action` has no column: the comments add **STOPPED**, or "may be crossed out", only when it is not `take`. In forms it is two tick boxes, both named `action` (`stop`, `unclear`); neither ticked means `take`, and `unclear` wins if both are.

**Dates** are shown as `05 MAR 2026`. A typed date needs the month in letters (year-month-day is also accepted); `05/03/2026` is refused. They are stored as year-month-day.

Examples in form hints must be fixed text, never taken from the reading.

## Routes

| Route | Fields | Answers |
|---|---|---|
| `GET /` | | upload form, list of documents |
| `POST /documents` | `file`, `person_id` (`specs/family.md`) | to review, 400 with the reason, 409 if another person has the file |
| `GET /documents/{id}/file` | | the original, with `X-Content-Type-Options: nosniff` |
| `GET /documents/{id}/review` | | the page above |
| `POST /documents/{id}/basics` | `medicine_count`, `date` | 400 if invalid, 409 if it changes a count already sent |
| `POST /documents/{id}/recount` | `medicine_count` | the "I miscounted" step: 400 if invalid, 409 before `basics` |
| `POST /documents/{id}/extract` | | repeat a failed reading, 409 if already read |
| `POST /documents/{id}/entries` | the six fields | add a medicine that the reading missed |
| `POST /documents/{id}/finish` | | to `/medicines?person=ID`, or 409 |
| `POST /entries/{id}/type`, `/save` | `name`, `strength`, `frequency`, `duration`, `instructions`, `action` | 400 if name is blank or action is not take, stop or unclear |
| `POST /entries/{id}/accept`, `/reject` | | |
| `GET /medicines` | | rows of `confirmed_medicines`. One table for each person. The page says it is **not** a list of what the person takes today. |

A step that the state does not allow, or any change to a finished document, answers 409. A successful POST redirects with 303. Errors are pages a person can read, with a way back.

**For the tests:** each entry is an element with `data-entry-id="N" data-state="..."`, in that order. Each row at `/medicines` has `data-action="take|stop|unclear"`. After a failed reading the review page contains "could not be read".

Accept only the host names `127.0.0.1` and `localhost`. Refuse with 403 a POST that the browser says came from another website (`Origin` header), and do not let another website show the app in a frame. Leave Jinja2 escaping on: text from a page is not trusted.

## Saving

`save` stores `confirmed` if the values equal the reading and `corrected` if they differ. Keep what was typed blind in the `typed_` columns.
