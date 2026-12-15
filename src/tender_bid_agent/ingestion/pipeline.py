"""Ingestion pipeline: fetch -> validate -> keep insurance tenders -> save raw -> advance watermark.

Notices that fail validation are quarantined (saved separately with the reason), not dropped.

A plain workflow, not an agent: every step is known in advance.
"""

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from pydantic import ValidationError

from tender_bid_agent.ingestion.client import FindATenderClient
from tender_bid_agent.ingestion.filters import is_insurance_release
from tender_bid_agent.ingestion.models import Release
from tender_bid_agent.ingestion.storage import (
    IngestionStores,
    InvalidDocumentNameError,
    validate_document_name,
)

logger = logging.getLogger(__name__)

DEFAULT_LOOKBACK = timedelta(days=7)
# Re-read a little of the previous window to catch late-indexed notices.
# Safe because saves are idempotent (same id -> same file).
WINDOW_OVERLAP = timedelta(minutes=5)


@dataclass(frozen=True)
class IngestionResult:
    updated_from: datetime
    updated_to: datetime
    pages: int = 0
    releases_seen: int = 0
    saved_ids: tuple[str, ...] = field(default_factory=tuple)
    quarantined_ids: tuple[str, ...] = field(default_factory=tuple)

    @property
    def insurance_saved(self) -> int:
        return len(self.saved_ids)

    @property
    def quarantined(self) -> int:
        return len(self.quarantined_ids)


def quarantine_name(raw: Any) -> str:
    """The release id if it is a safe name, otherwise a hash of the content."""
    release_id = raw.get("id") if isinstance(raw, dict) else None
    if isinstance(release_id, str):
        try:
            return validate_document_name(release_id)
        except InvalidDocumentNameError:
            pass
    digest = hashlib.sha256(json.dumps(raw, sort_keys=True, default=str).encode()).hexdigest()
    return f"sha256-{digest[:16]}"


def ingest_window(
    client: FindATenderClient,
    stores: IngestionStores,
    *,
    updated_from: datetime,
    updated_to: datetime,
) -> IngestionResult:
    pages = seen = 0
    saved: list[str] = []
    quarantined: list[str] = []

    def quarantine(raw: Any, reason: str, detail: Any) -> None:
        name = quarantine_name(raw)
        stores.quarantine.save(name, {"reason": reason, "detail": detail, "release": raw})
        quarantined.append(name)
        logger.warning("Quarantined release %s: %s", name, reason)

    for page in client.iter_release_pages(updated_from=updated_from, updated_to=updated_to):
        pages += 1
        for raw in page.get("releases", []):
            seen += 1
            try:
                release = Release.model_validate(raw)
            except ValidationError as exc:
                errors = exc.errors(include_url=False, include_context=False, include_input=False)
                quarantine(raw, "validation_failed", errors)
                continue

            if not is_insurance_release(release):
                continue

            try:
                stores.releases.save(release.id, raw)
            except InvalidDocumentNameError as exc:
                quarantine(raw, "unsafe_id", str(exc))
                continue
            saved.append(release.id)

    result = IngestionResult(
        updated_from=updated_from,
        updated_to=updated_to,
        pages=pages,
        releases_seen=seen,
        saved_ids=tuple(saved),
        quarantined_ids=tuple(quarantined),
    )
    logger.info(
        "Ingested %s..%s: %d pages, %d releases, %d insurance saved, %d quarantined",
        updated_from.isoformat(),
        updated_to.isoformat(),
        result.pages,
        result.releases_seen,
        result.insurance_saved,
        result.quarantined,
    )
    return result


def run_incremental(
    client: FindATenderClient,
    stores: IngestionStores,
    *,
    now: datetime,
    since: datetime | None = None,
    default_lookback: timedelta = DEFAULT_LOOKBACK,
) -> IngestionResult:
    """Ingest everything updated since the last successful run (or ``since`` if given).

    The watermark only moves after the whole window succeeds: if anything raises, the next
    run repeats the window (at-least-once), and idempotent saves make repeats harmless.
    """
    if since is not None:
        updated_from = since
    else:
        last = stores.watermarks.read()
        updated_from = last - WINDOW_OVERLAP if last is not None else now - default_lookback

    result = ingest_window(client, stores, updated_from=updated_from, updated_to=now)

    # Only move forward: a slow run finishing after a newer one must not pull it back.
    latest = stores.watermarks.read()
    if latest is None or now > latest:
        stores.watermarks.write(now)
    else:
        logger.info("Watermark already at %s; not moving it back to %s", latest, now)
    return result
