import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tender_bid_agent.ingestion.storage import (
    InvalidDocumentNameError,
    LocalJsonStore,
    LocalWatermarkStore,
    local_stores,
)


def test_saves_document_as_json(tmp_path: Path) -> None:
    LocalJsonStore(tmp_path).save("117384-2026", {"tender": {"title": "Insurance"}})

    saved = json.loads((tmp_path / "117384-2026.json").read_text(encoding="utf-8"))
    assert saved["tender"]["title"] == "Insurance"


def test_saving_twice_overwrites_instead_of_duplicating(tmp_path: Path) -> None:
    store = LocalJsonStore(tmp_path)
    store.save("117384-2026", {"version": 1})
    store.save("117384-2026", {"version": 2})

    files = list(tmp_path.iterdir())
    assert [f.name for f in files] == ["117384-2026.json"]  # also: no temp files left behind
    assert json.loads(files[0].read_text(encoding="utf-8")) == {"version": 2}


@pytest.mark.parametrize("bad_name", ["../../etc/passwd", "..", "a/b", "a\\b", "", "x" * 101])
def test_rejects_unsafe_names(tmp_path: Path, bad_name: str) -> None:
    with pytest.raises(InvalidDocumentNameError):
        LocalJsonStore(tmp_path).save(bad_name, {})


def test_watermark_round_trip(tmp_path: Path) -> None:
    store = LocalWatermarkStore(tmp_path / "state" / "watermark.json")
    assert store.read() is None

    moment = datetime(2026, 12, 13, 11, 32, 23, tzinfo=UTC)
    store.write(moment)
    assert store.read() == moment


def test_watermark_rejects_naive_datetime(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        LocalWatermarkStore(tmp_path / "w.json").write(datetime(2026, 12, 13))


def test_local_stores_layout(tmp_path: Path) -> None:
    stores = local_stores(tmp_path)
    stores.releases.save("a-1", {})
    stores.quarantine.save("b-2", {})
    stores.watermarks.write(datetime(2026, 12, 13, tzinfo=UTC))

    assert (tmp_path / "raw" / "releases" / "a-1.json").exists()
    assert (tmp_path / "quarantine" / "b-2.json").exists()
    assert (tmp_path / "state" / "watermark.json").exists()
