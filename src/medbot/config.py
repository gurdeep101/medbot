"""Settings. Complete. Everything that hosting would change later is read here."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    model: str = "claude-opus-5-6"
    effort: str = "medium"
    person_name: str = "Parent"
    host: str = "127.0.0.1"
    port: int = 8000

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            data_dir=Path(os.environ.get("MEDBOT_DATA_DIR", "~/medbot-data")).expanduser(),
            model=os.environ.get("MEDBOT_MODEL", cls.model),
            effort=os.environ.get("MEDBOT_EFFORT", cls.effort),
            person_name=os.environ.get("MEDBOT_PERSON", cls.person_name),
        )
