# Steps

| Step | Result | Specs | State |
|---|---|---|---|
| 1 | Read a prescription, check it, measure the errors | below | built. The five real prescriptions are **not** done. |
| 2 | More than one person, safe database changes, encrypted backup | `migrations.md`, `family.md`, `backup.md` | tests ready |
| 3 | Upload many files and sort them | `upload.md` | tests ready in `later/step-3` |
| 4 | The app suggests the history and the current medicines from papers | `read-papers.md`, `health-facts.md`, `current-medicines.md` | tests ready in `later/step-4` |
| 5 | Emergency screen and history | `emergency-screen.md`, `timeline.md` | tests ready in `later/step-5` |
| 6 | Lab reports and trends | `lab-reports.md` | tests come first |
| 7 | Family phones, also without signal | `phone-access.md` | tests ready in `later/step-7` |

`daily-prescriptions.md` can be done at any time after step 3.

Everything happens in the app: upload, checking, history and the emergency screen. The app makes no printed page and no file to share. **So the goal of this project is met only after step 7.** Until then the records are on one laptop.

A step is done when its test groups and all earlier ones pass, and Gurdeep did its hands-on check. **Real papers wait for two reports:** five prescriptions (step 1) and ten other papers (`specs/read-papers.md`).

# Step 1: prescriptions

## Goal

Gurdeep uploads a prescription for one parent. The app reads it, Gurdeep checks each medicine against the page, and the app saves the confirmed entries. A report then shows how often the reading was wrong.

## The path

1. Upload a JPEG, PNG, WebP or PDF. The original is kept unchanged. (`specs/ingest.md`)
2. Claude copies out the medicines in a fixed shape. (`specs/extraction.md`)
3. Code checks format and plausibility, and flags problems. (`specs/validation.md`)
4. Gurdeep counts the medicines on the page **before** seeing the reading, then deals with each entry. For a flagged entry, they type it without seeing the reading. (`specs/review.md`)
5. Confirmed entries of finished documents appear at `/medicines`.
6. `medbot report` compares the original reading with hand-made labels. (`specs/error-report.md`)

## Done when

- All tests pass.
- Both files in `samples/` go through the full path in a browser.
- Five real prescriptions, at least two of them handwritten, were labelled first and then went through the full path.
- The error report has been read. **One silent error in name, strength, frequency, instructions or action, or one missed medicine, means step 1 is not done.** Find the cause first.

Five prescriptions show whether the approach works. They do not show that it is safe. With zero errors in 25 medicines, the true rate could still be about 11%.

## Not in step 1

Lab reports, surgery notes, a medicine timeline, a one-page summary, matching against a medicine list, a second reading, login, hosting, reminders, WhatsApp, a mobile app, HEIC files, more than one person in the interface, a current medication page.

`/medicines` is a plain list of what was confirmed on each prescription. It is **not** a list of what the parent takes today, and the page must say so.

## Open (none blocks the build)

- OPEN: Which Indian medicine list to use for a later check of names. Completeness and licence are not checked.
- OPEN: How to reopen a finished document. Step 1 closes it for good.
- OPEN: Where the later web version runs, and what consent and data protection it needs.
