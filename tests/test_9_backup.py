"""The encrypted backup, with a stand-in for hdiutil. Spec: specs/backup.md"""

import os
import shutil
import signal
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from medbot import cli, db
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


def recorded(data):
    return connect(data).execute("SELECT count(*) FROM backups").fetchone()[0]


def test_damage_that_keeps_the_size_is_found(data, target):
    tool = Hdiutil(lambda image: (image / "files" / "abc").write_bytes(b"a pagf"))
    with pytest.raises(BackupFailed, match="not the same"):
        make_backup(data, target, PASSWORD, run=tool, now=NOW)
    assert recorded(data) == 0


def test_an_extra_file_from_macos_is_no_difference(data, target):
    make_backup(data, target, PASSWORD, run=Hdiutil(lambda image: (image / ".extra").write_bytes(b"x")), now=NOW)
    assert recorded(data) == 1


def test_the_shortest_password_has_12_characters(data, target):
    with pytest.raises(BackupFailed, match="12"):
        make_backup(data, target, "x" * 11, run=Hdiutil(), now=NOW)
    make_backup(data, target, "x" * 12, run=Hdiutil(), now=NOW)


def test_the_data_folder_and_a_link_into_it_are_refused(data, target, tmp_path):
    (tmp_path / "link").symlink_to(data / "files")
    for folder in (data, tmp_path / "link"):
        tool = Hdiutil()
        with pytest.raises(BackupFailed, match="inside the data folder"):
            make_backup(data, folder, PASSWORD, run=tool, now=NOW)
        assert tool.calls == []


def test_a_folder_without_records_is_refused_and_stays_empty(target, tmp_path):
    (tmp_path / "wrong").mkdir()
    with pytest.raises(BackupFailed, match="MEDBOT_DATA_DIR"):
        make_backup(tmp_path / "wrong", target, PASSWORD, run=Hdiutil(), now=NOW)
    assert not list((tmp_path / "wrong").iterdir())


def test_only_the_database_and_the_files_are_copied(data, target):
    (data / "labels.csv").write_text("x")
    image = make_backup(data, target, PASSWORD, run=Hdiutil(), now=NOW)
    assert {p.name for p in image.iterdir()} == {"medbot.db", "files"}


def test_a_change_that_is_not_yet_in_the_main_file_is_copied(data, target):
    """A plain copy of medbot.db would miss it."""
    conn = connect(data)
    conn.execute("PRAGMA journal_mode = WAL")
    with conn:
        conn.execute("INSERT INTO people (name) VALUES ('Late Made Up')")
    image = make_backup(data, target, PASSWORD, run=Hdiutil(), now=NOW)
    conn.close()
    assert ("Late Made Up",) in sqlite3.connect(image / "medbot.db").execute("SELECT name FROM people").fetchall()


def test_the_commands_are_the_ones_in_the_spec(data, target):
    tool = Hdiutil()
    make_backup(data, target, PASSWORD, run=tool, now=NOW)
    (create, _), (attach, options), _ = tool.calls
    assert create[create.index("-volname") + 1] == "medbot"
    assert tool.staged.parent == data / "backups"
    assert {"-stdinpass", "-nobrowse"} <= set(attach)
    assert options["input"] == PASSWORD.encode()


def test_the_time_of_the_backup_is_recorded(data, target):
    make_backup(data, target, PASSWORD, run=Hdiutil(), now=NOW)
    assert db.last_backup(connect(data)) == "2026-12-26T16:30:00"


@pytest.mark.parametrize("fail", [None, "create", "attach", "detach", "copy"])
def test_the_work_and_mount_folders_are_always_deleted(data, target, fail):
    if fail == "copy":
        (data / "files" / "abc").chmod(0)
    try:
        make_backup(data, target, PASSWORD, run=Hdiutil(fail=fail), now=NOW)
    except (BackupFailed, OSError):
        assert fail
    assert not list((data / "backups").iterdir())


def test_an_old_work_folder_is_deleted_and_a_new_one_is_kept(data, target):
    for name, age in (("work-old", 25), ("work-new", 1)):
        (data / "backups" / name).mkdir(parents=True)
        (data / "backups" / name / "medbot.db").write_bytes(b"x")
        then = time.time() - age * 3600
        os.utime(data / "backups" / name, (then, then))
    make_backup(data, target, PASSWORD, run=Hdiutil(), now=NOW)
    assert [p.name for p in (data / "backups").iterdir()] == ["work-new"]


@pytest.mark.parametrize("lose", [lambda files: (files / "abc").unlink(), shutil.rmtree])
def test_a_missing_page_is_reported(data, target, lose):
    db.add_document(connect(data), 1, "scan-of-amy.jpg", "abc", "image/jpeg", "files/abc")
    lose(data / "files")
    tool = Hdiutil()
    with pytest.raises(BackupFailed, match="of 1 documents are missing") as error:
        make_backup(data, target, PASSWORD, run=tool, now=NOW)
    assert tool.calls == [] and "amy" not in str(error.value)


def test_detach_also_runs_after_a_failed_or_interrupted_attach(data, target):
    tool = Hdiutil(fail="attach")
    with pytest.raises(BackupFailed, match="opened"):
        make_backup(data, target, PASSWORD, run=tool, now=NOW)
    assert tool.calls[-1][0][1] == "detach"

    def interrupted(args, **options):
        calls.append(args[1])
        if args[1] == "attach":
            raise KeyboardInterrupt
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    calls = []
    with pytest.raises(KeyboardInterrupt):
        make_backup(data, target, PASSWORD, run=interrupted, now=NOW.replace(minute=31))
    assert calls == ["create", "attach", "detach"]


def test_a_failed_detach_is_forced(data, target):
    tool = Hdiutil(fail="detach")

    def run(args, **options):
        tool.fail = None if "-force" in args else "detach"
        return tool(args, **options)

    make_backup(data, target, PASSWORD, run=run, now=NOW)
    assert "-force" in tool.calls[-1][0] and recorded(data) == 1


def test_a_backup_that_stays_open_is_not_recorded(data, target):
    with pytest.raises(BackupFailed, match="Restart the laptop"):
        make_backup(data, target, PASSWORD, run=Hdiutil(fail="detach"), now=NOW)
    assert recorded(data) == 0


@pytest.fixture
def command(data, target, monkeypatch, capsys):
    """Runs medbot backup with these answers. Gives what was asked, all that was printed, and the exit message."""
    before = {number: signal.getsignal(number) for number in (signal.SIGHUP, signal.SIGTERM)}

    def start(*answers, tool=make_backup, **options):
        left, asked = list(answers), []

        def hidden(prompt):
            asked.append(prompt)
            return left.pop(0)

        monkeypatch.setenv("MEDBOT_DATA_DIR", str(data))
        monkeypatch.setattr(sys, "argv", ["medbot", "backup", "--to", str(target)])
        monkeypatch.setattr(cli, "getpass", hidden)
        monkeypatch.setattr(cli, "make_backup", tool)
        code = None
        try:
            cli.main()
        except SystemExit as stopped:
            code = stopped.code
        return asked, "".join(capsys.readouterr()) + str(code), code

    yield start
    for number, handler in before.items():
        signal.signal(number, handler)


def test_the_command_asks_twice_and_prints_the_name(command, data, target):
    used = []

    def tool(*args):
        used.append(args)
        return make_backup(*args, run=Hdiutil(), now=NOW)

    asked, printed, code = command(PASSWORD, PASSWORD, tool=tool)
    assert len(asked) == 2 and code is None
    assert used == [(data, target, PASSWORD)]
    assert "medbot-2026-12-26-1630.dmg" in printed and PASSWORD not in printed


def test_two_different_passwords_make_no_backup(command):
    _, printed, code = command(PASSWORD, "another made up one", tool=lambda *args: pytest.fail("it was called"))
    assert "not the same" in code and "again" in code
    assert PASSWORD not in printed and "another made up one" not in printed


@pytest.mark.parametrize("error, next_step", [
    (BackupFailed("Do this next."), "Do this next."),
    (db.DatabaseTooNew("Update the app."), "Update the app."),
    (db.MigrationFailed("Change 003 was undone."), "Add no records"),
    (sqlite3.DatabaseError("malformed"), "run the command again"),
    (OSError("disk full"), "run the command again"),
])
def test_an_error_is_a_message_with_a_next_step(command, error, next_step):
    def tool(*args):
        raise error

    _, printed, code = command(PASSWORD, PASSWORD, tool=tool)
    assert str(error) in code and next_step in code
    assert PASSWORD not in printed


@pytest.mark.parametrize("fail", ["create", "attach", "detach"])
def test_the_password_is_not_in_a_failure_message(command, fail):
    _, printed, code = command(
        PASSWORD, PASSWORD, tool=lambda *args: make_backup(*args, run=Hdiutil(fail=fail), now=NOW))
    assert code and PASSWORD not in printed


@pytest.mark.parametrize("number", [signal.SIGHUP, signal.SIGTERM])
def test_closing_the_window_still_deletes_the_work_folder(command, data, number):
    def run(args, **options):
        assert callable(signal.getsignal(number))  # otherwise the signal would end the test run
        assert list((data / "backups").glob("work-*"))
        signal.raise_signal(number)

    _, _, code = command(PASSWORD, PASSWORD, tool=lambda *args: make_backup(*args, run=run, now=NOW))
    assert code == 128 + number
    assert not list((data / "backups").iterdir())
