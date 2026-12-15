"""Blob stores tested against autospec'd Azure SDK clients: calls must match the real
method signatures, but no network or Azure account is needed."""

import json
from datetime import UTC, datetime
from unittest.mock import MagicMock, create_autospec

import pytest
from azure.core.exceptions import ResourceNotFoundError
from azure.storage.blob import BlobClient, BlobServiceClient, ContainerClient

from tender_bid_agent.ingestion.blob_storage import (
    BlobJsonStore,
    BlobWatermarkStore,
    blob_stores,
)
from tender_bid_agent.ingestion.storage import InvalidDocumentNameError

MOMENT = datetime(2026, 12, 17, 9, 0, tzinfo=UTC)


def test_saves_release_under_prefix_and_overwrites() -> None:
    container = create_autospec(ContainerClient, instance=True)

    BlobJsonStore(container, "releases/").save("117384-2026", {"id": "117384-2026"})

    container.upload_blob.assert_called_once()
    args, kwargs = container.upload_blob.call_args
    assert args[0] == "releases/117384-2026.json"
    assert json.loads(args[1]) == {"id": "117384-2026"}
    assert kwargs["overwrite"] is True
    assert kwargs["content_settings"].content_type.startswith("application/json")


def test_rejects_unsafe_names_before_calling_azure() -> None:
    container = create_autospec(ContainerClient, instance=True)

    with pytest.raises(InvalidDocumentNameError):
        BlobJsonStore(container).save("../other-container/x", {})
    container.upload_blob.assert_not_called()


def test_watermark_missing_blob_means_first_run() -> None:
    blob = create_autospec(BlobClient, instance=True)
    blob.download_blob.side_effect = ResourceNotFoundError("BlobNotFound")

    assert BlobWatermarkStore(blob).read() is None


def test_watermark_read_and_write() -> None:
    blob = create_autospec(BlobClient, instance=True)
    store = BlobWatermarkStore(blob)

    store.write(MOMENT)
    written = blob.upload_blob.call_args.args[0]
    blob.download_blob.return_value = MagicMock(readall=MagicMock(return_value=written))

    assert store.read() == MOMENT
    assert blob.upload_blob.call_args.kwargs["overwrite"] is True


def test_blob_stores_layout() -> None:
    service = create_autospec(BlobServiceClient, instance=True)

    blob_stores(service)

    assert [c.args for c in service.get_container_client.call_args_list] == [
        ("raw",),
        ("quarantine",),
    ]
    service.get_blob_client.assert_called_once_with("state", "watermark.json")
