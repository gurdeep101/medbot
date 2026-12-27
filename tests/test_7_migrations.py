"""Numbered changes to the database. Spec: specs/migrations.md"""

import shutil
import sqlite3
from pathlib import Path

import pytest

from medbot import db

ROOT = Path(__file__).parent.parent
SCHEMA = ROOT / "schema"
LATEST = max(int(p.name[:3]) for p in (SCHEMA / "migrations").glob("*.sql"))


def version(folder) -> int:
    conn = sqlite3.connect(folder / "medbot.db")
    try:
        return conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()


def old_database(folder) -> None:
    """What step 1 leaves behind: the first schema, no version number, one finished prescription."""
    folder.mkdir(exist_ok=True)
    conn = sqlite3.connect(folder / "medbot.db")
    conn.executescript((SCHEMA / "schema.sql").read_text())
    conn.executescript("""
        INSERT INTO people VALUES (1, 'Made Up');
        INSERT INTO documents (id, person_id, original_name, sha256, media_type, storage_key, uploaded_at, medicine_count,
                               document_date, finished_at)
          VALUES (1, 1, 'a.jpg', 'x', 'image/jpeg', 'files/x', '2026-12-24', 1, '2026-12-05', '2026-12-24');
        INSERT INTO extractions (id, document_id, created_at, model, prompt_version, status)
          VALUES (1, 1, '2026-12-24', 'm', '1', 'ok');
        INSERT INTO extracted_medicines (id, extraction_id, source_page, line, line_text, name, action)
          VALUES (1, 1, 1, 1, 'Zyntrol', 'Zyntrol', 'take');
        INSERT INTO reviews (document_id, medicine_id, decision, name, action) VALUES (1, 1, 'confirmed', 'Zyntrol', 'take');
    """)
    conn.close()


@pytest.fixture
def migrations(tmp_path, monkeypatch):
    """A copy of the migrations folder that a test may add to."""
    folder = tmp_path / "migrations"
    shutil.copytree(SCHEMA / "migrations", folder)
    monkeypatch.setattr(db, "MIGRATIONS", folder)
    return folder


def test_new_database_has_the_latest_version_and_needs_no_copy(tmp_path):
    db.connect(tmp_path / "d").close()
    assert version(tmp_path / "d") == LATEST
    assert not list((tmp_path / "d").glob("backups/*"))


def test_old_database_is_copied_first_and_then_changed(tmp_path):
    old_database(tmp_path / "d")
    conn = db.connect(tmp_path / "d")
    assert version(tmp_path / "d") == LATEST
    assert [r["name"] for r in db.confirmed_medicines(conn)] == ["Zyntrol"]
    [copy] = (tmp_path / "d" / "backups").glob("medbot-v1-*.db")
    kept = sqlite3.connect(copy)
    assert kept.execute("PRAGMA user_version").fetchone()[0] in (0, 1)
    assert kept.execute("SELECT name FROM confirmed_medicines").fetchone()[0] == "Zyntrol"
    assert copy.stat().st_mode & 0o077 == 0


def test_opening_again_changes_nothing(tmp_path):
    old_database(tmp_path / "d")
    db.connect(tmp_path / "d").close()
    db.connect(tmp_path / "d").close()
    assert len(list((tmp_path / "d" / "backups").iterdir())) == 1


def test_a_failed_change_is_undone_completely(tmp_path, migrations):
    old_database(tmp_path / "d")
    (migrations / "900_bad.sql").write_text("CREATE TABLE half (id INTEGER); INSERT INTO nowhere VALUES (1);")
    with pytest.raises(db.MigrationFailed, match="900"):
        db.connect(tmp_path / "d")
    conn = sqlite3.connect(tmp_path / "d" / "medbot.db")
    assert version(tmp_path / "d") == LATEST
    assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'half'").fetchone()


def test_a_change_that_breaks_a_link_between_tables_is_undone(tmp_path, migrations):
    old_database(tmp_path / "d")
    (migrations / "900_orphan.sql").write_text("UPDATE documents SET person_id = 77;")
    with pytest.raises(db.MigrationFailed):
        db.connect(tmp_path / "d")
    conn = sqlite3.connect(tmp_path / "d" / "medbot.db")
    assert conn.execute("SELECT person_id FROM documents").fetchone()[0] == 1


def test_foreign_keys_are_on_after_a_change(tmp_path):
    old_database(tmp_path / "d")
    assert db.connect(tmp_path / "d").execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_a_newer_database_is_refused_and_left_alone(tmp_path):
    db.connect(tmp_path / "d").close()
    conn = sqlite3.connect(tmp_path / "d" / "medbot.db")
    conn.execute("PRAGMA user_version = 999")
    conn.close()
    with pytest.raises(db.DatabaseTooNew):
        db.connect(tmp_path / "d")
    assert version(tmp_path / "d") == 999
