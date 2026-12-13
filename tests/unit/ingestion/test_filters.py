from typing import Any

import pytest

from tender_bid_agent.ingestion.filters import is_insurance_cpv, is_insurance_release
from tender_bid_agent.ingestion.models import Release


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("66510000", True),  # insurance services
        ("66514110", True),  # motor vehicle insurance
        ("66516000", True),  # liability insurance
        ("66510000-8", True),  # with check digit
        ("66000000", True),  # generic parent: financial AND insurance
        ("66110000", False),  # banking
        ("66171000", False),  # financial consultancy
        ("66520000", False),  # pension services
        ("66600000", False),  # treasury
        ("45331100", False),  # construction
        ("", False),
    ],
)
def test_is_insurance_cpv(code: str, expected: bool) -> None:
    assert is_insurance_cpv(code) is expected


def _all_releases(*pages: dict[str, Any]) -> dict[str, Release]:
    return {raw["id"]: Release.model_validate(raw) for page in pages for raw in page["releases"]}


def test_filter_on_recorded_notices(page_1: dict[str, Any], page_2: dict[str, Any]) -> None:
    releases = _all_releases(page_1, page_2)
    matched = {rid for rid, release in releases.items() if is_insurance_release(release)}

    assert matched == {"117384-2026", "116030-2026"}  # Belfast, Dunbritton


def test_item_level_code_alone_is_enough() -> None:
    release = Release.model_validate(
        {
            "id": "1-2026",
            "ocid": "ocds-x-1",
            "date": "2026-12-01T00:00:00Z",
            "tender": {
                "id": "t1",
                "classification": {"scheme": "CPV", "id": "79000000"},  # business services
                "items": [
                    {
                        "id": "1",
                        "relatedLot": "1",
                        "additionalClassifications": [{"scheme": "CPV", "id": "66514110"}],
                    }
                ],
            },
        }
    )
    assert is_insurance_release(release)
