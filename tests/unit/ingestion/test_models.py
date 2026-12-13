from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from tender_bid_agent.ingestion.models import Money, Release
from tests.conftest import release_by_id


def test_parses_multi_lot_insurance_release(page_1: dict[str, Any]) -> None:
    release = Release.model_validate(release_by_id(page_1, "117384-2026"))

    assert release.ocid == "ocds-h6vhtk-07d00c"
    assert release.buyer is not None
    assert release.buyer.name == "Belfast City Council"
    assert release.tender is not None
    assert release.tender.tender_period is not None
    assert release.tender.tender_period.end_date == datetime(2027, 1, 22, 15, 0, tzinfo=UTC)
    assert [lot.title for lot in release.tender.lots] == [
        "Combined Liability Insurance",
        "Motor Fleet Insurance",
    ]
    assert release.tender.lots[1].value == Money(amount=Decimal("280000"), currency="GBP")


def test_lot_cpv_codes_come_from_related_items(page_1: dict[str, Any]) -> None:
    release = Release.model_validate(release_by_id(page_1, "117384-2026"))
    assert release.tender is not None

    assert release.tender.lot_cpv_codes("1") == {"66516000"}  # liability
    assert release.tender.lot_cpv_codes("2") == {"66514110"}  # motor fleet
    assert release.cpv_codes() == {"66510000", "66516000", "66514110"}


def test_lots_without_value_parse_as_none(page_2: dict[str, Any]) -> None:
    release = Release.model_validate(release_by_id(page_2, "116030-2026"))
    assert release.tender is not None

    assert len(release.tender.lots) == 8
    assert all(lot.value is None for lot in release.tender.lots)


def test_money_is_exact_decimal() -> None:
    money = Money.model_validate({"amount": 0.1, "currency": "GBP"})
    assert isinstance(money.amount, Decimal)


def test_release_without_tender_is_allowed() -> None:
    release = Release.model_validate(
        {"id": "000001-2026", "ocid": "ocds-h6vhtk-000001", "date": "2026-12-01T00:00:00Z"}
    )
    assert release.tender is None
    assert release.cpv_codes() == set()


def test_missing_required_field_fails_loudly() -> None:
    with pytest.raises(ValidationError):
        Release.model_validate({"id": "000001-2026", "date": "2026-12-01T00:00:00Z"})  # no ocid
