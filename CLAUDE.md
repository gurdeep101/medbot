# medbot

A personal medical records app for one family. Papers are uploaded in the app, Claude reads them, a person checks every fact, and the app shows the history, what each person takes now and an emergency screen. `spec.md` says which step is being built.

## Hard rules

1. **Never guess.** Unclear text stays unclear. Code flags a problem and never corrects a value.
2. **Nothing is shown as a fact or a medicine until a person has confirmed it.** The app suggests and a person decides, one by one. What a paper said (`confirmed_medicines`, `medicines_on_paper`) and what a person takes now (`current_medications`) are never mixed.
3. **What the AI read is never changed.** Decisions go in `reviews` and `paper_reviews`.
4. **A flagged reading is not sent to the browser** until the person has typed their own reading. Hiding it with CSS or JavaScript does not count.
5. **No medical advice.** The app does not say that a dose is right, wrong, safe or dangerous. Checks say "check this entry", nothing more.
6. **Medical files stay in `~/medbot-data`.** Never open, list, copy or print anything in that folder. Never put real names, medicines, doses, dates of illness or files in code, tests, logs, commits or chat. If you need an example, make one up. Treat the repo as public.
7. **Only the Claude API receives a page.** No other network calls, analytics, CDNs or web fonts.
8. **Laptop only until step 7 starts.** Bind to 127.0.0.1, also after that. Never build a login page. See `specs/phone-access.md`.
9. **The target for silent errors is zero** in name, strength, frequency, instructions and action, and for missed medicines. See `specs/error-report.md`.
10. **Say what is not known.** An empty field shows "not recorded". Never show "none" or "no" where nobody was asked.

## Commands

```
uv sync
uv run pytest tests/test_1_parsing.py                          # one group
uv run pytest                                                  # everything
uv run --env-file ~/medbot-data/medbot.env medbot serve        # http://127.0.0.1:8000
uv run medbot report --labels ~/medbot-data/labels.csv
uv run medbot backup --to /Volumes/STICK
```

Only Gurdeep runs `serve`, `report` and `backup` on real files. You may run them with `MEDBOT_DATA_DIR` set to a temporary folder and the files in `samples/`. A real API call costs money: ask first.

## Where things are

- `spec.md`: the steps, their order, and when each is done
- `kickoff-2.md`: the prompts for each step
- `architecture.md`: parts, data flow, decisions and reasons
- `specs/`: one file for each part
- `schema/schema.sql`, `schema/migrations/`, `src/medbot/extraction_schema.py`, `prompt.py`, `config.py`: complete. Change them only after a decision.
- `later/`: tables and tests for later steps. Do not read, run or copy them before that step.
- SQL is only in files whose name starts with `db`
- `tests/`: written before the code. Groups 1 to 6 pass. A new group fails at the start of its step on purpose.

## Hardware

The app must run on a 2017 Intel MacBook Air, 8 GB RAM, macOS 12. Every package in `uv.lock` was checked for a wheel for that machine on 2026-12-24. Current `pypdfium2` needs macOS 13, so do not add it. Show PDFs with the browser.

## How to work

- Do only the task named. Do not refactor other code.
- Create no extra files, READMEs or summaries unless asked.
- Add no dependency without asking. State its licence and its support for Intel macOS 12.
- Comment only where the reason is not obvious. No emojis.
- Do not change the tests, the schema or the prompt to make a test pass. If a test looks wrong, stop and say so.
- Keep diffs small. Report in five lines or fewer: what changed, what was tested, what is open.
- Commit after each test group passes.
