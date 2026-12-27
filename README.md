# medbot

A personal medical records app for one family. It reads a prescription, you check every medicine against the page, and it saves the list you confirmed.

It gives no medical advice. It runs only on your laptop.

## What you need

- A Mac. The target machine is a 2017 Intel MacBook Air with macOS 12.
- [uv](https://docs.astral.sh/uv/). It installs the right Python (3.12) by itself.
- An Anthropic API key. Each reading is a paid API call, probably under $0.15 for a one-page prescription (an estimate).
- An internet connection for reading prescriptions.

## Set up (once)

Run all commands from the project folder. Keep that folder outside Desktop and Documents, which iCloud may sync.

1. Install uv, if `uv --version` does not work:

   ```
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

   Then open a new terminal.

2. Install the packages:

   ```
   uv sync
   ```

3. Make the data folder and the key file:

   ```
   mkdir -p ~/medbot-data
   chmod 700 ~/medbot-data
   nano ~/medbot-data/medbot.env
   ```

   Put this one line in the file, with your own key. Save with Ctrl+O, Enter, then leave with Ctrl+X.

   ```
   ANTHROPIC_API_KEY=your-key-here
   ```

   Do not `export` the key in your shell. Other tools, such as Claude Code, may then use it and bill it.

4. Turn on FileVault (System Preferences, Security & Privacy).

5. Ask the person whose prescriptions these are for their consent.

## Start and stop the app

```
uv run --env-file ~/medbot-data/medbot.env medbot serve
```

Open http://127.0.0.1:8000 in a browser. To stop the app, press Ctrl+C in the terminal.

## Try it with the made-up samples first

This uses a separate folder, so the samples do not mix with real records. It still calls the API and costs money.

```
MEDBOT_DATA_DIR=~/medbot-try uv run --env-file ~/medbot-data/medbot.env medbot serve
```

Upload `samples/sample-1-clean.png` and `samples/sample-2-traps.png` and review them. Then stop the app and run:

```
MEDBOT_DATA_DIR=~/medbot-try uv run medbot report --labels samples/sample-labels.csv
```

## Use it with a real prescription

### 1. Write the labels first

Do this **before** you upload, so that the reading cannot influence what you write. Labels are only needed for the error report.

Copy the template once (`-n` does not overwrite an existing file):

```
cp -n samples/labels-template.csv ~/medbot-data/labels.csv
```

Add one row for each medicine. `samples/sample-labels.csv` shows examples.

| Column | What to write |
|---|---|
| `document` | The exact file name you will upload. Two documents must not share a name. |
| `page`, `line` | Numbers from 1. `line` counts the medicines on the page, not lines of text. |
| `handwritten` | `yes` or `no` |
| `name` | As written. Required. |
| `strength`, `frequency`, `duration`, `instructions` | As written. Leave empty if not written. |
| `action` | `take` or `stop` |

Write `UNCLEAR` for anything you cannot read.

### 2. Upload

Accepted files are JPEG, PNG, WebP and PDF, up to 20 MB. HEIC (the iPhone default) is not accepted: export it as JPEG first. Remove the password from a locked PDF.

The page is sent to the Claude API. It can show a name, address or phone number. Anthropic keeps the request for up to 30 days, or longer if it is flagged or the law requires it.

The same file uploaded twice opens the existing document and is not read again.

### 3. Review

1. Count the medicines on the page, including stopped ones, and type the date (such as `05 MAR 2026`, or `unknown`). Do this before you see the reading.
2. Deal with each entry:
   - **Flagged entry:** type it from the page. You do not see the reading until you have typed. If they differ, check the page again and save.
   - **Other entry:** press "This matches the page", or correct it.
   - **Not on the page:** reject it.
3. If a medicine is missing, use "Add a medicine that is missing here".
4. Press **Finish**. The number of kept entries must equal your count. If your count was wrong, use "I miscounted".

In the typing boxes, leave a box empty if nothing is written, and type `unclear` if you cannot read it.

**Finishing closes the document for good.**

### 4. See the confirmed medicines

http://127.0.0.1:8000/medicines

This shows what was confirmed on each finished prescription. It is **not** a list of what the person takes today.

## Error report

The report compares what the AI first read with your labels. Your corrections in review do not count.

```
uv run medbot report --labels ~/medbot-data/labels.csv
```

Add `--only handwritten` or `--only printed` to report on one kind.

A **silent error** is a wrong value with no flag, or a missed medicine. The target is zero. If there is one, find the cause before you rely on the app. See [specs/error-report.md](specs/error-report.md).

A few prescriptions with no errors do not show that the app is safe. With zero errors in 25 medicines, the true rate could still be about 11%.

## Your data

Everything is in `~/medbot-data`:

| Item | Content |
|---|---|
| `medbot.db` | Readings and your decisions |
| `files/` | The original uploads |
| `medbot.env` | Your API key |
| `labels.csv` | Your labels |

The app makes no backup. Never copy this folder into the project or commit it.

## Settings

Set these before the command, as in the sample run above.

| Variable | Default | Meaning |
|---|---|---|
| `MEDBOT_DATA_DIR` | `~/medbot-data` | Where records are kept |
| `MEDBOT_PERSON` | `Parent` | Name of the person, used only when the database is first made |
| `MEDBOT_MODEL` | `claude-opus-5-6` | Claude model |
| `MEDBOT_EFFORT` | `medium` | Reading effort |

The address is always `127.0.0.1:8000`. There is no login, so do not make the app reachable from other machines.

## Problems

| What you see | What to do |
|---|---|
| `address already in use` | Another program, perhaps an earlier `medbot serve`, is using port 8000. Stop it with Ctrl+C in its terminal. `lsof -i :8000` shows what it is. |
| "This document could not be read." | Check that you started the app with `--env-file`, that the key is correct and has credit, and that you are online. Then press "Try reading it again". |
| `Nothing compared` in the report | No labelled file has been read yet, or the `document` names do not match the uploaded file names. |
| `row N: ...` from the report | Fix that row in the labels file. Row 1 is the header. |
| `Two documents have the same file name` | The report cannot run with two uploads of the same name. Use a different name for each file. |

Do not set `ANTHROPIC_LOG=debug` with real files, because the log would contain the pages.

## Tests

```
uv run pytest
```

The tests use made-up data and make no paid calls.
