"""Azure Blob Storage versions of the ingestion stores.

Layout in the storage account (containers are created by the infrastructure code, not here):

    raw/releases/<release-id>.json    insurance tenders
    quarantine/<name>.json            notices that failed validation
    state/watermark.json              "checked up to" time

Sign-in uses a credential object (in Azure: the Function's managed identity), never a key.
"""

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from azure.core.credentials import TokenCredential
from azure.core.exceptions import ResourceNotFoundError
from azure.storage.blob import BlobClient, BlobServiceClient, ContainerClient, ContentSettings

from tender_bid_agent.ingestion.storage import (
    IngestionStores,
    dump_watermark,
    parse_watermark,
    to_json_text,
    validate_document_name,
)

RAW_CONTAINER = "raw"
RELEASES_PREFIX = "releases/"
QUARANTINE_CONTAINER = "quarantine"
STATE_CONTAINER = "state"
WATERMARK_BLOB = "watermark.json"

_JSON = ContentSettings(content_type="application/json; charset=utf-8")


class BlobJsonStore:
    """Saves ``<prefix><name>.json`` in a container. Overwrites on repeat (idempotent)."""

    def __init__(self, container: ContainerClient, prefix: str = "") -> None:
        self._container = container
        self._prefix = prefix

    def blob_name(self, name: str) -> str:
        return f"{self._prefix}{validate_document_name(name)}.json"

    def save(self, name: str, document: Mapping[str, Any]) -> None:
        self._container.upload_blob(
            self.blob_name(name),
            to_json_text(document).encode("utf-8"),
            overwrite=True,
            content_settings=_JSON,
        )


class BlobWatermarkStore:
    def __init__(self, blob: BlobClient) -> None:
        self._blob = blob

    def read(self) -> datetime | None:
        try:
            data = self._blob.download_blob().readall()
        except ResourceNotFoundError:
            return None  # first ever run
        return parse_watermark(data)

    def write(self, value: datetime) -> None:
        self._blob.upload_blob(
            dump_watermark(value).encode("utf-8"), overwrite=True, content_settings=_JSON
        )


def blob_stores(service: BlobServiceClient) -> IngestionStores:
    return IngestionStores(
        releases=BlobJsonStore(service.get_container_client(RAW_CONTAINER), RELEASES_PREFIX),
        quarantine=BlobJsonStore(service.get_container_client(QUARANTINE_CONTAINER)),
        watermarks=BlobWatermarkStore(service.get_blob_client(STATE_CONTAINER, WATERMARK_BLOB)),
    )


def blob_stores_for_account(account_url: str, credential: TokenCredential) -> IngestionStores:
    """e.g. account_url="https://sttenderbiddevuks.blob.core.windows.net"."""
    return blob_stores(BlobServiceClient(account_url=account_url, credential=credential))
