import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from tender_bid_agent.ingestion.client import (
    DEFAULT_BASE_URL,
    FindATenderClient,
    FindATenderError,
    format_api_datetime,
)

FROM = datetime(2026, 11, 15, tzinfo=UTC)
TO = datetime(2026, 12, 13, tzinfo=UTC)

Handler = Callable[[httpx.Request], httpx.Response]


def make_client(handler: Handler, sleeps: list[float] | None = None) -> FindATenderClient:
    http = httpx.Client(base_url=DEFAULT_BASE_URL, transport=httpx.MockTransport(handler))
    recorded = sleeps if sleeps is not None else []
    return FindATenderClient(http, max_retries=2, sleep=recorded.append)


def json_response(body: dict[str, Any], status: int = 200) -> httpx.Response:
    # Serialise like the real API (allows the non-standard Infinity it sends).
    return httpx.Response(status, content=json.dumps(body).encode())


def test_follows_next_links_across_pages(page_1: dict[str, Any], page_2: dict[str, Any]) -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return json_response(page_2 if "cursor" in request.url.params else page_1)

    pages = list(make_client(handler).iter_release_pages(updated_from=FROM, updated_to=TO))

    assert [len(p["releases"]) for p in pages] == [3, 2]
    first = requests[0].url.params
    assert dict(first) == {
        "updatedFrom": "2026-11-15T00:00:00",
        "updatedTo": "2026-12-13T00:00:00",
        "stages": "tender",
        "limit": "100",
    }
    assert requests[1].url.params["cursor"] == "UEFHRTI="


def test_tolerates_infinity_in_real_responses(page_2: dict[str, Any]) -> None:
    pages = list(
        make_client(lambda _: json_response(page_2)).iter_release_pages(
            updated_from=FROM, updated_to=TO
        )
    )
    lot_details = pages[0]["releases"][0]["tender"]["lotDetails"]
    assert lot_details["maximumLotsBidPerSupplier"] == float("inf")


def test_waits_for_retry_after_on_429_then_succeeds(page_2: dict[str, Any]) -> None:
    throttled = httpx.Response(429, headers={"Retry-After": "11"}, text="Too Many Requests")
    responses = iter([throttled, json_response(page_2)])
    sleeps: list[float] = []

    pages = list(
        make_client(lambda _: next(responses), sleeps).iter_release_pages(
            updated_from=FROM, updated_to=TO
        )
    )

    assert sleeps == [11.0]
    assert len(pages) == 1


def test_gives_up_after_max_retries() -> None:
    sleeps: list[float] = []
    client = make_client(lambda _: httpx.Response(503, headers={"Retry-After": "5"}), sleeps)

    with pytest.raises(FindATenderError, match="HTTP 503"):
        list(client.iter_release_pages(updated_from=FROM, updated_to=TO))
    assert sleeps == [5.0, 5.0]  # max_retries=2: two waits, then give up


def test_does_not_retry_client_errors() -> None:
    sleeps: list[float] = []
    client = make_client(lambda _: httpx.Response(400, text="bad parameter"), sleeps)

    with pytest.raises(FindATenderError, match="HTTP 400"):
        list(client.iter_release_pages(updated_from=FROM, updated_to=TO))
    assert sleeps == []


def test_retries_network_errors(page_2: dict[str, Any]) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ConnectTimeout("timed out", request=request)
        return json_response(page_2)

    pages = list(make_client(handler).iter_release_pages(updated_from=FROM, updated_to=TO))
    assert len(pages) == 1


def test_refuses_next_link_to_another_host(page_1: dict[str, Any]) -> None:
    hostile = {**page_1, "links": {"next": "https://evil.example.com/steal"}}
    pages = make_client(lambda _: json_response(hostile)).iter_release_pages(
        updated_from=FROM, updated_to=TO
    )
    next(pages)  # first page is fine
    with pytest.raises(FindATenderError, match="another host"):
        next(pages)


def test_stops_if_pagination_loops(page_1: dict[str, Any]) -> None:
    http = httpx.Client(
        base_url=DEFAULT_BASE_URL, transport=httpx.MockTransport(lambda _: json_response(page_1))
    )
    client = FindATenderClient(http, max_pages=3, sleep=lambda _: None)

    with pytest.raises(FindATenderError, match="Stopped after 3 pages"):
        list(client.iter_release_pages(updated_from=FROM, updated_to=TO))


def test_format_api_datetime_converts_to_utc() -> None:
    bst = timezone(timedelta(hours=1))
    assert format_api_datetime(datetime(2026, 6, 1, 13, 0, tzinfo=bst)) == "2026-06-01T12:00:00"


def test_format_api_datetime_rejects_naive_datetimes() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        format_api_datetime(datetime(2026, 6, 1, 12, 0))
