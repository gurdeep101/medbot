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
```

## Parts

| Part | File | Spec |
|---|---|---|
| Accept and prepare files | `ingest.py` | `specs/ingest.md` |
| Read one prescription | `extraction.py`, `extraction_schema.py`, `prompt.py` | `specs/extraction.md` |
| Understand text, flag problems | `parsing.py`, `validation.py` | `specs/validation.md` |
| Web pages | `app.py`, `templates/` | `specs/review.md` |
| Error report | `report.py` | `specs/error-report.md` |
| All SQL | `db.py`, `schema/schema.sql` | this file |
| Commands | `cli.py` | this file |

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

## Kept easy to host later

- All SQL is in `db.py`. File locations in the database are relative keys.
- Every document belongs to a row in `people`.
- Settings come from the environment, in `config.py`.
- The reader is passed in to `create_app`.

Not done on purpose: login, user accounts, HTTPS, a queue, a second database. Before hosting, the app needs all of these reviewed, plus protection against forged form posts.

## Privacy

- Each page goes to the Claude API. Claude Opus 5.6 needs 30-day data retention, so Anthropic keeps the request for up to 30 days, or longer if it is flagged or the law requires it: https://support.claude.com/en/articles/15425996-data-retention-practices-for-covered-models
- The copy that is sent has no photo metadata such as location. The page itself can show a name, address or phone number.
- Logs contain ids and short codes, never text from a page. Do not set `ANTHROPIC_LOG=debug` with real files.
