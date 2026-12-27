"""An encrypted backup that was opened and compared. Spec: specs/backup.md"""

import subprocess
from datetime import datetime
from pathlib import Path


class BackupFailed(Exception):
    """The message is shown to the person. It must say what to do next."""


def make_backup(data_dir: Path, target_dir: Path, password: str, run=subprocess.run, now: datetime | None = None) -> Path:
    raise NotImplementedError
