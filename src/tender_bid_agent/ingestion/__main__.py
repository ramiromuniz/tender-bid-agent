"""Command line: ``uv run python -m tender_bid_agent.ingestion [--since ...] [--data-dir ...]``."""

import argparse
import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import httpx

from tender_bid_agent.ingestion.client import FindATenderClient, build_http_client
from tender_bid_agent.ingestion.pipeline import run_incremental
from tender_bid_agent.ingestion.storage import LocalRawReleaseStore, LocalWatermarkStore


def _aware_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)


def main(argv: Sequence[str] | None = None, http: httpx.Client | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch new insurance tenders from Find a Tender.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="default: ./data")
    parser.add_argument(
        "--since",
        type=_aware_datetime,
        help="ISO date/time to start from (UTC if no offset); overrides the saved watermark",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

    data_dir: Path = args.data_dir
    with http or build_http_client() as http_client:
        result = run_incremental(
            FindATenderClient(http_client),
            LocalRawReleaseStore(data_dir / "raw"),
            LocalWatermarkStore(data_dir / "state" / "watermark.json"),
            now=datetime.now(UTC),
            since=args.since,
        )

    saved = ", ".join(result.saved_ids) or "none"
    print(
        f"{result.releases_seen} notices checked, "
        f"{result.insurance_saved} insurance tenders saved, "
        f"{result.invalid} invalid. Saved: {saved}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
