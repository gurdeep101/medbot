# medbot

A personal medical records app for one family. Step 1 reads prescriptions, a person checks every medicine, and the app saves the confirmed list.

## Hard rules

1. **Never guess.** Unclear text stays unclear. Code flags a problem and never corrects a value.
2. **Nothing is shown as a medicine until a person has confirmed it.** The only source for a list or summary is the view `confirmed_medicines`.
3. **What the AI read is never changed.** Decisions go in `reviews`.
4. **A flagged reading is not sent to the browser** until the person has typed their own reading. Hiding it with CSS or JavaScript does not count.
5. **No medical advice.** The app does not say that a dose is right, wrong, safe or dangerous. Checks say "check this entry", nothing more.
6. **Medical files stay in `~/medbot-data`.** Never open, list, copy or print anything in that folder. Never put real names, medicines or files in code, tests, logs, commits or chat. If you need an example, make one up.
7. **Only the Claude API receives a page.** No other network calls, analytics, CDNs or web fonts.
8. **Laptop only.** Bind to 127.0.0.1. Do not build login or hosting.
9. **The target for silent errors is zero** in name, strength, frequency, instructions and action, and for missed medicines. See `specs/error-report.md`.

## Commands

```
uv sync
uv run pytest tests/test_1_parsing.py                          # one group
uv run pytest                                                  # everything
uv run --env-file ~/medbot-data/medbot.env medbot serve        # http://127.0.0.1:8000
uv run medbot report --labels ~/medbot-data/labels.csv
```

Only Gurdeep runs `serve` and `report` on real files. You may run them with `MEDBOT_DATA_DIR` set to a temporary folder and the files in `samples/`. A real API call costs money: ask first.

## Where things are

- `spec.md`: scope of step 1 and when it is done
- `architecture.md`: parts, data flow, decisions and reasons
- `specs/`: one file for each part
- `schema/schema.sql`, `src/medbot/extraction_schema.py`, `prompt.py`, `config.py`: complete. Change them only after a decision.
- Other files in `src/medbot/`: names and types are fixed, bodies are yours to write
- `tests/`: written before the code. Groups 1 to 6 fail at the start on purpose.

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
