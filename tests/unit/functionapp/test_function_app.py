"""The Azure entry point: right schedule, and it wires the pipeline to the Blob stores."""

import importlib.util
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest.mock import MagicMock

import pytest

from tender_bid_agent.ingestion.storage import IngestionStores, local_stores
from tests.conftest import FakeApi

ENTRY_POINT = Path(__file__).parents[3] / "functionapp" / "function_app.py"


@pytest.fixture
def function_app() -> ModuleType:
    spec = importlib.util.spec_from_file_location("function_app", ENTRY_POINT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _only_function(module: ModuleType) -> Any:
    [function] = module.app.get_functions()
    return function


def test_runs_every_hour_on_the_hour(function_app: ModuleType) -> None:
    [binding] = _only_function(function_app).get_bindings()
    assert (binding.type, binding.schedule) == ("timerTrigger", "0 0 * * * *")


def test_hourly_run_saves_to_the_configured_account(
    function_app: ModuleType,
    api: FakeApi,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    account_urls: list[str] = []

    def fake_blob_stores(url: str, credential: object) -> IngestionStores:
        account_urls.append(url)
        return local_stores(tmp_path)  # stand-in for Blob Storage

    monkeypatch.setenv("TENDERBID_STORAGE_ACCOUNT_URL", "https://sttest.blob.core.windows.net/")
    monkeypatch.setattr(function_app, "blob_stores_for_account", fake_blob_stores)
    monkeypatch.setattr(function_app, "ManagedIdentityCredential", MagicMock)
    monkeypatch.setattr(function_app, "build_http_client", api.http)

    run: Callable[[Any], None] = _only_function(function_app).get_user_function()
    run(MagicMock(past_due=False))

    assert account_urls == ["https://sttest.blob.core.windows.net/"]
    assert (tmp_path / "raw" / "releases" / "117384-2026.json").exists()
    assert (tmp_path / "state" / "watermark.json").exists()
