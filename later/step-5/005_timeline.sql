-- Step 5: the history as one list. Spec: specs/timeline.md
-- Derived, so it can never disagree with the records.
CREATE VIEW timeline AS
SELECT person_id, document_date AS on_date, kind AS what, original_name AS title, id AS document_id FROM documents
UNION ALL SELECT person_id, done_on, 'operation', name || coalesce(', ' || side, ''), document_id FROM procedures WHERE closed_at IS NULL
UNION ALL SELECT person_id, since, 'condition', name, document_id FROM conditions WHERE closed_at IS NULL
UNION ALL SELECT person_id, started_on, 'medicine started', name || coalesce(' ' || strength, ''), document_id FROM medications WHERE started_on IS NOT NULL
UNION ALL SELECT person_id, stopped_on, 'medicine stopped', name || coalesce(' ' || strength, ''), document_id FROM medications WHERE stopped_on IS NOT NULL;
