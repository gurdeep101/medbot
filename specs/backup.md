# Backup

The records are on one laptop. If it is lost, everything is lost.

`uv run medbot backup --to /Volumes/STICK` asks for a password twice without showing it, makes the backup and prints its name. Error messages say what to do next.

## `make_backup(data_dir, target_dir, password, run, now) -> Path`

1. Refuse a password under 12 characters, a target folder that does not exist or is inside the data folder, and a name that is already used.
2. Make a work folder inside `backups/` in the data folder. Put a copy of the database in it, made with SQLite's own backup call, and a copy of `files/`. **Never the `.env` file.**
3. `hdiutil create -encryption AES-256 -stdinpass -volname medbot -srcfolder <work> <target>/medbot-YYYY-MM-DD-HHMM.dmg`
4. Open it again with `hdiutil attach -stdinpass -readonly -nobrowse -mountpoint <folder>`. Compare the SHA-256 of every file with the work folder. Always run `hdiutil detach`, also after a difference.
5. Only if everything matches, add a row to `backups`.
6. Always delete the work folder.

The password goes to `hdiutil` as `input`, as bytes without a line end. It never appears in an argument, a log or a message, because other programs can see arguments.

`run` is `subprocess.run`. The tests pass a stand-in.

## Why this way

`hdiutil` is part of macOS, so there is no dependency, and a family member can open the file on any Mac with the password. They cannot open it on Windows or a phone.

## Hands-on check, by Gurdeep, once

The tests cannot prove that the real tool works. With made-up data:

1. Make a backup onto a USB stick.
2. Double-click it in Finder and type the password. The database and the pages must be there.
3. Copy the content to a new folder and start the app with `MEDBOT_DATA_DIR` set to that folder.
4. Write the password on paper and keep it away from the laptop. **Nobody can recover the backup without it.**

**Tests:** `tests/test_9_backup.py`

**Not here:** automatic backups, cloud storage, deleting old backups. A backup on the same disk as the laptop does not protect against loss.
