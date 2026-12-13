import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from tender_bid_agent.ingestion.__main__ import main
from tender_bid_agent.ingestion.client import DEFAULT_BASE_URL, FindATenderClient
from tender_bid_agent.ingestion.pipeline import (
    DEFAULT_LOOKBACK,
    WINDOW_OVERLAP,
    ingest_window,
    quarantine_name,
    run_incremental,
)
from tender_bid_agent.ingestion.storage import local_stores

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)


class FakeApi:
    """Serves the two recorded pages and remembers every request."""

    def __init__(self, page_1: dict[str, Any], page_2: dict[str, Any]) -> None:
        self.pages = (page_1, page_2)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        page = self.pages[1] if "cursor" in request.url.params else self.pages[0]
        return httpx.Response(200, content=json.dumps(page).encode())

    def http(self) -> httpx.Client:
        return httpx.Client(base_url=DEFAULT_BASE_URL, transport=httpx.MockTransport(self))

    def client(self) -> FindATenderClient:
        return FindATenderClient(self.http(), sleep=lambda _: None)


@pytest.fixture
def api(page_1: dict[str, Any], page_2: dict[str, Any]) -> FakeApi:
    return FakeApi(page_1, page_2)


def test_saves_only_insurance_releases(api: FakeApi, tmp_path: Path) -> None:
    result = ingest_window(
        api.client(), local_stores(tmp_path), updated_from=NOW - timedelta(days=1), updated_to=NOW
    )

    assert (result.pages, result.releases_seen, result.quarantined) == (2, 5, 0)
    assert result.saved_ids == ("117384-2026", "116030-2026")
    assert sorted(p.name for p in (tmp_path / "raw" / "releases").iterdir()) == [
        "116030-2026.json",
        "117384-2026.json",
    ]


def test_invalid_release_is_quarantined_not_dropped(
    page_1: dict[str, Any], page_2: dict[str, Any], tmp_path: Path
) -> None:
    broken = {
        "id": "999999-2026",
        "tender": {"id": "t1", "title": "Fleet insurance"},
    }  # no ocid/date
    api = FakeApi({**page_1, "releases": [broken, *page_1["releases"]]}, page_2)

    result = ingest_window(
        api.client(), local_stores(tmp_path), updated_from=NOW - timedelta(days=1), updated_to=NOW
    )

    assert result.quarantined_ids == ("999999-2026",)
    assert result.insurance_saved == 2  # the run carried on
    saved = json.loads((tmp_path / "quarantine" / "999999-2026.json").read_text(encoding="utf-8"))
    assert saved["reason"] == "validation_failed"
    assert {tuple(e["loc"]) for e in saved["detail"]} == {("ocid",), ("date",)}
    assert saved["release"] == broken  # the original, so it can be re-processed later


def test_quarantine_name_falls_back_to_hash_for_unsafe_ids() -> None:
    assert quarantine_name({"id": "117384-2026"}) == "117384-2026"
    assert quarantine_name({"id": "../../evil"}).startswith("sha256-")
    assert quarantine_name("not even an object").startswith("sha256-")


def test_first_run_uses_lookback_and_sets_watermark(api: FakeApi, tmp_path: Path) -> None:
    stores = local_stores(tmp_path)

    result = run_incremental(api.client(), stores, now=NOW)

    assert result.updated_from == NOW - DEFAULT_LOOKBACK
    assert stores.watermarks.read() == NOW


def test_next_run_starts_from_watermark_minus_overlap(api: FakeApi, tmp_path: Path) -> None:
    stores = local_stores(tmp_path)
    stores.watermarks.write(NOW - timedelta(hours=24))

    result = run_incremental(api.client(), stores, now=NOW)

    assert result.updated_from == NOW - timedelta(hours=24) - WINDOW_OVERLAP
    assert api.requests[0].url.params["updatedFrom"] == "2026-12-12T11:55:00"


def test_watermark_never_moves_backwards(api: FakeApi, tmp_path: Path) -> None:
    stores = local_stores(tmp_path)
    newer = NOW + timedelta(hours=1)  # a later run already finished
    stores.watermarks.write(newer)

    run_incremental(api.client(), stores, now=NOW, since=NOW - timedelta(hours=2))

    assert stores.watermarks.read() == newer


def test_watermark_not_advanced_when_run_fails(tmp_path: Path) -> None:
    previous = NOW - timedelta(hours=24)
    stores = local_stores(tmp_path)
    stores.watermarks.write(previous)
    http = httpx.Client(
        base_url=DEFAULT_BASE_URL, transport=httpx.MockTransport(lambda _: httpx.Response(500))
    )

    with pytest.raises(Exception, match="HTTP 500"):
        run_incremental(FindATenderClient(http, sleep=lambda _: None), stores, now=NOW)
    assert stores.watermarks.read() == previous  # next run will retry the same window


def test_cli_end_to_end(api: FakeApi, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(
        ["--data-dir", str(tmp_path), "--since", "2026-12-01T00:00:00"], http=api.http()
    )

    assert exit_code == 0
    assert (tmp_path / "raw" / "releases" / "117384-2026.json").exists()
    assert (tmp_path / "state" / "watermark.json").exists()
    assert "2 insurance tenders saved, 0 quarantined" in capsys.readouterr().out
