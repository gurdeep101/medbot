# Family

More than one person. Table changes: `schema/migrations/002_family.sql`. Code: a new file `people.py` with `add_routes(app, page, connection)`, called at the end of `create_app`. Checks on typed text that several pages need go in `forms.py`.

## People

The person that step 1 created stays, with all documents. Gurdeep renames them on their page.

| Field | Rule |
|---|---|
| name | needed. Refused if another person has it, ignoring case. |
| date of birth | optional. Month in letters, as for a document date. Not in the future. |
| sex | optional: female, male, other |
| blood group and its source | both or neither. The source is the report it was copied from. |

A missing date of birth shows "not recorded". Age is worked out from it on the day, never stored. A person cannot be deleted.

## Contacts

Name, relation, phone, calling order from 1, and an optional decision order. A phone number has digits, spaces, hyphens and one `+` at the start, 7 to 15 digits. Contacts are shown in calling order and can be removed.

Decision order is only for a person named in a living will. `specs/emergency-screen.md` says when it is shown.

## Whose paper is it?

- One person in the database: nothing changes, and `person_id` may be left out.
- Two or more: the upload form shows one button for each person, with **none chosen in advance**. An upload without a choice, or for an unknown person, answers 400. This happens before the file is stored or sent.
- The same file for the same person opens the existing document, as before.
- **The same file for another person answers 409 and names the person who has it.** It is not stored again and not sent. It is probably a mistake.
- The review page shows the person's name in its heading.
- `POST /documents/{id}/person` moves a document until it is finished. After that, 409.

## Routes

| Route | Fields | Answers |
|---|---|---|
| `GET /` | | people, last backup, upload form, all documents with the person's name |
| `POST /people` | the fields above | to the new person's page |
| `GET /people/{id}` | | details, contacts, documents, links |
| `POST /people/{id}` | the fields above | change details |
| `POST /people/{id}/contacts` | `name`, `relation`, `phone`, `call_order`, `decision_order` | |
| `POST /contacts/{id}/remove` | | |
| `POST /documents` | `file`, `person_id` | as above |
| `POST /documents/{id}/person` | `person_id` | |
| `GET /medicines?person=ID` | | one person. Without `person`: every person, each with their own heading and table. |

Finishing a document goes to `/medicines?person=ID`. Unknown ids answer 404. Unusable fields answer 400. The rules in `specs/review.md` for 303, 409, error pages, host names and `Origin` apply to every new route.

**For the tests:** each table at `/medicines` starts `<table data-person="ID"`. The first page has `data-backup="none"` when there is no backup, otherwise the date of the last one.

**Tests:** `tests/test_8_family.py`. Groups 1 to 6 must still pass unchanged.

**Not here:** a check of the name on the paper (step 4), login, different rights for different people.
