"""All SQL lives here, so that the database can change later. Spec: architecture.md"""

import json
import sqlite3
from datetime import date, datetime
from pathlib import Path

from medbot.extraction import ExtractionResult
from medbot.report import ReadRow
from medbot.validation import check_document, check_medicines

SCHEMA = Path(__file__).parents[2] / "schema" / "schema.sql"


def connect(data_dir: Path, person_name: str = "Parent") -> sqlite3.Connection:
    data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    conn = sqlite3.connect(data_dir / "medbot.db", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'people'").fetchone():
        conn.executescript("BEGIN;" + SCHEMA.read_text(encoding="utf-8") + "COMMIT;")
    if not conn.execute("SELECT 1 FROM people").fetchone():
        with conn:
            conn.execute("INSERT INTO people (name) VALUES (?)", (person_name,))
    return conn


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


def documents(conn):
    return conn.execute(
        "SELECT d.*, (SELECT status FROM extractions e WHERE e.document_id = d.id ORDER BY e.id DESC LIMIT 1) "
        "AS status FROM documents d ORDER BY d.id DESC"
    ).fetchall()


def document(conn, document_id: int):
    return conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone()


def find_document(conn, sha256: str):
    return conn.execute("SELECT * FROM documents WHERE sha256 = ?", (sha256,)).fetchone()


def add_document(conn, original_name: str, sha256: str, media_type: str, storage_key: str) -> int:
    with conn:
        return conn.execute(
            "INSERT INTO documents (person_id, original_name, sha256, media_type, storage_key, uploaded_at) "
            "VALUES ((SELECT min(id) FROM people), ?, ?, ?, ?, ?)",
            (original_name, sha256, media_type, storage_key, _now()),
        ).lastrowid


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
