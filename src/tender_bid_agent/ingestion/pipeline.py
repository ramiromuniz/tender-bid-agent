"""Ingestion pipeline: fetch -> validate -> keep insurance tenders -> save raw -> advance watermark.

A plain workflow, not an agent: every step is known in advance.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from pydantic import ValidationError

from tender_bid_agent.ingestion.client import FindATenderClient
from tender_bid_agent.ingestion.filters import is_insurance_release
from tender_bid_agent.ingestion.models import Release
from tender_bid_agent.ingestion.storage import (
    InvalidReleaseIdError,
    RawReleaseStore,
    WatermarkStore,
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
    invalid: int = 0
    saved_ids: tuple[str, ...] = field(default_factory=tuple)

    @property
    def insurance_saved(self) -> int:
        return len(self.saved_ids)


def ingest_window(
    client: FindATenderClient,
    store: RawReleaseStore,
    *,
    updated_from: datetime,
    updated_to: datetime,
) -> IngestionResult:
    pages = seen = invalid = 0
    saved: list[str] = []

    for page in client.iter_release_pages(updated_from=updated_from, updated_to=updated_to):
        pages += 1
        for raw in page.get("releases", []):
            seen += 1
            try:
                release = Release.model_validate(raw)
            except ValidationError as exc:
                # One malformed notice must not stop the whole run. Count it and move on.
                invalid += 1
                logger.warning(
                    "Skipping invalid release %r: %s errors",
                    raw.get("id") if isinstance(raw, dict) else None,
                    exc.error_count(),
                )
                continue

            if not is_insurance_release(release):
                continue

            try:
                store.save(release.id, raw)
            except InvalidReleaseIdError:
                invalid += 1
                logger.warning("Skipping release with unsafe id %r", release.id)
                continue
            saved.append(release.id)

    result = IngestionResult(
        updated_from=updated_from,
        updated_to=updated_to,
        pages=pages,
        releases_seen=seen,
        invalid=invalid,
        saved_ids=tuple(saved),
    )
    logger.info(
        "Ingested %s..%s: %d pages, %d releases, %d insurance saved, %d invalid",
        updated_from.isoformat(),
        updated_to.isoformat(),
        result.pages,
        result.releases_seen,
        result.insurance_saved,
        result.invalid,
    )
    return result


def run_incremental(
    client: FindATenderClient,
    store: RawReleaseStore,
    watermarks: WatermarkStore,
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
        last = watermarks.read()
        updated_from = last - WINDOW_OVERLAP if last is not None else now - default_lookback

    result = ingest_window(client, store, updated_from=updated_from, updated_to=now)
    watermarks.write(now)
    return result
