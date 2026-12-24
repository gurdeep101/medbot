"""The supplied schema. These tests pass at handoff and must keep passing."""

import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.execute("PRAGMA foreign_keys = ON")
    c.executescript((ROOT / "schema/schema.sql").read_text())
    c.executescript("""
        INSERT INTO people VALUES (1, 'Made Up');
        INSERT INTO documents (id, person_id, original_name, sha256, media_type, storage_key, uploaded_at)
          VALUES (1, 1, 'a.jpg', 'x', 'image/jpeg', 'files/x', '2026-12-24');
        INSERT INTO extractions (id, document_id, created_at, model, prompt_version, status)
          VALUES (1, 1, '2026-12-24', 'm', '1', 'ok');
        INSERT INTO extracted_medicines (id, extraction_id, source_page, line, line_text, name, action)
          VALUES (1, 1, 1, 1, 'Zyntrol', 'Zyntrol', 'take');
    """)
    return c


@pytest.mark.parametrize("sql", [
    "UPDATE extracted_medicines SET name = 'Other'",
    "DELETE FROM extracted_medicines",
    "UPDATE extractions SET raw_json = '{}'",
])
def test_reading_cannot_be_changed(conn, sql):
    with pytest.raises(sqlite3.IntegrityError, match="read-only"):
        conn.execute(sql)


def test_only_decided_entries_of_finished_documents_are_confirmed(conn):
    conn.execute("INSERT INTO reviews (document_id, medicine_id, decision, name) VALUES (1, 1, 'confirmed', 'Zyntrol')")
    assert conn.execute("SELECT count(*) FROM confirmed_medicines").fetchone()[0] == 0
    conn.execute("UPDATE documents SET finished_at = '2026-12-24'")
    assert conn.execute("SELECT count(*) FROM confirmed_medicines").fetchone()[0] == 1
    conn.execute("UPDATE reviews SET decision = 'rejected'")
    assert conn.execute("SELECT count(*) FROM confirmed_medicines").fetchone()[0] == 0


def test_medical_files_are_ignored_by_git():
    lines = (ROOT / ".gitignore").read_text().splitlines()
    assert {"medbot-data/", "*.db", "*.jpg", "*.png", "*.pdf", "*.csv", "*.env"} <= set(lines)
