-- medbot step 1. Applied by db.connect() when the database file is new.
-- What the AI read is evidence: it is never changed. What a person decided lives in reviews.

CREATE TABLE people (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE documents (
    id             INTEGER PRIMARY KEY,
    person_id      INTEGER NOT NULL REFERENCES people(id),
    original_name  TEXT NOT NULL,
    sha256         TEXT NOT NULL,
    media_type     TEXT NOT NULL CHECK (media_type IN
                     ('image/jpeg', 'image/png', 'image/webp', 'application/pdf')),
    storage_key    TEXT NOT NULL,           -- relative to the data folder, never absolute
    uploaded_at    TEXT NOT NULL,
    medicine_count INTEGER CHECK (medicine_count >= 0),  -- counted by the person, before seeing the reading
    first_medicine_count INTEGER CHECK (first_medicine_count >= 0),  -- as first sent; a recount leaves it
    document_date  TEXT,                    -- typed by the person: YYYY-MM-DD or 'unknown'
    finished_at    TEXT,
    UNIQUE (person_id, sha256)
);

CREATE TABLE extractions (
    id             INTEGER PRIMARY KEY,
    document_id    INTEGER NOT NULL REFERENCES documents(id),
    created_at     TEXT NOT NULL,
    model          TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    status         TEXT NOT NULL CHECK (status IN ('ok', 'failed')),
    failure_code   TEXT,                    -- short code only, never text from the document
    raw_json       TEXT,                    -- the reading as received, with unclear values removed
    input_tokens   INTEGER,
    output_tokens  INTEGER
);

CREATE TABLE extracted_medicines (
    id                INTEGER PRIMARY KEY,
    extraction_id     INTEGER NOT NULL REFERENCES extractions(id),
    source_page       INTEGER NOT NULL,
    line              INTEGER NOT NULL,
    line_text         TEXT NOT NULL,
    name              TEXT,
    strength          TEXT,
    form              TEXT,
    frequency         TEXT,
    times_per_day     INTEGER,
    duration          TEXT,
    instructions      TEXT,
    action            TEXT NOT NULL CHECK (action IN ('take', 'stop', 'unclear')),
    unclear_fields    TEXT NOT NULL DEFAULT '[]'   -- JSON list
);

CREATE TABLE flags (
    id           INTEGER PRIMARY KEY,
    extraction_id INTEGER NOT NULL REFERENCES extractions(id),
    medicine_id  INTEGER REFERENCES extracted_medicines(id),  -- NULL: flag on the whole document
    field        TEXT NOT NULL,
    code         TEXT NOT NULL,
    message      TEXT NOT NULL
);

-- One row for each entry a person dealt with. medicine_id is NULL when the AI missed the
-- medicine and the person added it.
CREATE TABLE reviews (
    id              INTEGER PRIMARY KEY,
    document_id     INTEGER NOT NULL REFERENCES documents(id),
    medicine_id     INTEGER UNIQUE REFERENCES extracted_medicines(id),
    typed_name      TEXT,                   -- blind typing, before the reading was shown
    typed_strength  TEXT,
    typed_frequency TEXT,
    typed_duration  TEXT,
    typed_instructions TEXT,
    typed_action    TEXT,
    typed_at        TEXT,
    decision        TEXT CHECK (decision IN ('confirmed', 'corrected', 'rejected', 'added')),
    name            TEXT,                   -- final values
    strength        TEXT,
    frequency       TEXT,
    duration        TEXT,
    instructions    TEXT,
    action          TEXT CHECK (action IN ('take', 'stop', 'unclear')),
    decided_at      TEXT,
    CHECK (decision IS NULL OR decision = 'rejected' OR (name IS NOT NULL AND name <> '')),
    CHECK (decision <> 'added' OR medicine_id IS NULL)
);

-- The only source for any list or summary.
CREATE VIEW confirmed_medicines AS
SELECT r.id AS review_id, d.person_id, d.id AS document_id, d.document_date,
       r.name, r.strength, r.frequency, r.duration, r.instructions, r.action, m.source_page, r.decision
FROM reviews r
JOIN documents d ON d.id = r.document_id
LEFT JOIN extracted_medicines m ON m.id = r.medicine_id
WHERE d.finished_at IS NOT NULL
  AND r.decision IN ('confirmed', 'corrected', 'added');

CREATE TRIGGER extracted_medicines_no_update BEFORE UPDATE ON extracted_medicines
BEGIN SELECT RAISE(ABORT, 'extracted_medicines is read-only'); END;
CREATE TRIGGER extracted_medicines_no_delete BEFORE DELETE ON extracted_medicines
BEGIN SELECT RAISE(ABORT, 'extracted_medicines is read-only'); END;
CREATE TRIGGER extractions_no_update BEFORE UPDATE ON extractions
BEGIN SELECT RAISE(ABORT, 'extractions is read-only'); END;
CREATE TRIGGER extractions_no_delete BEFORE DELETE ON extractions
BEGIN SELECT RAISE(ABORT, 'extractions is read-only'); END;
CREATE TRIGGER flags_no_update BEFORE UPDATE ON flags
BEGIN SELECT RAISE(ABORT, 'flags is read-only'); END;
CREATE TRIGGER flags_no_delete BEFORE DELETE ON flags
BEGIN SELECT RAISE(ABORT, 'flags is read-only'); END;
