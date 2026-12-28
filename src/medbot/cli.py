"""medbot serve | medbot report | medbot backup. Spec: architecture.md"""

import argparse
import sys
from getpass import getpass
from pathlib import Path

import uvicorn

from medbot.app import create_app
from medbot.backup import BackupFailed, make_backup
from medbot.config import Settings
from medbot.db import DatabaseTooNew, MigrationFailed, connect, read_rows
from medbot.report import build_report, format_report, load_labels


def _report(settings: Settings, labels_path: Path, only: str | None) -> str:
    labels = load_labels(labels_path.expanduser())
    if only:
        handwritten = {row.document for row in labels if row.handwritten}
        labels = [row for row in labels if (row.document in handwritten) == (only == "handwritten")]
    conn = connect(settings.data_dir, settings.person_name)
    try:
        reads, documents_read = read_rows(conn)
    finally:
        conn.close()
    return format_report(build_report(labels, reads, documents_read))


def _backup(settings: Settings, target_dir: Path) -> str:
    print("Nobody can open the backup without this password. Write it on paper.")
    password = getpass("Password for the backup: ")
    if getpass("The same password again: ") != password:
        raise BackupFailed("The two passwords are not the same. Run the command again.")
    return f"Backup made and checked: {make_backup(settings.data_dir, target_dir.expanduser(), password)}"


def main() -> None:
    parser = argparse.ArgumentParser(prog="medbot")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="start the review app on this laptop")
    report = commands.add_parser("report", help="compare the readings with your labels")
    report.add_argument("--labels", type=Path, required=True)
    report.add_argument("--only", choices=("handwritten", "printed"))
    backup = commands.add_parser("backup", help="make an encrypted copy of all records")
    backup.add_argument("--to", type=Path, required=True, help="a folder on a USB stick")
    args = parser.parse_args()

    settings = Settings.from_env()
    if args.command == "serve":
        uvicorn.run(create_app(settings), host=settings.host, port=settings.port)
        return
    if args.command == "backup":
        try:
            print(_backup(settings, args.to))
        except (BackupFailed, DatabaseTooNew, MigrationFailed) as error:
            sys.exit(str(error))
        except OSError as error:
            sys.exit(f"The backup was not made: {error}. Solve this and run the command again.")
        return
    try:
        print(_report(settings, args.labels, args.only))
    except (OSError, ValueError) as error:
        sys.exit(str(error))
