"""Shared test helpers."""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from tender_bid_agent.ingestion.client import DEFAULT_BASE_URL, FindATenderClient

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
