"""Where ingested data goes.

Raw first: we store each matching release exactly as the API sent it, so a better parser
later can re-read old data without calling the API again.

Stores are defined by a Protocol (an interface): local disk now, Azure Blob Storage in M2,
same methods, so the pipeline doesn't care which one it gets.
"""

import json
import os
import re
import tempfile
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

# Release ids come from the API (untrusted) and become file names: allow only safe characters.
_SAFE_RELEASE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,99}$")


class InvalidReleaseIdError(ValueError):
    pass


class RawReleaseStore(Protocol):
    def save(self, release_id: str, raw: Mapping[str, Any]) -> None: ...


class WatermarkStore(Protocol):
    def read(self) -> datetime | None: ...

    def write(self, value: datetime) -> None: ...


def _atomic_write_text(path: Path, text: str) -> None:
    """Write to a temp file then rename, so a crash never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class LocalRawReleaseStore:
    """Saves each release to ``<base_dir>/releases/<release_id>.json``.

    Idempotent: saving the same release again overwrites it, so re-runs never duplicate.
    """

    def __init__(self, base_dir: Path) -> None:
        self.releases_dir = base_dir / "releases"

    def path_for(self, release_id: str) -> Path:
        if not _SAFE_RELEASE_ID.fullmatch(release_id):
            raise InvalidReleaseIdError(f"Unsafe release id: {release_id!r}")
        return self.releases_dir / f"{release_id}.json"

    def save(self, release_id: str, raw: Mapping[str, Any]) -> None:
        text = json.dumps(raw, ensure_ascii=False, indent=2) + "\n"
        _atomic_write_text(self.path_for(release_id), text)


class LocalWatermarkStore:
    """Remembers the end of the last successful ingestion window ("checked up to")."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def read(self) -> datetime | None:
        if not self.path.exists():
            return None
        data = json.loads(self.path.read_text(encoding="utf-8"))
        return datetime.fromisoformat(data["updated_to"])

    def write(self, value: datetime) -> None:
        if value.tzinfo is None:
            raise ValueError("watermark must be timezone-aware")
        _atomic_write_text(self.path, json.dumps({"updated_to": value.isoformat()}) + "\n")
