# Emergency screen

For a relative or doctor who knows nothing, when the person cannot answer. `GET /people/{id}/emergency`. Code: `emergency.py`. **It is a screen in the app. The app makes no file and has no print function.**

`emergency_content(conn, person_id, today) -> dict` collects everything. It uses `people`, `contacts`, `current_medications` and open facts. **It never uses a table of readings, `reviews` or `medicines_on_paper`.** Nothing is stored: the screen is always as new as the facts.

## What is not checked yet

`data-waiting="N"`: papers of this person that are not finished, of a kind that can hold facts or medicines, plus files with unsorted pages. "N uploaded papers are not checked yet. Something may be missing here." It gives no title and no value. It is absent at zero. Bills do not count.

## Sections, in this order

| `data-section` | Shows | If empty |
|---|---|---|
| `person` | date of birth, age, sex, blood group with its source and "test again before use" | "not recorded" for each |
| `allergies` | each substance as written, reaction, source, TO BE CHECKED | "The family has not been asked", or "No known allergies" with the source |
| `attention` | paused medicines with "No restart date recorded", then open questions and whom to ask | "No open questions are recorded" |
| `medicines` | the state of the list check, then high risk first, then by name | "Not recorded", or after a check "takes no regular medicines" |
| `conditions` | name, since, status, PAPERS DISAGREE | "Not recorded" |
| `operations` | name, side, date, device, serial, "MRI safety: not recorded" if there is a device and no note | "Not recorded" |
| `directive` | DRAFT, NOT SIGNED or SIGNED AND ATTESTED, date, where it is kept, "Read the document itself" | "Not recorded" |
| `contacts` | in calling order | "Not recorded" |
| `insurance` | insurer, number, helpline | "Not recorded" |

- **Never write "none" where nobody was asked.**
- The state of the list check is in capitals unless it is `checked`: NEVER CHECKED, CHANGED SINCE THE CHECK, CHECK IS OLD.
- A paused medicine is in both `attention` and `medicines`, marked PAUSED.
- An entry with an open check (strength, frequency, planned end) says CHECK and which one.
- People with a decision order are in `directive` only if a directive is signed and attested. A draft gives nobody that role.
- The app says nothing about what a living will asks for.

It must work on a phone 360 px wide: one column, text of 16 px or larger, phone numbers as `tel:` links, no sideways scrolling.

## Hands-on check, by Gurdeep

1. Open the screen of a made-up person with 15 medicines on a phone.
2. Give it to someone outside the family. Ask: what must I not give, what was paused, whom do I call? They should answer in one minute.
3. After real papers are in, ask the person's doctor to read the screen.

**Tests:** `test_14_emergency.py`
