-- Step 3: many files, sorted before anything is sent. Spec: specs/upload.md
-- A file is bytes. A document is one paper. One PDF can hold many papers; one paper can be many photos.

CREATE TABLE files (
    id            INTEGER PRIMARY KEY,
    sha256        TEXT NOT NULL UNIQUE,
    original_name TEXT NOT NULL,
    media_type    TEXT NOT NULL CHECK (media_type IN ('image/jpeg', 'image/png', 'image/webp', 'application/pdf')),
    storage_key   TEXT NOT NULL,
    uploaded_for  INTEGER NOT NULL REFERENCES people(id),
    page_count    INTEGER CHECK (page_count > 0),       -- NULL: an old PDF that the app has not counted yet
    uploaded_at   TEXT NOT NULL
);
CREATE TABLE file_pages (
    file_id        INTEGER NOT NULL REFERENCES files(id),
    page           INTEGER NOT NULL CHECK (page > 0),
    picture_hash   TEXT,                                -- photos; used only to suggest a repeat
    text_hash      TEXT,                                -- PDF pages with text; used only to suggest a repeat
    set_aside      TEXT CHECK (set_aside IN ('repeat', 'blank', 'advert', 'identity', 'not needed')),
    repeat_of_file INTEGER, repeat_of_page INTEGER,     -- set by a person, never by the app
    PRIMARY KEY (file_id, page),
    FOREIGN KEY (repeat_of_file, repeat_of_page) REFERENCES file_pages(file_id, page),
    CHECK ((set_aside IS 'repeat') = (repeat_of_file IS NOT NULL AND repeat_of_page IS NOT NULL)),
    CHECK (repeat_of_file IS NOT file_id OR repeat_of_page IS NOT page)
);
INSERT INTO files (sha256, original_name, media_type, storage_key, uploaded_for, page_count, uploaded_at)
    SELECT sha256, min(original_name), media_type, storage_key, min(person_id),
           CASE WHEN media_type = 'application/pdf' THEN NULL ELSE 1 END, min(uploaded_at)
    FROM documents GROUP BY sha256;
INSERT INTO file_pages (file_id, page) SELECT id, 1 FROM files;

DROP VIEW confirmed_medicines;
CREATE TABLE documents_new (
    id             INTEGER PRIMARY KEY,
    person_id      INTEGER NOT NULL REFERENCES people(id),
    kind           TEXT NOT NULL CHECK (kind IN ('prescription', 'lab_report', 'discharge_summary', 'consultation',
        'imaging', 'procedure_note', 'own_summary', 'vaccination', 'certificate', 'eye_test', 'directive',
        'bill', 'insurance', 'other')),
    original_name  TEXT NOT NULL,                       -- the title shown in lists; labels.csv uses it
    may_send       INTEGER NOT NULL CHECK (may_send IN (0, 1)),
    uploaded_at    TEXT NOT NULL,
    medicine_count INTEGER CHECK (medicine_count >= 0),
    first_medicine_count INTEGER CHECK (first_medicine_count >= 0),
    document_date  TEXT,
    finished_at    TEXT,
    doctor         TEXT CHECK (doctor <> ''),           -- as written on the paper
    hospital       TEXT CHECK (hospital <> ''),         -- or clinic, or laboratory
    CHECK (may_send = 0 OR kind IN ('prescription', 'lab_report', 'discharge_summary', 'consultation', 'imaging',
                                    'procedure_note', 'own_summary'))
);
INSERT INTO documents_new (id, person_id, kind, original_name, may_send, uploaded_at, medicine_count,
    first_medicine_count, document_date, finished_at)
    SELECT id, person_id, 'prescription', original_name, 1, uploaded_at, medicine_count,
    first_medicine_count, document_date, finished_at FROM documents;
CREATE TABLE document_pages (
    document_id INTEGER NOT NULL REFERENCES documents(id),
    position    INTEGER NOT NULL CHECK (position > 0),  -- page number within the paper
    file_id     INTEGER NOT NULL, file_page INTEGER NOT NULL,
    PRIMARY KEY (document_id, position),
    UNIQUE (document_id, file_id, file_page),
    FOREIGN KEY (file_id, file_page) REFERENCES file_pages(file_id, page)
);
INSERT INTO document_pages SELECT d.id, 1, f.id, 1 FROM documents d JOIN files f ON f.sha256 = d.sha256;
DROP TABLE documents;
ALTER TABLE documents_new RENAME TO documents;
CREATE UNIQUE INDEX documents_owner ON documents (id, person_id);   -- facts refer to a paper and its person together
CREATE INDEX documents_by_person ON documents (person_id, document_date);

ALTER TABLE extractions ADD COLUMN reader TEXT NOT NULL DEFAULT 'prescription';
CREATE TRIGGER reading_needs_permission BEFORE INSERT ON extractions
WHEN (SELECT may_send FROM documents WHERE id = NEW.document_id) IS NOT 1
BEGIN SELECT RAISE(ABORT, 'this document may not be sent'); END;

CREATE VIEW confirmed_medicines AS                      -- unchanged from schema.sql
SELECT r.id AS review_id, d.person_id, d.id AS document_id, d.document_date,
       r.name, r.strength, r.frequency, r.duration, r.instructions, r.action, m.source_page, r.decision
FROM reviews r
JOIN documents d ON d.id = r.document_id
LEFT JOIN extracted_medicines m ON m.id = r.medicine_id
WHERE d.finished_at IS NOT NULL
  AND r.decision IN ('confirmed', 'corrected', 'added');

-- A page is in one paper, or set aside, or unsorted. Papers from before this step are left as they are.
CREATE TRIGGER page_in_one_paper BEFORE INSERT ON document_pages
WHEN EXISTS (SELECT 1 FROM document_pages WHERE file_id = NEW.file_id AND file_page = NEW.file_page)
  OR (SELECT set_aside FROM file_pages WHERE file_id = NEW.file_id AND page = NEW.file_page) IS NOT NULL
BEGIN SELECT RAISE(ABORT, 'this page is already sorted'); END;
CREATE TRIGGER page_not_aside_in_paper BEFORE UPDATE OF set_aside ON file_pages
WHEN NEW.set_aside IS NOT NULL
 AND EXISTS (SELECT 1 FROM document_pages WHERE file_id = NEW.file_id AND file_page = NEW.page)
BEGIN SELECT RAISE(ABORT, 'this page is in a paper'); END;
