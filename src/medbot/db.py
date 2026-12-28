"""All SQL lives here, so that the database can change later. Spec: architecture.md"""

import json
import os
import sqlite3
import tempfile
from datetime import date, datetime
from pathlib import Path

from medbot.extraction import ExtractionResult
from medbot.report import ReadRow
from medbot.validation import check_document, check_medicines

SCHEMA = Path(__file__).parents[2] / "schema" / "schema.sql"
MIGRATIONS = SCHEMA.parent / "migrations"


class DatabaseTooNew(Exception):
    pass


class MigrationFailed(Exception):
    pass


class NameTaken(Exception):
    pass


def connect(data_dir: Path, person_name: str = "Parent") -> sqlite3.Connection:
    data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    conn = sqlite3.connect(data_dir / "medbot.db", check_same_thread=False)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        files = sorted((int(path.name.split("_")[0]), path) for path in MIGRATIONS.glob("*.sql"))
        latest = files[-1][0] if files else 1
        version = _version(conn)
        if version > latest:
            raise DatabaseTooNew(
                f"The database has version {version}, but this app only knows version {latest}. Update the app."
            )
        is_new = not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'people'").fetchone()
        if is_new:
            conn.executescript("BEGIN;" + SCHEMA.read_text(encoding="utf-8") + "COMMIT;")
        if version < latest:
            if not is_new:
                _copy_before_change(conn, data_dir / "backups", version)
            _migrate(conn, [(number, path) for number, path in files if number > version])
        if not conn.execute("SELECT 1 FROM people").fetchone():
            with conn:
                conn.execute("INSERT INTO people (name) VALUES (?)", (person_name,))
    except BaseException:
        conn.close()
        raise
    return conn


def _version(conn) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0] or 1


def _copy_before_change(conn, folder: Path, version: int) -> None:
    folder.mkdir(exist_ok=True, mode=0o700)
    # mkstemp makes the file readable only by the owner. The final name is given to a complete copy only.
    handle, name = tempfile.mkstemp(prefix="unfinished-", dir=folder)
    os.close(handle)
    unfinished = Path(name)
    try:
        copy = sqlite3.connect(unfinished)
        try:
            conn.backup(copy)
            copied_version = _version(copy)
        finally:
            copy.close()
        # Another request may have changed the database since the version was read. It made its own copy.
        if copied_version == version:
            unfinished.replace(folder / f"medbot-v{version}-{datetime.now():%Y%m%d-%H%M%S}.db")
    finally:
        unfinished.unlink(missing_ok=True)


def _migrate(conn, files: list[tuple[int, Path]]) -> None:
    # Without autocommit, executescript would commit the open transaction before it starts.
    conn.autocommit = True
    conn.execute("PRAGMA foreign_keys = OFF")  # does nothing inside a transaction
    try:
        for number, path in files:
            try:
                conn.execute("BEGIN IMMEDIATE")
                if _version(conn) < number:  # another request may have run it while this one waited
                    conn.executescript(path.read_text(encoding="utf-8"))
                    broken = conn.execute("PRAGMA foreign_key_check").fetchone()
                    if broken:
                        raise MigrationFailed(
                            f"Change {number:03} was undone: a row in {broken['table']} points to a missing row "
                            f"in {broken['parent']}."
                        )
                    conn.execute(f"PRAGMA user_version = {number}")
                conn.execute("COMMIT")
            except sqlite3.Error as error:
                raise MigrationFailed(f"Change {number:03} was undone: {error}") from error
            finally:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.autocommit = sqlite3.LEGACY_TRANSACTION_CONTROL


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def read_rows(conn: sqlite3.Connection) -> tuple[list[ReadRow], set[str]]:
    documents = conn.execute(
        "SELECT d.original_name, e.id AS extraction_id FROM documents d "
        "JOIN extractions e ON e.document_id = d.id AND e.status = 'ok'"
    ).fetchall()
    names = [d["original_name"] for d in documents]
    if len(names) != len(set(names)):
        raise ValueError("Two documents have the same file name. The report cannot tell them apart.")
    rows = []
    for document in documents:
        for m in medicines(conn, document["extraction_id"]):
            rows.append(ReadRow(
                document["original_name"], m["source_page"], m["line"], m["name"], m["strength"],
                m["frequency"], m["duration"], m["instructions"], m["action"], bool(m["flagged"]),
            ))
    return rows, set(names)


def people(conn):
    return conn.execute("SELECT * FROM people ORDER BY id").fetchall()


def person(conn, person_id: int):
    return conn.execute("SELECT * FROM people WHERE id = ?", (person_id,)).fetchone()


def save_person(conn, person_id: int | None, values: dict) -> int:
    """Add a person, or change one. Raises NameTaken."""
    def same(name):  # SQLite ignores case only for A to Z
        return " ".join(name.split()).casefold()

    row = [values[k] for k in ("name", "date_of_birth", "sex", "blood_group", "blood_group_source")]
    with conn:
        # Check and write together: a double click must not add a person twice, as nobody can be deleted
        conn.execute("BEGIN IMMEDIATE")
        if any(p["id"] != person_id and same(p["name"]) == same(values["name"]) for p in people(conn)):
            raise NameTaken
        if person_id is None:
            return conn.execute(
                "INSERT INTO people (name, date_of_birth, sex, blood_group, blood_group_source) "
                "VALUES (?, ?, ?, ?, ?)", row,
            ).lastrowid
        conn.execute(
            "UPDATE people SET name = ?, date_of_birth = ?, sex = ?, blood_group = ?, blood_group_source = ? "
            "WHERE id = ?", (*row, person_id),
        )
        return person_id


def contacts(conn, person_id: int):
    return conn.execute(
        "SELECT * FROM contacts WHERE person_id = ? ORDER BY call_order, id", (person_id,)
    ).fetchall()


def add_contact(conn, person_id: int, values: dict) -> None:
    with conn:
        conn.execute(
            "INSERT INTO contacts (person_id, name, relation, phone, call_order, decision_order) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (person_id, *(values[k] for k in ("name", "relation", "phone", "call_order", "decision_order"))),
        )


def remove_contact(conn, contact_id: int) -> int | None:
    """The person whose contact it was, or None if there is no such contact."""
    with conn:
        row = conn.execute("SELECT person_id FROM contacts WHERE id = ?", (contact_id,)).fetchone()
        conn.execute("DELETE FROM contacts WHERE id = ?", (contact_id,))
    return row and row["person_id"]


def last_backup(conn) -> str | None:
    return conn.execute("SELECT max(made_at) FROM backups").fetchone()[0]


def add_backup(conn, made_at: str, file_name: str) -> None:
    with conn:
        conn.execute("INSERT INTO backups (made_at, file_name) VALUES (?, ?)", (made_at, file_name))


def copy_database(conn, path: Path) -> None:
    copy = sqlite3.connect(path)
    try:
        conn.backup(copy)
    finally:
        copy.close()


def documents(conn):
    return conn.execute(
        "SELECT d.*, p.name AS person_name, (SELECT status FROM extractions e WHERE e.document_id = d.id ORDER BY e.id DESC LIMIT 1) "
        "AS status FROM documents d JOIN people p ON p.id = d.person_id ORDER BY d.id DESC"
    ).fetchall()


def document(conn, document_id: int):
    return conn.execute(
        "SELECT d.*, p.name AS person_name FROM documents d JOIN people p ON p.id = d.person_id WHERE d.id = ?",
        (document_id,),
    ).fetchone()


def find_document(conn, sha256: str):
    return conn.execute(
        "SELECT d.*, p.name AS person_name FROM documents d JOIN people p ON p.id = d.person_id WHERE d.sha256 = ?",
        (sha256,),
    ).fetchone()


def add_document(
    conn, person_id: int, original_name: str, sha256: str, media_type: str, storage_key: str
) -> int | None:
    """None if the file is already stored, also when another request stored it a moment ago."""
    with conn:
        # Check and write together: two uploads at the same moment must not file one paper for two people
        conn.execute("BEGIN IMMEDIATE")
        if find_document(conn, sha256):
            return None
        return conn.execute(
            "INSERT INTO documents (person_id, original_name, sha256, media_type, storage_key, uploaded_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (person_id, original_name, sha256, media_type, storage_key, _now()),
        ).lastrowid


def move_document(conn, document_id: int, person_id: int) -> None:
    with conn:
        conn.execute(
            "UPDATE documents SET person_id = ? WHERE id = ? AND finished_at IS NULL", (person_id, document_id)
        )


def successful_extraction(conn, document_id: int):
    return conn.execute(
        "SELECT * FROM extractions WHERE document_id = ? AND status = 'ok'", (document_id,)
    ).fetchone()


def json_reading(extraction) -> dict:
    return json.loads(extraction["raw_json"])


def add_failed_extraction(conn, document_id: int, model: str, prompt_version: str, code: str) -> None:
    with conn:
        conn.execute(
            "INSERT INTO extractions (document_id, created_at, model, prompt_version, status, failure_code) "
            "VALUES (?, ?, ?, ?, 'failed', ?)",
            (document_id, _now(), model, prompt_version, code),
        )


def add_extraction(conn, document_id: int, prompt_version: str, result: ExtractionResult, today: date) -> None:
    """Store the reading and its flags together, or neither."""
    reading = result.reading
    with conn:
        extraction_id = conn.execute(
            "INSERT INTO extractions (document_id, created_at, model, prompt_version, status, raw_json, "
            "input_tokens, output_tokens) VALUES (?, ?, ?, ?, 'ok', ?, ?, ?)",
            (document_id, _now(), result.model, prompt_version, reading.model_dump_json(),
             result.input_tokens, result.output_tokens),
        ).lastrowid

        def add_flag(medicine_id, flag):
            conn.execute(
                "INSERT INTO flags (extraction_id, medicine_id, field, code, message) VALUES (?, ?, ?, ?, ?)",
                (extraction_id, medicine_id, flag.field, flag.code, flag.message),
            )

        for medicine, flags in zip(reading.medicines, check_medicines(reading)):
            values = medicine.model_dump()
            values["unclear_fields"] = json.dumps(values["unclear_fields"])
            medicine_id = conn.execute(
                f"INSERT INTO extracted_medicines (extraction_id, {', '.join(values)}) "
                f"VALUES (?{', ?' * len(values)})",
                (extraction_id, *values.values()),
            ).lastrowid
            for flag in flags:
                add_flag(medicine_id, flag)
        for flag in check_document(reading, today):
            add_flag(None, flag)


def medicines(conn, extraction_id: int):
    return conn.execute(
        "SELECT m.*, EXISTS (SELECT 1 FROM flags f WHERE f.medicine_id = m.id) AS flagged "
        "FROM extracted_medicines m WHERE m.extraction_id = ? ORDER BY m.source_page, m.line, m.id",
        (extraction_id,),
    ).fetchall()


def medicine(conn, medicine_id: int):
    return conn.execute(
        "SELECT m.*, e.document_id, EXISTS (SELECT 1 FROM flags f WHERE f.medicine_id = m.id) AS flagged "
        "FROM extracted_medicines m JOIN extractions e ON e.id = m.extraction_id WHERE m.id = ?",
        (medicine_id,),
    ).fetchone()


def medicine_flags(conn, medicine_id: int) -> list[str]:
    rows = conn.execute("SELECT message FROM flags WHERE medicine_id = ? ORDER BY id", (medicine_id,))
    return [row["message"] for row in rows]


def document_flags(conn, extraction_id: int) -> list[str]:
    rows = conn.execute(
        "SELECT message FROM flags WHERE extraction_id = ? AND medicine_id IS NULL ORDER BY id", (extraction_id,)
    )
    return [row["message"] for row in rows]


def review(conn, medicine_id: int):
    return conn.execute("SELECT * FROM reviews WHERE medicine_id = ?", (medicine_id,)).fetchone()


def added_reviews(conn, document_id: int):
    return conn.execute(
        "SELECT * FROM reviews WHERE document_id = ? AND medicine_id IS NULL ORDER BY id", (document_id,)
    ).fetchall()


def kept_count(conn, document_id: int) -> int:
    """Entries decided and not rejected."""
    return conn.execute(
        "SELECT count(*) FROM reviews WHERE document_id = ? AND decision IN ('confirmed', 'corrected', 'added')",
        (document_id,),
    ).fetchone()[0]


def save_typed(conn, document_id: int, medicine_id: int, typed: dict) -> None:
    """Blind typing. It is kept whether or not it matches the reading."""
    with conn:
        conn.execute(
            "INSERT INTO reviews (document_id, medicine_id, typed_name, typed_strength, typed_frequency, "
            "typed_duration, typed_instructions, typed_action, typed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (document_id, medicine_id, typed["name"], typed["strength"], typed["frequency"],
             typed["duration"], typed["instructions"], typed["action"], _now()),
        )


def decide(conn, document_id: int, medicine_id: int | None, decision: str, values: dict | None = None) -> None:
    values = values or {}
    row = [values.get(k) for k in ("name", "strength", "frequency", "duration", "instructions", "action")]
    with conn:
        updated = medicine_id is not None and conn.execute(
            "UPDATE reviews SET decision = ?, name = ?, strength = ?, frequency = ?, duration = ?, instructions = ?, "
            "action = ?, "
            "decided_at = ? WHERE medicine_id = ?",
            (decision, *row, _now(), medicine_id),
        ).rowcount
        if not updated:
            conn.execute(
                "INSERT INTO reviews (document_id, medicine_id, decision, name, strength, frequency, duration, "
                "instructions, action, decided_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (document_id, medicine_id, decision, *row, _now()),
            )


def set_basics(conn, document_id: int, count: int, document_date: str) -> None:
    with conn:
        conn.execute(
            "UPDATE documents SET medicine_count = ?, "
            "first_medicine_count = coalesce(first_medicine_count, ?), document_date = ? WHERE id = ?",
            (count, count, document_date, document_id),
        )


def recount(conn, document_id: int, count: int) -> None:
    with conn:
        conn.execute("UPDATE documents SET medicine_count = ? WHERE id = ?", (count, document_id))


def finish(conn, document_id: int) -> None:
    with conn:
        conn.execute("UPDATE documents SET finished_at = ? WHERE id = ?", (_now(), document_id))


def confirmed_medicines(conn):
    return conn.execute(
        "SELECT * FROM confirmed_medicines ORDER BY document_date DESC, document_id DESC, review_id"
    ).fetchall()
