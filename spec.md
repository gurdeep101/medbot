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
- The error report has been read. **One silent error in name, strength, frequency or action, or one missed medicine, means step 1 is not done.** Find the cause first.

Five prescriptions show whether the approach works. They do not show that it is safe. With zero errors in 25 medicines, the true rate could still be about 11%.

## Not in step 1

Lab reports, surgery notes, a medicine timeline, a one-page summary, matching against a medicine list, a second reading, login, hosting, reminders, WhatsApp, a mobile app, HEIC files, more than one person in the interface, a current medication page.

`/medicines` is a plain list of what was confirmed on each prescription. It is **not** a list of what the parent takes today, and the page must say so.

## Planned for step 2

A second page, **current medication**: a list the person keeps by hand, ticking what the parent takes now, with the date it was last checked. The app never works it out from prescriptions. Start only after the error report shows that the reading can be trusted.

## Open (none blocks the build)

- OPEN: Which Indian medicine list to use for layer 3 in step 2. Completeness and licence are not checked.
- OPEN: Whether to record that a medicine count was changed (`specs/review.md`).
- OPEN: How to reopen a finished document. Step 1 closes it for good.
- OPEN: Whether some unflagged entries should also be typed blind, to catch silent errors in daily use.
- OPEN: Where the later web version runs, and what consent and data protection it needs.
