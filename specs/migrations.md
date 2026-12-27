# Migrations

A change to the database is a numbered file in `schema/migrations/`: `002_family.sql`, then `003_upload.sql` and so on. `schema/schema.sql` stays as it is and is version 1. The files for later steps wait in `later/`. **The app never reads `later/`.** Copy a file only when its step starts, because the code of the step before does not work with it.

## In `db.py`

`MIGRATIONS` is the folder, next to `SCHEMA`. `connect()` keeps its signature and does this:

1. Open the database. A new one gets `schema.sql`.
2. Read `PRAGMA user_version`. 0 means version 1.
3. If the version is higher than the highest file number, raise `DatabaseTooNew` and change nothing. The message says to update the app.
4. If no file is waiting, continue. `connect()` runs on every request, so this path must stay cheap.
5. If the database is not new, copy it with SQLite's own backup call to `backups/medbot-v<old>-<time>.db` in the data folder, readable only by the owner. Do not copy the file with `shutil`: it can be mid-write.
6. For each waiting file, in number order: turn foreign keys off, `BEGIN IMMEDIATE`, run the file, run `PRAGMA foreign_key_check`, set `user_version`, commit.
7. Turn foreign keys on again, also after an error.

An SQL error, or a row from `foreign_key_check`, undoes that file completely and raises `MigrationFailed`. The message has the file number and the SQLite message. Files that succeeded before it stay.

## Things that go wrong easily

- `executescript` commits any open transaction before it starts. Put `BEGIN IMMEDIATE;` at the start of the text it runs, and leave the transaction open for the check.
- `PRAGMA foreign_keys` does nothing inside a transaction.
- A migration file must not contain `BEGIN` or `COMMIT`. The word `BEGIN` inside a trigger is normal.

## Rules for a new migration

Never edit a file after it was used on real records. Write the next number. Add a test that starts from the version before it.

**Tests:** `tests/test_7_migrations.py`

**Not here:** going back to an older version. To go back, stop the app and restore the copy by hand.
