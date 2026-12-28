-- Step 6: lab reports. Spec: specs/lab-reports.md

CREATE TABLE extracted_lab_results (
    id INTEGER PRIMARY KEY,
    extraction_id INTEGER NOT NULL REFERENCES extractions(id),
    source_page INTEGER NOT NULL, line INTEGER NOT NULL, line_text TEXT NOT NULL,
    test_name TEXT, value TEXT, unit TEXT, reference_range TEXT,
    lab_mark TEXT,                                      -- H, L, * or bold, as printed
    sampled_on_text TEXT,                               -- one report can print results from several dates
    unclear_fields TEXT NOT NULL DEFAULT '[]'
);
CREATE TRIGGER extracted_lab_results_no_update BEFORE UPDATE ON extracted_lab_results
BEGIN SELECT RAISE(ABORT, 'extracted_lab_results is read-only'); END;
CREATE TRIGGER extracted_lab_results_no_delete BEFORE DELETE ON extracted_lab_results
BEGIN SELECT RAISE(ABORT, 'extracted_lab_results is read-only'); END;
CREATE TABLE lab_flags (
    id INTEGER PRIMARY KEY, lab_result_id INTEGER NOT NULL REFERENCES extracted_lab_results(id),
    field TEXT NOT NULL, code TEXT NOT NULL, message TEXT NOT NULL
);
CREATE TRIGGER lab_flags_no_update BEFORE UPDATE ON lab_flags
BEGIN SELECT RAISE(ABORT, 'lab_flags is read-only'); END;
CREATE TRIGGER lab_flags_no_delete BEFORE DELETE ON lab_flags
BEGIN SELECT RAISE(ABORT, 'lab_flags is read-only'); END;
CREATE TABLE lab_page_reviews (                         -- one page accepted as a whole
    document_id INTEGER NOT NULL REFERENCES documents(id), page INTEGER NOT NULL,
    row_count INTEGER NOT NULL CHECK (row_count >= 0),  -- counted by the person before seeing the reading
    accepted_at TEXT, PRIMARY KEY (document_id, page)
);
CREATE TABLE lab_reviews (
    id INTEGER PRIMARY KEY,
    document_id INTEGER NOT NULL REFERENCES documents(id),
    lab_result_id INTEGER UNIQUE REFERENCES extracted_lab_results(id),   -- NULL: added by a person
    asked_blind INTEGER NOT NULL DEFAULT 0 CHECK (asked_blind IN (0, 1)),  -- a flag, or a spot check
    typed_value TEXT,
    decision TEXT CHECK (decision IN ('confirmed', 'corrected', 'rejected', 'added')),
    test_name TEXT, value TEXT, unit TEXT, reference_range TEXT, lab_mark TEXT, sampled_on TEXT,
    repeats_id INTEGER REFERENCES lab_reviews(id),      -- an old result printed again as a trend
    decided_at TEXT,
    CHECK (decision IS NULL OR decision = 'rejected' OR (test_name IS NOT NULL AND value IS NOT NULL)),
    CHECK (decision <> 'added' OR lab_result_id IS NULL)
);
CREATE TABLE analytes (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE analyte_names (                            -- each laboratory's wording, linked by a person
    written TEXT PRIMARY KEY COLLATE NOCASE, analyte_id INTEGER NOT NULL REFERENCES analytes(id)
);
CREATE VIEW confirmed_lab_results AS
SELECT r.id AS review_id, d.person_id, d.id AS document_id, r.sampled_on, r.test_name, a.name AS analyte,
       r.value, r.unit, r.reference_range, r.lab_mark
FROM lab_reviews r JOIN documents d ON d.id = r.document_id
LEFT JOIN analyte_names n ON n.written = r.test_name LEFT JOIN analytes a ON a.id = n.analyte_id
WHERE d.finished_at IS NOT NULL AND r.decision IN ('confirmed', 'corrected', 'added') AND r.repeats_id IS NULL;
