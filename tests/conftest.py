import os

import pytest

from paperaudit.regression import ENV_VAR, fixtures_root

LIVE = os.environ.get("PAPERAUDIT_LIVE") == "1"


def pytest_configure(config):
    config.addinivalue_line(
        "markers", f"private: needs real-case fixtures outside the repo (set {ENV_VAR})"
    )
    config.addinivalue_line("markers", "live: touches the network (set PAPERAUDIT_LIVE=1)")


def pytest_collection_modifyitems(config, items):
    skip_private = pytest.mark.skip(reason=f"{ENV_VAR} not set")
    skip_live = pytest.mark.skip(reason="network tests disabled (set PAPERAUDIT_LIVE=1)")
    for item in items:
        if "private" in item.keywords and fixtures_root() is None:
            item.add_marker(skip_private)
        if "live" in item.keywords and not LIVE:
            item.add_marker(skip_live)


@pytest.fixture(autouse=True)
def _offline_by_default(monkeypatch):
    """Unless PAPERAUDIT_LIVE=1, any HttpClient without an explicit mode is offline."""
    if not LIVE:
        monkeypatch.setenv("PAPERAUDIT_HTTP_MODE", "offline")
