"""HTTP client for the Find a Tender OCDS API.

Docs: https://www.find-tender.service.gov.uk/Developer/Documentation (checked 2026-12-13).
- GET /api/1.0/ocdsReleasePackages with updatedFrom, updatedTo, stages, limit (max 100), cursor.
- No API key. No server-side CPV filter: we filter client-side.
- Next page: the response's ``links.next`` URL (not in the docs, seen in live responses).
- 429 / 503 mean "back off": wait for the ``Retry-After`` header (seconds), then retry.
"""

import logging
import time
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, datetime
from typing import Any

import httpx

logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://www.find-tender.service.gov.uk"
RELEASE_PACKAGES_PATH = "/api/1.0/ocdsReleasePackages"
USER_AGENT = "tender-bid-agent (+https://github.com/ramiromuniz/tender-bid-agent)"
RETRYABLE_STATUS_CODES = frozenset({429, 503})
MAX_PAGE_SIZE = 100


class FindATenderError(Exception):
    """The API could not give us a usable response (after any retries)."""


def build_http_client(base_url: str = DEFAULT_BASE_URL, timeout: float = 30.0) -> httpx.Client:
    return httpx.Client(
        base_url=base_url,
        timeout=timeout,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )


def format_api_datetime(value: datetime) -> str:
    """The API wants ``YYYY-MM-DDTHH:MM:SS`` with no timezone. We always send UTC."""
    if value.tzinfo is None:
        raise ValueError("datetime must be timezone-aware so we never send an ambiguous time")
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S")


class FindATenderClient:
    def __init__(
        self,
        http: httpx.Client,
        *,
        max_retries: int = 3,
        default_retry_after: float = 10.0,
        max_retry_after: float = 120.0,
        max_pages: int = 1000,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._http = http
        self._max_retries = max_retries
        self._default_retry_after = default_retry_after
        self._max_retry_after = max_retry_after
        self._max_pages = max_pages
        self._sleep = sleep  # injectable so tests don't really wait

    def iter_release_pages(
        self,
        *,
        updated_from: datetime,
        updated_to: datetime,
        stages: Sequence[str] = ("tender",),
        page_size: int = MAX_PAGE_SIZE,
    ) -> Iterator[dict[str, Any]]:
        """Yield raw release-package pages (parsed JSON), following ``links.next``."""
        if not 1 <= page_size <= MAX_PAGE_SIZE:
            raise ValueError(f"page_size must be between 1 and {MAX_PAGE_SIZE}")

        url: str = RELEASE_PACKAGES_PATH
        params: dict[str, str] | None = {
            "updatedFrom": format_api_datetime(updated_from),
            "updatedTo": format_api_datetime(updated_to),
            "stages": ",".join(stages),
            "limit": str(page_size),
        }
        for _ in range(self._max_pages):
            page = self._get_json(url, params)
            yield page
            next_url = self._next_link(page)
            if next_url is None:
                return
            url, params = next_url, None  # the next link already carries every parameter
        raise FindATenderError(f"Stopped after {self._max_pages} pages; pagination may be looping")

    def _next_link(self, page: dict[str, Any]) -> str | None:
        links = page.get("links")
        next_url = links.get("next") if isinstance(links, dict) else None
        if not isinstance(next_url, str) or not next_url:
            return None
        # The response is untrusted input: never follow a link to a different host.
        if httpx.URL(next_url).host != self._http.base_url.host:
            raise FindATenderError(f"Refusing to follow next link to another host: {next_url}")
        return next_url

    def _get_json(self, url: str, params: dict[str, str] | None) -> dict[str, Any]:
        for attempt in range(self._max_retries + 1):
            is_last_attempt = attempt == self._max_retries
            try:
                response = self._http.get(url, params=params)
            except httpx.TransportError as exc:  # timeouts, connection resets, DNS
                if is_last_attempt:
                    raise FindATenderError(f"Network error calling {url}: {exc}") from exc
                logger.warning(
                    "Network error (%s); retrying in %ss", exc, self._default_retry_after
                )
                self._sleep(self._default_retry_after)
                continue

            if response.status_code in RETRYABLE_STATUS_CODES and not is_last_attempt:
                wait = self._retry_after_seconds(response)
                logger.warning("HTTP %s; waiting %ss (Retry-After)", response.status_code, wait)
                self._sleep(wait)
                continue

            if response.is_error:
                raise FindATenderError(f"HTTP {response.status_code} from {response.url}")

            data = response.json()
            if not isinstance(data, dict):
                raise FindATenderError(f"Expected a JSON object from {response.url}")
            return data

        raise AssertionError("unreachable: the loop always returns or raises")

    def _retry_after_seconds(self, response: httpx.Response) -> float:
        raw = response.headers.get("Retry-After")
        try:
            seconds = float(raw) if raw is not None else self._default_retry_after
        except ValueError:  # could be an HTTP date; not worth parsing, use the default
            seconds = self._default_retry_after
        return min(max(seconds, 0.0), self._max_retry_after)
