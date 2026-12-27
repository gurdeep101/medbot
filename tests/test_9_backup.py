"""The encrypted backup, with a stand-in for hdiutil. Spec: specs/backup.md"""

import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from medbot.backup import BackupFailed, make_backup
from medbot.db import connect

NOW = datetime(2026, 12, 26, 16, 30)
PASSWORD = "made up words for a test"


class Hdiutil:
    """create copies the folder to a folder named like the image. attach copies it to the mount point."""

    def __init__(self, damage=None, fail=None):
        self.calls, self.damage, self.fail = [], damage, fail

    def __call__(self, args, **options):
        self.calls.append((list(map(str, args)), options))
        args, verb = list(map(str, args)), args[1]
        if self.fail == verb:
            return SimpleNamespace(returncode=1, stdout=b"", stderr=b"no")
        if verb == "create":
            self.staged = Path(args[args.index("-srcfolder") + 1])
            shutil.copytree(self.staged, args[-1])
            if self.damage:
                self.damage(Path(args[-1]))
        elif verb == "attach":
            mount = Path(args[args.index("-mountpoint") + 1])
            image = next(a for a in args if a.endswith(".dmg"))
            shutil.copytree(image, mount, dirs_exist_ok=True)
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")


@pytest.fixture
def data(tmp_path):
    folder = tmp_path / "data"
    connect(folder, "Made Up").close()
    (folder / "files").mkdir()
    (folder / "files" / "abc").write_bytes(b"a page")
    (folder / "medbot.env").write_text("ANTHROPIC_API_KEY=secret")
    return folder


@pytest.fixture
def target(tmp_path):
    (tmp_path / "stick").mkdir()
    return tmp_path / "stick"


def test_backup_holds_the_database_and_the_files_but_not_the_key(data, target):
    image = make_backup(data, target, PASSWORD, run=Hdiutil(), now=NOW)
    assert image == target / "medbot-2026-12-26-1630.dmg"
    assert (image / "files" / "abc").read_bytes() == b"a page"
    assert sqlite3.connect(image / "medbot.db").execute("SELECT name FROM people").fetchone()[0] == "Made Up"
    assert not list(image.rglob("*.env"))


def test_it_is_encrypted_and_the_password_is_never_an_argument(data, target):
    tool = Hdiutil()
    make_backup(data, target, PASSWORD, run=tool, now=NOW)
    create, options = tool.calls[0]
    assert create[:2] == ["hdiutil", "create"]
    assert create[create.index("-encryption") + 1] == "AES-256" and "-stdinpass" in create
    assert options["input"] == PASSWORD.encode()
    assert all(PASSWORD not in part for args, _ in tool.calls for part in args)


def test_it_is_opened_and_compared_before_it_counts(data, target):
    tool = Hdiutil()
    make_backup(data, target, PASSWORD, run=tool, now=NOW)
    assert [args[1] for args, _ in tool.calls] == ["create", "attach", "detach"]
    assert "-readonly" in tool.calls[1][0]
    assert connect(data).execute("SELECT made_at, file_name FROM backups").fetchall()[0]["file_name"] == "medbot-2026-12-26-1630.dmg"


@pytest.mark.parametrize("damage", [
    lambda image: (image / "files" / "abc").write_bytes(b"other"),
    lambda image: (image / "files" / "abc").unlink(),
    lambda image: (image / "medbot.db").write_bytes(b"not a database"),
])
def test_a_bad_copy_is_reported_and_not_recorded(data, target, damage):
    tool = Hdiutil(damage)
    with pytest.raises(BackupFailed):
        make_backup(data, target, PASSWORD, run=tool, now=NOW)
    assert tool.calls[-1][0][1] == "detach"
    assert connect(data).execute("SELECT count(*) FROM backups").fetchone()[0] == 0


@pytest.mark.parametrize("verb", ["create", "attach"])
def test_a_failed_command_is_reported(data, target, verb):
    with pytest.raises(BackupFailed):
        make_backup(data, target, PASSWORD, run=Hdiutil(fail=verb), now=NOW)
    assert connect(data).execute("SELECT count(*) FROM backups").fetchone()[0] == 0


@pytest.mark.parametrize("damage", [None, lambda image: (image / "files" / "abc").unlink()])
def test_no_unencrypted_copy_is_left_behind(data, target, damage):
    tool = Hdiutil(damage)
    try:
        make_backup(data, target, PASSWORD, run=tool, now=NOW)
    except BackupFailed:
        pass
    assert not tool.staged.exists()
    assert data in tool.staged.parents
    assert {p.name for p in target.iterdir()} <= {"medbot-2026-12-26-1630.dmg"}


def test_unsafe_choices_are_refused(data, target):
    with pytest.raises(BackupFailed, match="12"):
        make_backup(data, target, "short", run=Hdiutil(), now=NOW)
    with pytest.raises(BackupFailed):
        make_backup(data, data / "files", PASSWORD, run=Hdiutil(), now=NOW)
    with pytest.raises(BackupFailed):
        make_backup(data, target / "missing", PASSWORD, run=Hdiutil(), now=NOW)


def test_an_existing_backup_is_never_replaced(data, target):
    make_backup(data, target, PASSWORD, run=Hdiutil(), now=NOW)
    with pytest.raises(BackupFailed):
        make_backup(data, target, PASSWORD, run=Hdiutil(), now=NOW)
