"""Case directory layout (design.md §7)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import yaml

from .ledger import open_ledger

SUBDIRS = ["sources", "inbox", "annotations", "findings", "logs", "logs/llm_cache", "report"]

NEEDS_TEMPLATE = """# Files needed for this case

The tool could not obtain the files below automatically. Place them in `inbox/`
(any file name; they are matched by content). Only supply files you are entitled to use.

| Priority | What | Why |
|---|---|---|
"""


def init_case(root: str | Path, case_id: str, seed: str | None, mode: str,
              suspicion: str = "") -> Path:
    if mode not in {"api", "agent-hosted"}:
        raise ValueError("mode must be 'api' or 'agent-hosted'")
    case_dir = Path(root) / case_id
    if case_dir.exists():
        raise FileExistsError(f"case already exists: {case_dir}")
    for sub in SUBDIRS:
        (case_dir / sub).mkdir(parents=True, exist_ok=True)
    meta = {
        "case_id": case_id,
        "seed": seed,
        "mode": mode,
        "user_suspicion": suspicion,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "budget": {"max_papers": 30, "max_llm_usd": None},
    }
    (case_dir / "case.yaml").write_text(yaml.safe_dump(meta, allow_unicode=True, sort_keys=False),
                                        encoding="utf-8")
    (case_dir / "needs.md").write_text(NEEDS_TEMPLATE, encoding="utf-8")
    open_ledger(case_dir / "ledger.sqlite").close()
    return case_dir
