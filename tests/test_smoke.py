"""Smoke test: proves the package installs and imports, so CI has a real signal from day one."""

import tender_bid_agent


def test_package_exposes_version() -> None:
    assert tender_bid_agent.__version__ == "0.1.0"
