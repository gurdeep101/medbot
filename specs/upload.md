# Upload and sort

Many files from the app, sorted by a person before anything is sent. Tables: `003_upload.sql`. Code: `uploads.py`. The quick upload of one prescription at `POST /documents` stays.

A **file** is bytes. A **document** is one paper. A PDF can hold many papers, and one paper can be many photos.

## Dependency

`pypdf`, version 7. BSD licence, pure Python, so it runs on Intel macOS 12. Gurdeep approves it by starting this step: `uv add "pypdf>=7,<8"`. Add no optional parts of it.

## Upload

`POST /upload`: `files` (up to 50) and `person_id`, with the rule of `specs/family.md` when there are two people. Each file is stored once by its SHA-256, with one row for each page. **Nothing is sent to Claude.**

The answer lists every file with `data-result`: `stored`, `already here` or `refused` with the reason. One bad file does not stop the others. A PDF that needs a password or is damaged is refused with what to do next. `pypdf` raises many kinds of errors on a damaged file: catch them all here.

The first page shows `data-unsorted="N"`, the pages in no paper and not set aside. It is absent at zero.

## Sort

`GET /files/{id}` shows the file and the state of each page. **A page is in one paper, or set aside, or unsorted. Never two of them.** Otherwise 409. The app checks this first. The database refuses it too.

| Route | Fields | Does |
|---|---|---|
| `POST /files/{id}/papers` | `pages`, `person_id`, `kind`, `title`, `date`, `may_send`, `doctor`, `hospital` | makes one paper |
| `POST /files/{id}/papers` | `pages`, `add_to` | adds pages to the end of a paper that was not read yet. 409 after that. |
| `POST /files/{id}/aside` | `pages`, `reason`, `repeat_of` | repeat, blank, advert, identity, not needed |
| `POST /files/{id}/take-back` | `pages` | makes pages unsorted again |
| `GET /files/{id}/original` | | the file, unchanged |
| `POST /documents/{id}/doctor` | `doctor`, `hospital` | replaces both, also on a finished paper |

`pages` is `1-3` or `2,5`. `repeat_of` is `file:page` and needs one page that is not itself. A date can be partial, or `unknown`.

`doctor` and `hospital` are optional text, typed as written on the paper. `hospital` can also be a clinic or a laboratory. Blank is stored as NULL. The page of the paper shows them. The app does not join two spellings of one name. The second route is for papers that came by the quick upload or before this step.

Kinds: prescription, lab_report, discharge_summary, consultation, imaging, procedure_note, own_summary, vaccination, certificate, eye_test, directive, bill, insurance, other.

**Only the first seven can be sent.** The database refuses the others. "Claude may read this paper" is not ticked in advance. `POST /documents/{id}/allow` gives permission later. Set identity cards aside, also when they are inside a hospital file.

## Suggest a repeat

If a photo looks like an earlier page (256-bit difference hash, 12 bits or fewer apart), or a PDF page has the same text of over 100 characters, the page has `data-looks-like="file:page"`. The person opens both and decides. **The app never sets a page aside.** Two people's certificates can look almost the same.

## Read

`POST /documents/{id}/extract` sends only the pages of that paper. A whole file is sent and shown as it is. Otherwise the app makes one PDF: PDF pages as they are, photos prepared as in `specs/ingest.md`. In this step only a prescription can be read. Without permission: 409.

## Changes to existing code

- `documents` loses `sha256`, `media_type` and `storage_key`. `find_document` becomes `find_file`. `show_file` and `run_reading` use the pages.
- A file that was uploaded here and is uploaded again by the quick way opens the paper or the sort page. It is not read.
- `successful_extraction` and `read_rows` use only readings with `reader = 'prescription'`.
- The change of the database cannot count the pages of old PDFs. `create_app` counts them once after it. **Until then an old PDF is shown and sent whole**, never as page 1 only.

**Tests:** `test_10_upload.py`

**Not here:** sorting by Claude, reading e-mail, HEIC. TIFF and Word files are refused: export them as PDF.
