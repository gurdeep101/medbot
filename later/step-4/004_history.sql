-- Step 4: the app suggests facts from papers, a person decides, and each person has a list of what they take now.
-- Specs: specs/read-papers.md, specs/health-facts.md, specs/current-medicines.md

-- ---------- What Claude read. Never changed, and never shown as a fact. ----------
CREATE TABLE paper_facts (
    id            INTEGER PRIMARY KEY,
    extraction_id INTEGER NOT NULL REFERENCES extractions(id),
    kind          TEXT NOT NULL CHECK (kind IN ('allergy', 'no_known_allergies', 'condition', 'operation', 'medicine')),
    source_page   INTEGER NOT NULL,
    line_text     TEXT NOT NULL,                        -- the words on the page
    name          TEXT, date_text TEXT, side TEXT, reaction TEXT, device TEXT, strength TEXT, frequency TEXT,
    unclear_fields TEXT NOT NULL DEFAULT '[]'
);
CREATE TRIGGER paper_facts_no_update BEFORE UPDATE ON paper_facts
BEGIN SELECT RAISE(ABORT, 'paper_facts is read-only'); END;
CREATE TRIGGER paper_facts_no_delete BEFORE DELETE ON paper_facts
BEGIN SELECT RAISE(ABORT, 'paper_facts is read-only'); END;
CREATE TABLE paper_flags (
    id INTEGER PRIMARY KEY, paper_fact_id INTEGER NOT NULL REFERENCES paper_facts(id),
    field TEXT NOT NULL, code TEXT NOT NULL, message TEXT NOT NULL
);

-- ---------- What a person decided ----------
CREATE TABLE paper_reviews (
    id            INTEGER PRIMARY KEY,
    paper_fact_id INTEGER NOT NULL UNIQUE REFERENCES paper_facts(id),
    typed_name TEXT, typed_strength TEXT, typed_frequency TEXT, typed_at TEXT,   -- blind typing, always kept
    decision      TEXT CHECK (decision IN ('accepted', 'same', 'rejected')),     -- same: already in the facts
    fact_table    TEXT, fact_id INTEGER,                -- the fact this paper supports
    name TEXT, strength TEXT, frequency TEXT,           -- an accepted medicine: what the paper says
    decided_at    TEXT,
    CHECK (typed_at IS NOT NULL OR decision IS NOT NULL)
);
ALTER TABLE documents ADD COLUMN allergy_answer TEXT
    CHECK (allergy_answer IN ('names one', 'says none', 'not mentioned'));
CREATE TABLE person_names (                             -- one person is written in many ways
    id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES people(id),
    written TEXT NOT NULL COLLATE NOCASE UNIQUE
);

-- Every medicine that a finished prescription or an accepted line of another paper names.
CREATE VIEW medicines_on_paper AS
SELECT 'rx-' || review_id AS key, person_id, document_id, document_date, name, strength, frequency, action
FROM confirmed_medicines
UNION ALL
SELECT 'paper-' || r.id, d.person_id, d.id, d.document_date, r.name, r.strength, r.frequency, 'take'
FROM paper_reviews r JOIN paper_facts f ON f.id = r.paper_fact_id JOIN extractions e ON e.id = f.extraction_id
JOIN documents d ON d.id = e.document_id
WHERE f.kind = 'medicine' AND r.decision = 'accepted';
CREATE TABLE medicine_answers (                         -- "not taken now" or "seen", for one line of one paper
    key TEXT PRIMARY KEY, answered_at TEXT NOT NULL
);

-- ---------- What a person takes now ----------
-- A change of dose is a stop and a new row, so the history stays.
CREATE TABLE medications (
    id           INTEGER PRIMARY KEY,
    person_id    INTEGER NOT NULL REFERENCES people(id),
    name         TEXT NOT NULL CHECK (name <> ''),      -- brand, as on the strip, bottle or pen
    composition  TEXT,                                  -- active ingredient, as printed on the pack
    strength     TEXT,
    site         TEXT NOT NULL CHECK (site IN ('mouth', 'left eye', 'right eye', 'both eyes', 'skin',
                                               'injection', 'inhaled', 'other')),
    frequency    TEXT,                                  -- as written, such as 1-0-1
    dose_morning TEXT,                                  -- used when the amount differs by time, such as insulin
    dose_noon    TEXT,
    dose_evening TEXT,
    dose_night   TEXT,
    instructions TEXT,
    reason       TEXT,
    high_risk    INTEGER NOT NULL DEFAULT 0 CHECK (high_risk IN (0, 1)),  -- ticked by a person, never by the app
    started_on   TEXT,
    planned_end  TEXT,                                  -- when passed: "check this". Never ends the entry.
    source       TEXT NOT NULL CHECK (source <> ''),    -- strip, bottle, or the paper and its date
    document_id  INTEGER,
    entered_at   TEXT NOT NULL,
    stopped_on   TEXT,
    stop_reason  TEXT,
    CHECK (coalesce(frequency, dose_morning, dose_noon, dose_evening, dose_night) IS NOT NULL),
    CHECK ((stopped_on IS NULL) = (stop_reason IS NULL)),
    FOREIGN KEY (document_id, person_id) REFERENCES documents (id, person_id)
);
CREATE TRIGGER medications_keep_history BEFORE UPDATE ON medications
WHEN OLD.stopped_on IS NOT NULL
  OR (OLD.person_id, OLD.name, OLD.composition, OLD.strength, OLD.site, OLD.frequency, OLD.dose_morning, OLD.dose_noon,
      OLD.dose_evening, OLD.dose_night, OLD.instructions, OLD.reason, OLD.high_risk, OLD.started_on, OLD.planned_end,
      OLD.source, OLD.document_id, OLD.entered_at)
  IS NOT
     (NEW.person_id, NEW.name, NEW.composition, NEW.strength, NEW.site, NEW.frequency, NEW.dose_morning, NEW.dose_noon,
      NEW.dose_evening, NEW.dose_night, NEW.instructions, NEW.reason, NEW.high_risk, NEW.started_on, NEW.planned_end,
      NEW.source, NEW.document_id, NEW.entered_at)
BEGIN SELECT RAISE(ABORT, 'stop this entry and add a new one'); END;
CREATE TRIGGER medications_no_delete BEFORE DELETE ON medications
BEGIN SELECT RAISE(ABORT, 'stop this entry instead'); END;

CREATE TABLE medication_pauses (
    id              INTEGER PRIMARY KEY,
    medication_id   INTEGER NOT NULL REFERENCES medications(id),
    paused_on       TEXT NOT NULL,
    told_by         TEXT NOT NULL CHECK (told_by <> ''),
    restart_planned TEXT,
    restarted_on    TEXT
);
CREATE UNIQUE INDEX one_open_pause ON medication_pauses (medication_id) WHERE restarted_on IS NULL;

-- "I checked the whole list." list_json is the list as it was, so a later change can be noticed.
CREATE TABLE medication_checks (
    id              INTEGER PRIMARY KEY,
    person_id       INTEGER NOT NULL REFERENCES people(id),
    checked_on      TEXT NOT NULL,
    checked_by      TEXT NOT NULL CHECK (checked_by <> ''),
    checked_against TEXT NOT NULL CHECK (checked_against IN ('strips and bottles', 'the person', 'a doctor')),
    list_json       TEXT NOT NULL
);

-- The only source for "takes now".
CREATE VIEW current_medications AS
SELECT m.*, p.paused_on, p.told_by, p.restart_planned
FROM medications m LEFT JOIN medication_pauses p ON p.medication_id = m.id AND p.restarted_on IS NULL
WHERE m.stopped_on IS NULL;

-- An empty allergy list must never look like "no allergies".
ALTER TABLE people ADD COLUMN allergy_status TEXT NOT NULL DEFAULT 'not asked'
    CHECK (allergy_status IN ('not asked', 'none known', 'listed'));
ALTER TABLE people ADD COLUMN allergy_status_source TEXT;

-- Facts are closed with a reason, never edited or deleted.
CREATE TABLE allergies (
    id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES people(id),
    substance TEXT NOT NULL CHECK (substance <> ''),    -- exactly as written, even if it looks misspelt
    reaction  TEXT,
    certainty TEXT NOT NULL CHECK (certainty IN ('confirmed', 'to be checked')),
    source TEXT NOT NULL CHECK (source <> ''), document_id INTEGER, on_page INTEGER NOT NULL DEFAULT 1 CHECK (on_page = 1),
    entered_at TEXT NOT NULL, closed_at TEXT, close_reason TEXT,
    CHECK ((closed_at IS NULL) = (close_reason IS NULL)), CHECK (trim(close_reason) <> ''),
    FOREIGN KEY (document_id, person_id) REFERENCES documents (id, person_id)
);
CREATE TABLE conditions (
    id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES people(id),
    name TEXT NOT NULL CHECK (name <> ''),
    status TEXT NOT NULL CHECK (status IN ('active', 'past', 'papers disagree')),
    since TEXT,                                         -- YYYY, YYYY-MM or YYYY-MM-DD
    source TEXT NOT NULL CHECK (source <> ''), document_id INTEGER, on_page INTEGER NOT NULL DEFAULT 1 CHECK (on_page IN (0, 1)),
    entered_at TEXT NOT NULL, closed_at TEXT, close_reason TEXT,
    CHECK ((closed_at IS NULL) = (close_reason IS NULL)), CHECK (trim(close_reason) <> ''),
    FOREIGN KEY (document_id, person_id) REFERENCES documents (id, person_id)
);
CREATE TABLE procedures (
    id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES people(id),
    name TEXT NOT NULL CHECK (name <> ''),
    side TEXT CHECK (side IN ('left', 'right', 'both')),
    done_on TEXT NOT NULL,                              -- as for since, or 'unknown'
    hospital TEXT,
    device TEXT, device_serial TEXT,                    -- something left in the body
    mri_note TEXT,                                      -- copied from the implant card only
    source TEXT NOT NULL CHECK (source <> ''), document_id INTEGER, on_page INTEGER NOT NULL DEFAULT 1 CHECK (on_page IN (0, 1)),
    entered_at TEXT NOT NULL, closed_at TEXT, close_reason TEXT,
    CHECK ((closed_at IS NULL) = (close_reason IS NULL)), CHECK (trim(close_reason) <> ''),
    FOREIGN KEY (document_id, person_id) REFERENCES documents (id, person_id)
);
CREATE TABLE questions (                                -- something a doctor or a paper must still settle
    id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES people(id),
    question TEXT NOT NULL CHECK (question <> ''),
    ask_whom TEXT,
    source TEXT NOT NULL CHECK (source <> ''), document_id INTEGER, on_page INTEGER NOT NULL DEFAULT 1 CHECK (on_page IN (0, 1)),
    entered_at TEXT NOT NULL, closed_at TEXT, close_reason TEXT,  -- close_reason is the answer
    CHECK ((closed_at IS NULL) = (close_reason IS NULL)), CHECK (trim(close_reason) <> ''),
    FOREIGN KEY (document_id, person_id) REFERENCES documents (id, person_id)
);
CREATE TABLE policies (
    id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES people(id),
    insurer TEXT NOT NULL CHECK (insurer <> ''), policy_number TEXT NOT NULL CHECK (policy_number <> ''),
    helpline TEXT, valid_to TEXT,
    source TEXT NOT NULL CHECK (source <> ''), document_id INTEGER, on_page INTEGER NOT NULL DEFAULT 1 CHECK (on_page IN (0, 1)),
    entered_at TEXT NOT NULL, closed_at TEXT, close_reason TEXT,
    CHECK ((closed_at IS NULL) = (close_reason IS NULL)), CHECK (trim(close_reason) <> ''),
    FOREIGN KEY (document_id, person_id) REFERENCES documents (id, person_id)
);
-- A living will. The app says that it exists, its state and where it is. It never says what it asks for.
CREATE TABLE directives (
    id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES people(id),
    state TEXT NOT NULL CHECK (state IN ('draft, not signed', 'signed and attested')),
    written_on TEXT NOT NULL,
    kept_at TEXT NOT NULL CHECK (kept_at <> ''),
    source TEXT NOT NULL CHECK (source <> ''), document_id INTEGER, on_page INTEGER NOT NULL DEFAULT 1 CHECK (on_page IN (0, 1)),
    entered_at TEXT NOT NULL, closed_at TEXT, close_reason TEXT,
    CHECK ((closed_at IS NULL) = (close_reason IS NULL)), CHECK (trim(close_reason) <> ''),
    FOREIGN KEY (document_id, person_id) REFERENCES documents (id, person_id)
);

-- A fact can only be closed, once, with a reason.
CREATE TRIGGER allergies_close_only BEFORE UPDATE ON allergies
WHEN OLD.closed_at IS NOT NULL OR NEW.closed_at IS NULL
  OR (OLD.id, OLD.person_id, OLD.substance, OLD.reaction, OLD.certainty, OLD.source, OLD.document_id, OLD.on_page, OLD.entered_at)
  IS NOT (NEW.id, NEW.person_id, NEW.substance, NEW.reaction, NEW.certainty, NEW.source, NEW.document_id, NEW.on_page, NEW.entered_at)
BEGIN SELECT RAISE(ABORT, 'close this fact and add a new one'); END;
CREATE TRIGGER allergies_no_delete BEFORE DELETE ON allergies
BEGIN SELECT RAISE(ABORT, 'close this fact instead'); END;
CREATE TRIGGER conditions_close_only BEFORE UPDATE ON conditions
WHEN OLD.closed_at IS NOT NULL OR NEW.closed_at IS NULL
  OR (OLD.id, OLD.person_id, OLD.name, OLD.status, OLD.since, OLD.source, OLD.document_id, OLD.on_page, OLD.entered_at)
  IS NOT (NEW.id, NEW.person_id, NEW.name, NEW.status, NEW.since, NEW.source, NEW.document_id, NEW.on_page, NEW.entered_at)
BEGIN SELECT RAISE(ABORT, 'close this fact and add a new one'); END;
CREATE TRIGGER conditions_no_delete BEFORE DELETE ON conditions
BEGIN SELECT RAISE(ABORT, 'close this fact instead'); END;
CREATE TRIGGER procedures_close_only BEFORE UPDATE ON procedures
WHEN OLD.closed_at IS NOT NULL OR NEW.closed_at IS NULL
  OR (OLD.id, OLD.person_id, OLD.name, OLD.side, OLD.done_on, OLD.hospital, OLD.device, OLD.device_serial, OLD.mri_note, OLD.source, OLD.document_id, OLD.on_page, OLD.entered_at)
  IS NOT (NEW.id, NEW.person_id, NEW.name, NEW.side, NEW.done_on, NEW.hospital, NEW.device, NEW.device_serial, NEW.mri_note, NEW.source, NEW.document_id, NEW.on_page, NEW.entered_at)
BEGIN SELECT RAISE(ABORT, 'close this fact and add a new one'); END;
CREATE TRIGGER procedures_no_delete BEFORE DELETE ON procedures
BEGIN SELECT RAISE(ABORT, 'close this fact instead'); END;
CREATE TRIGGER questions_close_only BEFORE UPDATE ON questions
WHEN OLD.closed_at IS NOT NULL OR NEW.closed_at IS NULL
  OR (OLD.id, OLD.person_id, OLD.question, OLD.ask_whom, OLD.source, OLD.document_id, OLD.on_page, OLD.entered_at)
  IS NOT (NEW.id, NEW.person_id, NEW.question, NEW.ask_whom, NEW.source, NEW.document_id, NEW.on_page, NEW.entered_at)
BEGIN SELECT RAISE(ABORT, 'close this fact and add a new one'); END;
CREATE TRIGGER questions_no_delete BEFORE DELETE ON questions
BEGIN SELECT RAISE(ABORT, 'close this fact instead'); END;
CREATE TRIGGER policies_close_only BEFORE UPDATE ON policies
WHEN OLD.closed_at IS NOT NULL OR NEW.closed_at IS NULL
  OR (OLD.id, OLD.person_id, OLD.insurer, OLD.policy_number, OLD.helpline, OLD.valid_to, OLD.source, OLD.document_id, OLD.on_page, OLD.entered_at)
  IS NOT (NEW.id, NEW.person_id, NEW.insurer, NEW.policy_number, NEW.helpline, NEW.valid_to, NEW.source, NEW.document_id, NEW.on_page, NEW.entered_at)
BEGIN SELECT RAISE(ABORT, 'close this fact and add a new one'); END;
CREATE TRIGGER policies_no_delete BEFORE DELETE ON policies
BEGIN SELECT RAISE(ABORT, 'close this fact instead'); END;
CREATE TRIGGER directives_close_only BEFORE UPDATE ON directives
WHEN OLD.closed_at IS NOT NULL OR NEW.closed_at IS NULL
  OR (OLD.id, OLD.person_id, OLD.state, OLD.written_on, OLD.kept_at, OLD.source, OLD.document_id, OLD.on_page, OLD.entered_at)
  IS NOT (NEW.id, NEW.person_id, NEW.state, NEW.written_on, NEW.kept_at, NEW.source, NEW.document_id, NEW.on_page, NEW.entered_at)
BEGIN SELECT RAISE(ABORT, 'close this fact and add a new one'); END;
CREATE TRIGGER directives_no_delete BEFORE DELETE ON directives
BEGIN SELECT RAISE(ABORT, 'close this fact instead'); END;

-- The allergy status follows the allergies.
CREATE TRIGGER allergy_added AFTER INSERT ON allergies WHEN NEW.closed_at IS NULL
BEGIN UPDATE people SET allergy_status = 'listed', allergy_status_source = NULL WHERE id = NEW.person_id; END;
CREATE TRIGGER last_allergy_closed AFTER UPDATE OF closed_at ON allergies
WHEN NOT EXISTS (SELECT 1 FROM allergies WHERE person_id = NEW.person_id AND closed_at IS NULL)
BEGIN UPDATE people SET allergy_status = 'not asked', allergy_status_source = NULL WHERE id = NEW.person_id; END;
CREATE TRIGGER allergy_status_agrees BEFORE UPDATE OF allergy_status, allergy_status_source ON people
WHEN (NEW.allergy_status = 'listed') IS NOT EXISTS (SELECT 1 FROM allergies WHERE person_id = NEW.id AND closed_at IS NULL)
  OR (NEW.allergy_status = 'none known' AND trim(coalesce(NEW.allergy_status_source, '')) = '')
BEGIN SELECT RAISE(ABORT, 'the allergy status does not agree with the allergies'); END;
CREATE TRIGGER paper_flags_no_update BEFORE UPDATE ON paper_flags
BEGIN SELECT RAISE(ABORT, 'paper_flags is read-only'); END;
CREATE TRIGGER paper_flags_no_delete BEFORE DELETE ON paper_flags
BEGIN SELECT RAISE(ABORT, 'paper_flags is read-only'); END;
