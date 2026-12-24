"""All SQL lives here, so that the database can change later. Spec: architecture.md"""

import sqlite3
from pathlib import Path

from medbot.report import ReadRow


def connect(data_dir: Path, person_name: str = "Parent") -> sqlite3.Connection:
    raise NotImplementedError


def read_rows(conn: sqlite3.Connection) -> tuple[list[ReadRow], set[str]]:
    raise NotImplementedError
