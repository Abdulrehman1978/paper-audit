import pytest

from paperaudit.regression import ENV_VAR, fixtures_root


def pytest_configure(config):
    config.addinivalue_line(
        "markers", f"private: needs real-case fixtures outside the repo (set {ENV_VAR})"
    )


def pytest_collection_modifyitems(config, items):
    if fixtures_root() is not None:
        return
    skip = pytest.mark.skip(reason=f"{ENV_VAR} not set")
    for item in items:
        if "private" in item.keywords:
            item.add_marker(skip)
