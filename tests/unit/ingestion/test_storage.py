import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tender_bid_agent.ingestion.storage import (
    InvalidReleaseIdError,
    LocalRawReleaseStore,
    LocalWatermarkStore,
)


def test_saves_raw_release_as_json(tmp_path: Path) -> None:
    store = LocalRawReleaseStore(tmp_path)
    store.save("117384-2026", {"id": "117384-2026", "tender": {"title": "Insurance"}})

    saved = json.loads((tmp_path / "releases" / "117384-2026.json").read_text(encoding="utf-8"))
    assert saved["tender"]["title"] == "Insurance"


def test_saving_twice_overwrites_instead_of_duplicating(tmp_path: Path) -> None:
    store = LocalRawReleaseStore(tmp_path)
    store.save("117384-2026", {"version": 1})
    store.save("117384-2026", {"version": 2})

    files = list((tmp_path / "releases").iterdir())
    assert [f.name for f in files] == ["117384-2026.json"]  # also: no temp files left behind
    assert json.loads(files[0].read_text(encoding="utf-8")) == {"version": 2}


@pytest.mark.parametrize("bad_id", ["../../etc/passwd", "..", "a/b", "a\\b", "", "x" * 101])
def test_rejects_unsafe_release_ids(tmp_path: Path, bad_id: str) -> None:
    with pytest.raises(InvalidReleaseIdError):
        LocalRawReleaseStore(tmp_path).save(bad_id, {})


def test_watermark_round_trip(tmp_path: Path) -> None:
    store = LocalWatermarkStore(tmp_path / "state" / "watermark.json")
    assert store.read() is None

    moment = datetime(2026, 12, 13, 11, 32, 23, tzinfo=UTC)
    store.write(moment)
    assert store.read() == moment


def test_watermark_rejects_naive_datetime(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        LocalWatermarkStore(tmp_path / "w.json").write(datetime(2026, 12, 13))
