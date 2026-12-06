"""SQLite ledger (design.md §4 M4)."""

from __future__ import annotations

import sqlite3
from importlib import resources
from pathlib import Path


def open_ledger(path: str | Path) -> sqlite3.Connection:
    """Open (and create if needed) a case ledger."""
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    schema = resources.files("paperaudit.ledger").joinpath("schema.sql").read_text("utf-8")
    conn.executescript(schema)
    return conn
