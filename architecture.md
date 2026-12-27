# Architecture

```
file -> ingest -> original on disk
           |
           v
      upright copy -> extraction (Claude API) -> raw reading, read-only
                                                    |
                                               validation -> flags
                                                    |
                                                 review (person) -> reviews -> confirmed_medicines
raw reading + flags + labels.csv -> report

files -> pages -> papers -> Claude reads -> suggestions -> a person decides -> facts -> emergency screen, history
                                                        medicines on paper -> suggestion -> a person confirms -> current list
```

Every arrow from a reading to a fact goes through a person.

## Parts

| Part | File | Spec |
|---|---|---|
| Accept and prepare files | `ingest.py` | `specs/ingest.md` |
| Read one prescription | `extraction.py`, `extraction_schema.py`, `prompt.py` | `specs/extraction.md` |
| Understand text, flag problems | `parsing.py`, `validation.py` | `specs/validation.md` |
| Web pages | `app.py`, `templates/` | `specs/review.md` |
| Error report | `report.py` | `specs/error-report.md` |
| All SQL | `db.py`, `db_health.py`, `schema/` | this file |
| Commands | `cli.py` | this file |
| Changes to the database | `db.py`, `schema/migrations/` | `specs/migrations.md` |
| People and contacts, checks on typed text | `people.py`, `forms.py` | `specs/family.md` |
| Encrypted backup | `backup.py` | `specs/backup.md` |
| Upload, sorting, pages, repeats | `uploads.py`, `ingest.py` | `specs/upload.md` |
| Suggestions from papers | `papers.py`, `paper_*.py` | `specs/read-papers.md` |
| Allergies, conditions, operations, questions | `facts.py` | `specs/health-facts.md` |
| What a person takes now | `current.py` | `specs/current-medicines.md` |
| Emergency screen | `emergency.py` | `specs/emergency-screen.md` |
| History | `timeline.py` | `specs/timeline.md` |
| More frequency forms, spot checks | existing files | `specs/daily-prescriptions.md` |
| Lab reports | `labs.py`, `lab_*.py` | `specs/lab-reports.md` |
| Family phones | `access.py` | `specs/phone-access.md` |

Each new page file has `add_routes(app, page, connection)`. `create_app` calls it. `app.py` keeps the review pages.

`db.connect()` creates the folder, the database and the first person if they do not exist, turns on foreign keys, and returns rows by name. `db.read_rows()` returns the original reading of every document that was read, with `flagged` true if the entry has any flag, and the set of document names read.

`medbot serve` starts the app on 127.0.0.1. `medbot report --labels PATH [--only handwritten|printed]` prints the report. `--only` keeps the documents that have, or do not have, a handwritten label row.

## Decisions

| Decision | Reason |
|---|---|
| Data folder is `~/medbot-data`, outside the code | Git cannot commit it, and Claude Code does not come across it. A home folder is also not synced by iCloud, but Desktop and Documents can be. |
| The person counts first | A missed medicine has no entry to flag, so no check on entries can find it. |
| The AI copies text and also gives `times_per_day` | Code reads "1-0-1" by itself. If the two disagree, the entry is flagged. |
| Every copied value must appear in the copied line | This catches a value that the AI changed or completed. |
| `claude-opus-5-6`, effort `medium` | Accuracy matters more than cost here. Compare `high` with the error report before changing. |
| No fallback to another model on a refusal | A silent change of model would make the error report wrong. The reading fails and can be repeated. |
| Pages come from the server, with little or no JavaScript | A flagged reading that is never sent cannot be seen. |
| Extraction runs inside the upload request | One user. A queue adds parts without a benefit. |
| Upload comes before the emergency screen | The facts come from papers that are uploaded in the app. Typing a whole history by hand would not be done. |
| Suggestions are decided one by one | Hospital papers contradict each other. One wrong fact on an emergency screen can cause harm. |
| Every allergy is typed blind | It is the fact where a mistake costs most. |
| The emergency screen is never stored | A stored copy gets old. Only a phone keeps the last one, for use without signal. |
| The private network does the sign-in | A login page for medical records is hard to get right and never finished. |
| The current list is suggested, never derived | A prescription says what was ordered. It does not say what is taken, or what was stopped later. |
| Entries are closed or stopped, never edited | A wrong dose that was corrected without a trace cannot be explained later. |
| A check of the list stores a copy of the list | Comparing copies finds any change. Comparing times misses two changes in the same second. |
| A source is text, with a link if the paper is in the app | A person can also be the source. |
| Numbered SQL files, no migration package | A few files and one short function. No dependency. |
| Backup with `hdiutil` | It is part of macOS, and the family can open the result on any Mac. |
| Each step brings its own tables | A table without a page that uses it is a guess. |

## Kept easy to host later

- All SQL is in `db.py` and `db_health.py`. File locations in the database are relative keys.
- Every document belongs to a row in `people`.
- Settings come from the environment, in `config.py`.
- The reader is passed in to `create_app`.

Not done on purpose: login, user accounts, HTTPS, a queue, a second database. Before hosting, the app needs all of these reviewed, plus protection against forged form posts.

## Privacy

- Each page goes to the Claude API. Claude Opus 5.6 needs 30-day data retention, so Anthropic keeps the request for up to 30 days, or longer if it is flagged or the law requires it: https://support.claude.com/en/articles/15425996-data-retention-practices-for-covered-models
- The copy that is sent has no photo metadata such as location. The page itself can show a name, address or phone number.
- Logs contain ids and short codes, never text from a page. Do not set `ANTHROPIC_LOG=debug` with real files.
