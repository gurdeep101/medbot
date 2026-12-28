# Health facts

Allergies, conditions, operations, open questions, insurance, living will. Most come from papers through `specs/read-papers.md`. A person can also add one by hand here, for example if the reading missed it. Tables: `004_history.sql`. Code: `facts.py`. SQL: `db_health.py`.

## Rules for every fact

- **It has a source**: the paper, its date and page, or who said it. `document_id` links to the paper if there is one. It must be a paper of the same person. This is also true for `medications`. A paper that a fact uses cannot move to another person.
- It is never edited or deleted. A wrong or old fact is closed with a reason, and stays in the history on this page. To correct a typing mistake, close the fact and add it again.
- **The database refuses a change that breaks these rules.** The app still checks first and answers 400 or 409, so that a person gets a clear message.
- "Keep off the emergency screen" (`off_page=1`) is possible for everything except an allergy. The person's own page shows how many facts are kept off (`data-off-page`). The emergency screen does not mention it.
- A date can be a year, a month and year, a full date or, where a date is needed, `unknown`: `2011`, `APR 2015`, `05 MAR 2020`. Stored as `2011`, `2015-04`, `2020-03-05`. All-number dates such as `05/03/2020` are refused.

## Kinds

The last part of the route is the table name.

| Kind | Fields (needed in bold) |
|---|---|
| `allergies` | **substance**, reaction, **certainty** (confirmed, to be checked) |
| `conditions` | **name**, **status** (active, past, papers disagree), since |
| `procedures` | **name**, side (left, right, both), **done_on**, hospital, device, device_serial, mri_note |
| `questions` | **question**, ask_whom |
| `policies` | **insurer**, **policy_number**, helpline, valid_to |
| `directives` | **state** (draft, not signed; signed and attested), **written_on**, **kept_at** |

- **An allergy is typed exactly as written, even if it looks misspelt.** Two spellings are two entries, marked "to be checked".
- If two papers disagree, use the status "papers disagree" and add a question.
- `mri_note` is copied from the implant card only.
- Closing a question needs the answer as its reason.
- The app stores nothing about what a living will asks for.

## Allergy status

| Status | How it is reached |
|---|---|
| not asked | the start, and after the last allergy is closed |
| none known | `POST /people/{id}/allergies-none` with a `source`. 409 while an allergy is open. |
| listed | when an allergy is added |

The database sets `listed` and `not asked` by itself. **The app writes only `none known`, with its source.** The database refuses a status that does not agree with the open allergies.

## Routes

`GET /people/{id}/facts`; `POST /people/{id}/facts/{kind}`; `POST /facts/{kind}/{id}/close` (`reason`). An unknown kind answers 404. **Check the kind against the fixed list before it is used in SQL.**

For the tests, the page has `data-allergies="STATUS"`.

**Tests:** `test_12_health_facts.py`
