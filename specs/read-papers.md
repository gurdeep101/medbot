# Read papers and build the history

Claude reads a discharge summary, consultation, imaging report, procedure note or own summary, and the app suggests facts. A person decides each one. **This is where the medical history comes from.** Tables: `004_history.sql`. Code: `papers.py`, `paper_validation.py`. `paper_schema.py` and `paper_prompt.py` are supplied and complete.

`create_app` gets a third argument, `paper_reader`, like `extractor`. `extract_paper(data, media_type, client, model, effort)` in `extraction.py` shares the code of `extract`. Do not copy it. All failure codes and rules of `specs/extraction.md` apply.

## Suggestions

| Kind | Becomes |
|---|---|
| allergy | a fact in `allergies` |
| no_known_allergies | the status "none known", with this paper as source |
| condition | a fact in `conditions` |
| operation | a fact in `procedures`, with side, date and device |
| medicine | a line in `medicines_on_paper`. **It is not added to the current list** (`specs/current-medicines.md`). |

`paper_facts` is what Claude read and is read-only. An accepted fact is shown at once, also before the paper is finished.

## Flags

| Field | Code | When |
|---|---|---|
| any | `unclear`, `not_in_line` | as in `specs/validation.md`, with the same helper |
| name | `missing` | |
| strength, frequency | `not_understood` | the parser returns nothing |
| line | `may_be_denied` | no, not, nil, none, denies, denied, without, absent, negative, unknown, -ve |
| line | `may_be_relative` | mother, father, other relatives, family, F/H, maternal, paternal |
| line | `may_be_unsure` | ?, suspected, probable, possible, likely, rule out, R/O, query, impression |
| line | `may_be_planned` | for an operation: planned, advised, scheduled, recommended, posted for |

Whole words only: "Known" does not contain "no". The line flags are for allergy, condition and operation. Their message stays visible until the decision, because the typed name cannot settle them.

## Two questions first

Until both are answered, the page has no suggestion and no value in its HTML, and every step on a suggestion answers 409.

1. **The name.** If the name on the paper is not the person's name or a known spelling, the page asks (`data-question="name"`). "Same person" saves the spelling. "Other person" moves the paper. Ignore case, spaces, dots and commas, nothing else. If no name was read, the page says so and continues.
2. **Allergies.** "Look only at the page. Does it say anything about allergies?" (`data-question="allergy"`): `names one`, `says none`, `not mentioned`. The answer can change until the paper is finished.

## Decide

| State | When | Shows |
|---|---|---|
| `needs_typing` | **every allergy**, and a flag on name, strength or frequency | the messages and empty boxes. Nothing that was read. |
| `disagreed` | the typed value differs | both |
| `ready` | otherwise | the reading and the line as copied |
| `done` | decided | the decision |

| Route | Does |
|---|---|
| `POST /paper-facts/{id}/type` | `name`, and for a medicine `strength` and `frequency` |
| `POST /paper-facts/{id}/accept` | the fields of the kind. The form is filled in from the reading. **The person chooses active or past, and confirmed or to be checked.** |
| `POST /paper-facts/{id}/same` | `fact_id`: this paper supports a fact that exists. No second row. |
| `POST /paper-facts/{id}/reject` | |
| `POST /papers/{id}/name`, `/allergy`, `/finish` | `answer`, and `person_id` for another person |

- The source is written by the app: title, date, page.
- `data-same-as="ID"` is set when an open fact has the same name.
- "None known" is refused with 409 while an allergy is listed. The person rejects it and can add a question.
- There is no button that accepts everything.

**Finish** needs every decision. It is refused if the answer was `names one` and no allergy from this paper was kept, or the other way round. A missed allergy is added by hand with `document_id`. A paper that is only kept, or may not be sent, can be finished without reading.

A paper with a decision cannot be moved to another person: 409.

**For the tests:** `data-fact-id="N" data-state="..."`, in that order.

## Before real use: measure it

Extend `medbot report` with `--papers labels`. Label 10 real papers, 5 of them handwritten or scanned, **before** reading them. Write tests with made-up data first.

- **Missed or silently wrong allergy: zero.**
- Conditions, operations and medicines that were silently wrong: zero. Missed: count them, and look at each.
- Denied, relative's or planned facts that had no flag: zero.

The report prints no values.

**Tests:** `test_13_read_papers.py`

**Not here:** a summary in Claude's words, conclusions from test results, facts from a prescription. OPEN: papers over 30 pages. Split them when sorting.
