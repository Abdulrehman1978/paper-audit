"""Detector plugin interface and registry (design.md §4 M5)."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from ..models import DetectorRun, LedgerValue, Status, Tier


@dataclass
class DetectorContext:
    """What a detector may see. Populated by the orchestrator from the ledger."""

    doc_id: str
    values: list[LedgerValue] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=dict)
    # capabilities present, e.g. {"values", "metric_labels"}
    available: set[str] = field(default_factory=set)


@runtime_checkable
class Detector(Protocol):
    id: str
    tier: Tier
    requires: frozenset[str]
    description: str

    def applicable(self, ctx: DetectorContext) -> bool: ...
    def run(self, ctx: DetectorContext) -> DetectorRun: ...


_REGISTRY: dict[str, type] = {}


def register(cls: type) -> type:
    if not getattr(cls, "id", None):
        raise ValueError(f"{cls.__name__} has no id")
    if cls.id in _REGISTRY:
        raise ValueError(f"duplicate detector id {cls.id}")
    _REGISTRY[cls.id] = cls
    return cls


def all_detectors() -> dict[str, type]:
    from . import t0  # noqa: F401  (import side effect: registration)

    return dict(_REGISTRY)


def execute(det: Detector, ctx: DetectorContext) -> DetectorRun:
    """Run a detector with honest bookkeeping: missing prerequisites → not_run, never pass."""
    missing = det.requires - ctx.available
    if missing or not det.applicable(ctx):
        return DetectorRun(
            run_id=uuid.uuid4().hex[:12], document_id=ctx.doc_id, detector_id=det.id,
            tier=det.tier, result=Status.not_run,
            coverage_limit=(f"missing prerequisites: {sorted(missing)}" if missing
                            else "not applicable"),
        )
    t0 = time.perf_counter()
    run = det.run(ctx)
    run.duration_ms = (time.perf_counter() - t0) * 1000
    return run


Factory = Callable[[], Detector]
