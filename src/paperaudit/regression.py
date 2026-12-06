"""Private regression cases (task INF-07).

Real investigation cases must never enter the public repository. They live in a directory
outside the repo, pointed to by the environment variable ``PAPERAUDIT_PRIVATE_FIXTURES``::

    $PAPERAUDIT_PRIVATE_FIXTURES/
      case-a/
        expected.yaml
        <pdf and supplementary files>
      case-b/
        ...

``expected.yaml`` lists what the tool should find (positives) and what it must not flag
(negatives). See docs/private_fixtures.md for the format.
"""

from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator

ENV_VAR = "PAPERAUDIT_PRIVATE_FIXTURES"
MILESTONES = ["M0", "M-a", "M-b", "M-c", "M-d", "M-e", "M-f"]


class ExpectedDocument(BaseModel):
    file: str
    doi: str | None = None
    role: str = "main"


class Expectation(BaseModel):
    id: str
    detector: str = Field(..., description="detector id expected to (not) fire")
    doc: str = Field(..., description="file name from documents")
    locator: str = Field("", description="e.g. 'Table 3, row Ours' or 'Fig. 4b'")
    category: str | None = None
    intent_tags: list[str] = Field(default_factory=list)
    requires_milestone: str = Field("M-b", description="first milestone able to reproduce it")
    note: str = ""

    @model_validator(mode="after")
    def _check_milestone(self) -> Expectation:
        if self.requires_milestone not in MILESTONES:
            raise ValueError(f"unknown milestone {self.requires_milestone}")
        return self


class ExpectedCase(BaseModel):
    case_id: str
    description: str = ""
    documents: list[ExpectedDocument]
    expect_positive: list[Expectation] = Field(default_factory=list)
    expect_negative: list[Expectation] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_refs(self) -> ExpectedCase:
        files = {d.file for d in self.documents}
        ids: set[str] = set()
        for e in [*self.expect_positive, *self.expect_negative]:
            if e.doc not in files:
                raise ValueError(f"{e.id}: doc {e.doc!r} not listed in documents")
            if e.id in ids:
                raise ValueError(f"duplicate expectation id {e.id}")
            ids.add(e.id)
        return self


def fixtures_root() -> Path | None:
    value = os.environ.get(ENV_VAR)
    return Path(value) if value else None


def load_cases(root: Path | None = None) -> list[tuple[Path, ExpectedCase]]:
    root = root or fixtures_root()
    if root is None:
        return []
    cases = []
    for exp in sorted(root.glob("*/expected.yaml")):
        data = yaml.safe_load(exp.read_text(encoding="utf-8"))
        cases.append((exp.parent, ExpectedCase.model_validate(data)))
    return cases
