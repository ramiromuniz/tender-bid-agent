"""Shared test helpers."""

import json
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(*parts: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES.joinpath(*parts)).read_text(encoding="utf-8"))
    return data


@pytest.fixture
def page_1() -> dict[str, Any]:
    return load_fixture("find_a_tender", "release_package_page_1.json")


@pytest.fixture
def page_2() -> dict[str, Any]:
    return load_fixture("find_a_tender", "release_package_page_2.json")


def release_by_id(page: dict[str, Any], release_id: str) -> dict[str, Any]:
    for release in page["releases"]:
        if release["id"] == release_id:
            found: dict[str, Any] = release
            return found
    raise KeyError(release_id)
