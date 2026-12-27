# Kickoff for steps 2 to 7

One step at a time. Each step is used and checked before the next one starts.

## Before you start

1. Stop the app. Copy the data folder: `cp -Rp ~/medbot-data ~/medbot-data-before-step-2`. Do this again before each step.
2. The repo should be private. It will describe how your family's records are kept.
3. Run `uv sync`, then `uv run pytest`. Expect **325 passed, 38 failed, 2 errors**. All failures and errors are in groups 7 to 9: that code is not written yet. If a group from 0 to 6 fails, stop.

## Step 2: family, safe database changes, backup

First prompt, in plan mode:

> Read CLAUDE.md, spec.md, architecture.md and specs/migrations.md.
>
> Task: change src/medbot/db.py so that tests/test_7_migrations.py passes. Change no other file.
>
> Show me your plan first. In the plan, say what happens to an existing database if the computer stops in the middle of a change.

Then one prompt for each row, in plan mode. Commit when the group passes. Use `/clear` between them.

> Read CLAUDE.md and [spec]. Task: make tests/[group] pass by writing [files]. Change no other file. All earlier groups must still pass. Show me your plan first.

| Group | Spec | Files |
|---|---|---|
| `test_8_family.py` | `specs/family.md` | `people.py`, `forms.py`, `dates.py`, `db.py`, `app.py`, `templates/` |
| `test_9_backup.py` | `specs/backup.md` | `backup.py`, `db.py`, `cli.py` |
| **Hands-on check** in `specs/backup.md` | | |

After each group, in a new session:

> Read [spec] and the last commit. List every rule in the spec that the code breaks or that no test covers. Change nothing.

## Steps 3, 4, 5 and 7: copy the files, then the same prompt

The tests and tables are ready in `later/`. Copy them only when the step starts.

| Step | Copy first | Groups, in order | Specs | New files in `src/medbot/` |
|---|---|---|---|---|
| 3 Upload | `uv add "pypdf>=7,<8"`<br>`cp later/step-3/*.sql schema/migrations/`<br>`cp later/step-3/test_*.py tests/` | 10 | `upload.md` | `uploads.py` |
| 4 History from papers | `cp later/step-4/*.sql schema/migrations/`<br>`cp later/step-4/test_*.py tests/`<br>`cp later/step-4/paper_*.py src/medbot/` | 11, then 12, then 13 | `current-medicines.md`, `health-facts.md`, `read-papers.md` | `current.py`, `facts.py`, `papers.py`, `paper_validation.py`, `db_health.py` |
| 5 Emergency screen and history | `cp later/step-5/*.sql schema/migrations/`<br>`cp later/step-5/test_*.py tests/` | 14, then 15 | `emergency-screen.md`, `timeline.md` | `emergency.py`, `timeline.py` |
| 7 Family phones | `cp later/step-7/*.sql schema/migrations/`<br>`cp later/step-7/test_*.py tests/` | 17 | `phone-access.md` | `access.py` |

During step 4, groups 12 and 13 fail to load until their code exists. Run one group at a time.

Step 7 can come before step 6. Then rename `007_access.sql` to `006_access.sql`, and `006_labs.sql` to `007_labs.sql`. The numbers must follow the order of use.

## Step 6 and the prescription additions: tests first

`specs/lab-reports.md` and `specs/daily-prescriptions.md` have acceptance lists and no tests.

> Read CLAUDE.md, architecture.md and [spec]. Write tests/test_[N]_[name].py from the acceptance list, in the style of the existing tests. Use made-up data only. Write no other code. Then list what the spec leaves open.

Read the tests before you go on.

## Before real papers

- The error report on five real prescriptions (`spec.md`, step 1).
- The report on ten real papers (`specs/read-papers.md`).
