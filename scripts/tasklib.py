"""Load and validate docs/tasks.yaml (shared by the task scripts and tests)."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
TASKS_FILE = ROOT / "docs" / "tasks.yaml"
SIZES = {"S", "M", "L"}
STATUSES = {"done", "partial", "todo"}


def load(path: Path = TASKS_FILE) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def validate(data: dict) -> list[str]:
    """Return a list of problems; empty means valid."""
    errors: list[str] = []
    ms_order = {m["id"]: i for i, m in enumerate(data["milestones"])}
    labels = {lb["name"] for lb in data["labels"]}
    tasks = {}
    for t in data["tasks"]:
        tid = t.get("id")
        if tid in tasks:
            errors.append(f"duplicate id {tid}")
        tasks[tid] = t
        for key in ("title", "milestone", "size", "labels", "status", "deps", "desc", "accept"):
            if key not in t:
                errors.append(f"{tid}: missing {key}")
        if t.get("milestone") not in ms_order:
            errors.append(f"{tid}: unknown milestone {t.get('milestone')}")
        if t.get("size") not in SIZES:
            errors.append(f"{tid}: bad size {t.get('size')}")
        if t.get("status") not in STATUSES:
            errors.append(f"{tid}: bad status {t.get('status')}")
        for lb in t.get("labels", []):
            if lb not in labels:
                errors.append(f"{tid}: unknown label {lb}")
        if not t.get("accept"):
            errors.append(f"{tid}: needs at least one acceptance criterion")

    for tid, t in tasks.items():
        for d in t.get("deps", []):
            if d not in tasks:
                errors.append(f"{tid}: unknown dependency {d}")
            elif ms_order[tasks[d]["milestone"]] > ms_order[t["milestone"]]:
                errors.append(f"{tid}: depends on {d} from a later milestone")

    # cycle detection
    state: dict[str, int] = {}

    def visit(n: str, stack: list[str]) -> None:
        if state.get(n) == 1:
            errors.append("cycle: " + " -> ".join(stack + [n]))
            return
        if state.get(n) == 2 or n not in tasks:
            return
        state[n] = 1
        for d in tasks[n].get("deps", []):
            visit(d, stack + [n])
        state[n] = 2

    for tid in tasks:
        visit(tid, [])
    return errors


def critical_path(data: dict) -> list[str]:
    """Longest dependency chain by size weight (S=1, M=3, L=7), over unfinished tasks."""
    weight = {"S": 1, "M": 3, "L": 7}
    tasks = {t["id"]: t for t in data["tasks"]}
    memo: dict[str, tuple[int, list[str]]] = {}

    def best(n: str) -> tuple[int, list[str]]:
        if n in memo:
            return memo[n]
        t = tasks[n]
        own = 0 if t["status"] == "done" else weight[t["size"]]
        sub = max((best(d) for d in t["deps"]), default=(0, []), key=lambda x: x[0])
        memo[n] = (own + sub[0], sub[1] + [n])
        return memo[n]

    return max((best(n) for n in tasks), key=lambda x: x[0])[1]
