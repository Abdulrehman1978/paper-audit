"""Append-only audit logs (design.md §4 M11)."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

LOG_FILES = {
    "DetectorRun": "audit_run.jsonl",
    "ExpansionEdge": "expansion_edge.jsonl",
    "ReviewDecision": "review_decision.jsonl",
}


def append(case_dir: str | Path, record: BaseModel) -> Path:
    name = LOG_FILES.get(type(record).__name__, "misc.jsonl")
    path = Path(case_dir) / "logs" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(record.model_dump_json(exclude={"findings"}) + "\n")
    return path
