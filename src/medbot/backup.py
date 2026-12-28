"""An encrypted backup that was opened and compared. Spec: specs/backup.md"""

import hashlib
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from medbot import db

MIN_PASSWORD = 12
ONE_DAY = 24 * 60 * 60


class BackupFailed(Exception):
    """The message is shown to the person. It must say what to do next."""


def make_backup(data_dir: Path, target_dir: Path, password: str, run=subprocess.run, now: datetime | None = None) -> Path:
    now = now or datetime.now()
    image = target_dir / f"medbot-{now:%Y-%m-%d-%H%M}.dmg"
    _refuse_unsafe(data_dir, target_dir, password, image)
    folder = data_dir / "backups"
    folder.mkdir(exist_ok=True, mode=0o700)
    _delete_old_work(folder)
    conn = db.connect(data_dir)
    try:
        # The work folder is deleted first, so a mount that is stuck cannot keep the unencrypted copy alive.
        with (
            TemporaryDirectory(prefix="mount-", dir=folder, ignore_cleanup_errors=True) as mount,
            TemporaryDirectory(prefix="work-", dir=folder) as work,
        ):
            # Database first: the app writes a page before its row, so every page in this copy has its file.
            db.copy_database(conn, Path(work) / "medbot.db")
            pages = [document["storage_key"] for document in db.documents(conn)]
            if (data_dir / "files").exists():
                shutil.copytree(data_dir / "files", Path(work) / "files")
            if missing := sum(not (Path(work) / page).is_file() for page in pages):
                raise BackupFailed(f"No backup was made. The original files of {missing} documents are missing from "
                                   f"{data_dir / 'files'}. Copy them back from an older backup and try again.")
            _write_and_compare(run, Path(work), Path(mount), image, password.encode())
        db.add_backup(conn, now.isoformat(timespec="seconds"), image.name)
    finally:
        conn.close()
    return image


def _refuse_unsafe(data_dir: Path, target_dir: Path, password: str, image: Path) -> None:
    if len(password) < MIN_PASSWORD:
        raise BackupFailed(f"The password is too short. Use at least {MIN_PASSWORD} characters.")
    if not (data_dir / "medbot.db").is_file():
        # Otherwise connect would make an empty database, and an empty backup would look like a good one
        raise BackupFailed(f"There are no records in {data_dir}. Check MEDBOT_DATA_DIR.")
    if not target_dir.is_dir():
        raise BackupFailed(f"The folder {target_dir} does not exist. Connect the USB stick and check its name.")
    target = target_dir.resolve()
    if any(parent.samefile(data_dir) for parent in (target, *target.parents)):
        raise BackupFailed("The backup cannot be inside the data folder. Choose a folder on a USB stick.")
    if image.exists():
        raise BackupFailed(f"{image} already exists. Wait one minute and run the command again.")


def _delete_old_work(folder: Path) -> None:
    """A power cut can leave an unencrypted copy. A newer one may belong to a backup that is running now."""
    for work in folder.glob("work-*"):
        if work.stat().st_mtime < time.time() - ONE_DAY:
            shutil.rmtree(work)


def _write_and_compare(run, work: Path, mount: Path, image: Path, password: bytes) -> None:
    def hdiutil(*args, **options):
        return run(["hdiutil", *map(str, args)], capture_output=True, **options)

    delete = f"Do not use {image}. Delete it if it is there, then make a new backup."
    created = hdiutil("create", "-encryption", "AES-256", "-stdinpass", "-volname", "medbot",
                      "-srcfolder", work, image, input=password)
    if created.returncode:
        raise BackupFailed(f"The backup could not be written: {_reason(created)}. "
                           f"Check that there is enough free space. {delete}")
    try:
        attached = hdiutil("attach", "-stdinpass", "-readonly", "-nobrowse", "-mountpoint", mount, image, input=password)
        same = attached.returncode == 0 and _same_files(work, mount)
    finally:  # also after a failed or interrupted attach, which can leave the image open
        detached = hdiutil("detach", mount)
        if detached.returncode:
            detached = hdiutil("detach", "-force", mount)
    if attached.returncode:
        raise BackupFailed(f"The backup could not be opened again: {_reason(attached)}. {delete}")
    if not same:
        raise BackupFailed(f"The backup is not the same as the records. {delete}")
    if detached.returncode:
        raise BackupFailed(f"The backup is good but could not be closed: {_reason(detached)}. "
                           "It is not recorded. Restart the laptop and make a new backup.")


def _reason(result) -> str:
    return result.stderr.decode(errors="replace").strip().rstrip(".") or "no reason given"


def _same_files(work: Path, mount: Path) -> bool:
    """Extra files in the image are ignored: macOS can add its own."""
    try:
        return all(
            _sha256(path) == _sha256(mount / path.relative_to(work)) for path in work.rglob("*") if path.is_file()
        )
    except OSError:
        return False


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()
