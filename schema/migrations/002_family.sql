-- Step 2: more than one person. Spec: specs/family.md, specs/backup.md
-- The runner adds BEGIN, the checks, the version number and COMMIT. Do not write them here.

ALTER TABLE people ADD COLUMN date_of_birth TEXT;       -- YYYY-MM-DD
ALTER TABLE people ADD COLUMN sex TEXT CHECK (sex IN ('female', 'male', 'other'));
ALTER TABLE people ADD COLUMN blood_group TEXT;
ALTER TABLE people ADD COLUMN blood_group_source TEXT;  -- the report it was copied from

CREATE TRIGGER people_no_delete BEFORE DELETE ON people
BEGIN SELECT RAISE(ABORT, 'a person cannot be deleted'); END;

CREATE TABLE contacts (
    id             INTEGER PRIMARY KEY,
    person_id      INTEGER NOT NULL REFERENCES people(id),
    name           TEXT NOT NULL CHECK (name <> ''),
    relation       TEXT NOT NULL CHECK (relation <> ''),  -- wife, son, family doctor, surgeon
    phone          TEXT NOT NULL CHECK (phone <> ''),
    call_order     INTEGER NOT NULL CHECK (call_order > 0),
    decision_order INTEGER CHECK (decision_order > 0)     -- only for someone named in a signed directive
);

CREATE TABLE backups (
    id        INTEGER PRIMARY KEY,
    made_at   TEXT NOT NULL,
    file_name TEXT NOT NULL
);
