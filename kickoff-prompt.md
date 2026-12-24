# Kickoff

## Before you start (about 10 minutes)

1. Install `uv` and Claude Code if you do not have them.
2. Unzip this folder to a place outside Desktop and Documents, such as `~/code/medbot`. Then run `git init` in it.
3. Run `uv sync`, then `uv run pytest`. Expect **219 failed, 5 passed**. The failures are correct: the code is not written yet.
4. Run `mkdir ~/medbot-data`. Put `ANTHROPIC_API_KEY=...` in the file `~/medbot-data/medbot.env`. Do not export the key in your shell, because Claude Code may then use it and bill it.
5. Turn on FileVault. Ask your dad for consent.

## First prompt: paste this in plan mode (Shift+Tab until it says plan)

> Read CLAUDE.md, spec.md, architecture.md and specs/validation.md.
>
> Task: write the functions in src/medbot/parsing.py so that tests/test_1_parsing.py passes. Change no other file.
>
> Show me your plan first. In the plan, list any text that the spec does not cover, and what your code returns for it. The answer should be None unless the spec says otherwise.

## Next prompts, one at a time

Start each in plan mode. Commit when the group passes. Use `/clear` between them.

| Order | Test group | Spec | Files |
|---|---|---|---|
| 2 | `test_2_validation.py` | `specs/validation.md` | `validation.py` |
| 3 | `test_3_report.py` | `specs/error-report.md` | `report.py` |
| 4 | `test_4_ingest.py` | `specs/ingest.md` | `ingest.py` |
| 5 | `test_5_extraction.py` | `specs/extraction.md` | `extraction.py` |
| 6 | `test_6_review_app.py` | `specs/review.md` | `db.py`, `app.py`, `templates/` |
| 7 | all | `architecture.md` | `cli.py` |

> Read CLAUDE.md and [spec]. Task: make tests/[group] pass by writing [files]. Change no other file. Show me your plan first.

## Then try it

1. Copy the two images in `samples/` through the app first. They are made up. This is also the first real call to the API, so look for errors here.
2. Write the labels for your five prescriptions in `~/medbot-data/labels.csv` **before** you upload them.
3. Upload them, review them and run the report.
