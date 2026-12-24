# Review (layer 5)

The page image is always beside the entries, large enough to read, with a link to open it full size. A PDF is shown by the browser.

## Order

1. **Count and date first.** Before this is sent, the page shows only the image and this form: how many medicines are written, including stopped ones, and the date on the page (`YYYY-MM-DD` or `unknown`). It does not say that a reading exists or how many entries it has.
2. **Each entry in turn.** There is no "confirm all" button, and there must never be one.
3. **Finish.** Allowed only when every entry is done and the number of entries that were not rejected equals the count. If not, answer 409 and state both numbers. Finishing closes the document.

If the typed date and the date read by the AI differ, show both. The typed date is the one that is kept, and it can be sent again until the document is finished.

## State of an entry

| State | What the page shows | What the person can do |
|---|---|---|
| `needs_typing` (has a flag) | page, line, flag messages, an empty form. **No value from the reading anywhere in the HTML.** | type, reject |
| `disagreed` | what they typed and what was read, side by side, and a form | save, reject |
| `ready` (no flag) | the reading | accept, save a correction, reject |
| `done` | the final values | nothing |

After typing, compare all five fields with `same_value`. If all match, the entry is confirmed. If not, it is `disagreed`. Typing happens once: after the reading was shown, it is no longer blind.

A blank field means "not written". The word `unclear` means "written, but I cannot read it". A field in `unclear_fields` counts as `unclear` in the comparison. A confirmed value can be `unclear`, and `/medicines` then shows "unclear: ask the doctor or pharmacist".

Examples in form hints must be fixed text, never taken from the reading.

## Routes

| Route | Fields | Answers |
|---|---|---|
| `GET /` | | upload form, list of documents |
| `POST /documents` | `file` | to review, 400 with the reason |
| `GET /documents/{id}/file` | | the original, with `X-Content-Type-Options: nosniff` |
| `GET /documents/{id}/review` | | the page above |
| `POST /documents/{id}/basics` | `medicine_count`, `date` | 400 if invalid |
| `POST /documents/{id}/extract` | | repeat a failed reading, 409 if already read |
| `POST /documents/{id}/entries` | the five fields | add a medicine that the reading missed |
| `POST /documents/{id}/finish` | | to `/medicines`, or 409 |
| `POST /entries/{id}/type`, `/save` | `name`, `strength`, `frequency`, `duration`, `action` | 400 if name is blank or action is not take, stop or unclear |
| `POST /entries/{id}/accept`, `/reject` | | |
| `GET /medicines` | | rows of `confirmed_medicines` |

A step that the state does not allow, or any change to a finished document, answers 409. A successful POST redirects with 303. Errors are pages a person can read, with a way back.

**For the tests:** each entry is an element with `data-entry-id="N" data-state="..."`, in that order. Each row at `/medicines` has `data-action="take|stop|unclear"`. After a failed reading the review page contains "could not be read".

Accept only the host names `127.0.0.1` and `localhost`. Leave Jinja2 escaping on: text from a page is not trusted.

## Saving

`save` stores `confirmed` if the values equal the reading and `corrected` if they differ. Keep what was typed blind in the `typed_` columns.
