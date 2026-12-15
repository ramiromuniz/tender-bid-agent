"""Where ingestion data goes: saved tenders, quarantined notices, and the watermark.

Every store saves JSON documents by name. The local versions write to disk; the Azure
versions (blob_storage.py) write to Blob Storage. The pipeline only sees the Protocols,
so it works with either.
"""

import json
import os
import re
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

# Names come from the API (untrusted) and become file/blob names: allow only safe characters.
_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,99}$")


class InvalidDocumentNameError(ValueError):
    pass


def validate_document_name(name: str) -> str:
    if not _SAFE_NAME.fullmatch(name):
        raise InvalidDocumentNameError(f"Unsafe document name: {name!r}")
    return name


def to_json_text(document: Mapping[str, Any]) -> str:
    return json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def dump_watermark(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("watermark must be timezone-aware")
    return json.dumps({"updated_to": value.isoformat()}) + "\n"


def parse_watermark(text: str | bytes) -> datetime:
    return datetime.fromisoformat(json.loads(text)["updated_to"])


class JsonDocumentStore(Protocol):
    def save(self, name: str, document: Mapping[str, Any]) -> None: ...


class WatermarkStore(Protocol):
    def read(self) -> datetime | None: ...

    def write(self, value: datetime) -> None: ...


@dataclass(frozen=True)
class IngestionStores:
    releases: JsonDocumentStore  # insurance tenders, raw JSON
    quarantine: JsonDocumentStore  # notices that failed validation, kept for inspection
    watermarks: WatermarkStore  # "checked up to" time


# ---------------------------------------------------------------- local disk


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


class LocalJsonStore:
    """Saves ``<folder>/<name>.json``. Saving the same name again overwrites (idempotent)."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def path_for(self, name: str) -> Path:
        return self.folder / f"{validate_document_name(name)}.json"

    def save(self, name: str, document: Mapping[str, Any]) -> None:
        _atomic_write_text(self.path_for(name), to_json_text(document))


class LocalWatermarkStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def read(self) -> datetime | None:
        if not self.path.exists():
            return None
        return parse_watermark(self.path.read_text(encoding="utf-8"))

    def write(self, value: datetime) -> None:
        _atomic_write_text(self.path, dump_watermark(value))


def local_stores(data_dir: Path) -> IngestionStores:
    return IngestionStores(
        releases=LocalJsonStore(data_dir / "raw" / "releases"),
        quarantine=LocalJsonStore(data_dir / "quarantine"),
        watermarks=LocalWatermarkStore(data_dir / "state" / "watermark.json"),
    )
