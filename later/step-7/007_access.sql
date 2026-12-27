-- Step 7: who may open the app from another device. Spec: specs/phone-access.md

CREATE TABLE access (
    login TEXT PRIMARY KEY COLLATE NOCASE CHECK (login LIKE '_%@_%'),   -- the sign-in that the private network reports
    role  TEXT NOT NULL CHECK (role IN ('manage', 'view', 'emergency')),
    added_at TEXT NOT NULL
);
CREATE TABLE access_people (                            -- for view and emergency: whose records
    login     TEXT NOT NULL COLLATE NOCASE REFERENCES access(login) ON DELETE CASCADE,
    person_id INTEGER NOT NULL REFERENCES people(id),
    PRIMARY KEY (login, person_id)
);
CREATE TABLE access_log (
    id INTEGER PRIMARY KEY, at TEXT NOT NULL, login TEXT, method TEXT NOT NULL, path TEXT NOT NULL, status INTEGER NOT NULL
);
CREATE TRIGGER access_log_no_update BEFORE UPDATE ON access_log
BEGIN SELECT RAISE(ABORT, 'access_log is read-only'); END;
CREATE TRIGGER access_log_no_delete BEFORE DELETE ON access_log
BEGIN SELECT RAISE(ABORT, 'access_log is read-only'); END;
