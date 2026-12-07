"""Extraction benchmark against a gold set (task EXT-10).

The gold set lives outside the repository (papers are copyrighted and some are sensitive). Point
to it with ``PAPERAUDIT_GOLD`` or pass the directory explicitly::

    gold/
      papers/<id>.pdf
      annotations/<id>.yaml

Annotation format::

    paper: "0042"
    file: 0042.pdf
    annotated_by: "visual reading of page renders"   # who produced the truth, and how
    verified_by: null                                 # filled in after a human spot check
    tables:
      - id: "Table 1"
        page: 5
        n_cols: 4                 # columns including the row-label column
        n_rows: 6                 # data rows (header rows excluded)
        rows:                     # optional: cell text, one list per data row
          - ["A", "31.20", "0.912", "—"]
        notes: ""

Cells are recorded *semantically*: a group label printed once for several rows, or a cell merged
vertically across rows, is repeated in every row it applies to. Values with ``±`` uncertainty are
scored on the main value.

``rows`` may be omitted for shape-only annotations.

Metrics (the first one matters most):

* ``confident_wrong`` — numeric gold cells where the extractor reports a *different* number with
  status ``ok``. These become false findings downstream; the target is zero.
* ``numeric_correct`` / ``numeric_uncertain`` / ``numeric_missing`` — the rest of the numeric cells.
* ``text_exact`` — non-numeric cells matching after whitespace and dash normalisation.
* table detection (found / status ok) and shape agreement (columns, rows).
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from ..extract.numparse import parse_number

ENV_VAR = "PAPERAUDIT_GOLD"
_DASHES = str.maketrans({"−": "-", "–": "-", "—": "-", "‒": "-", "﹣": "-",
                         " ": " ", " ": " ", " ": " "})


class GoldTable(BaseModel):
    id: str
    page: int
    n_cols: int
    n_rows: int
    rows: list[list[str]] | None = None
    notes: str = ""


class GoldPaper(BaseModel):
    paper: str
    file: str
    annotated_by: str
    verified_by: str | None = None
    tables: list[GoldTable] = Field(default_factory=list)


def normalize(text: str) -> str:
    """Compare cell text ignoring whitespace, dash variants and ellipsis spelling."""
    t = text.translate(_DASHES).replace("…", "...").replace("⋯", "...").replace("·", ".")
    return "".join(t.split())


def gold_number(text: str) -> Decimal | None:
    pn = parse_number(text.translate(_DASHES))
    return pn.value if pn.status == "ok" else None


@dataclass
class TableScore:
    paper: str
    table: str
    found: bool = False
    status: str = "missing"
    cols_ok: bool = False
    rows_ok: bool = False
    gold_shape: tuple[int, int] = (0, 0)
    got_shape: tuple[int, int] = (0, 0)
    numeric_total: int = 0
    numeric_correct: int = 0
    numeric_uncertain: int = 0
    numeric_missing: int = 0
    confident_wrong: int = 0
    text_total: int = 0
    text_exact: int = 0
    wrong_examples: list[str] = field(default_factory=list)


@dataclass
class BenchResult:
    tables: list[TableScore]
    extra_tables: list[str]          # extracted ids with status ok that are not in the gold set

    def summary(self) -> dict[str, Any]:
        t = self.tables
        num = sum(x.numeric_total for x in t)
        txt = sum(x.text_total for x in t)
        return {
            "tables_gold": len(t),
            "tables_found_ok": sum(x.found and x.status == "ok" for x in t),
            "shape_cols_ok": sum(x.cols_ok for x in t),
            "shape_rows_ok": sum(x.rows_ok for x in t),
            "numeric_cells": num,
            "numeric_correct": sum(x.numeric_correct for x in t),
            "numeric_uncertain": sum(x.numeric_uncertain for x in t),
            "numeric_missing": sum(x.numeric_missing for x in t),
            "confident_wrong": sum(x.confident_wrong for x in t),
            "text_cells": txt,
            "text_exact": sum(x.text_exact for x in t),
            "extra_tables": len(self.extra_tables),
        }

    def to_json(self) -> str:
        return json.dumps({"summary": self.summary(), "tables": [asdict(x) for x in self.tables],
                           "extra_tables": self.extra_tables}, indent=2, default=str)


def score_table(gold: GoldTable, extracted: Any | None, paper: str) -> TableScore:
    s = TableScore(paper=paper, table=gold.id, gold_shape=(gold.n_rows, gold.n_cols))
    if extracted is None:
        return s
    s.found, s.status = True, extracted.status
    s.got_shape = (len(extracted.rows), extracted.n_cols)
    s.cols_ok = extracted.n_cols == gold.n_cols
    s.rows_ok = len(extracted.rows) == gold.n_rows
    if gold.rows is None:
        return s
    for r, grow in enumerate(gold.rows):
        for c, gtext in enumerate(grow):
            value = gold_number(gtext)
            cell = None
            if extracted.status == "ok" and r < len(extracted.rows) and c < extracted.n_cols:
                cell = extracted.rows[r].cells[c]
            if value is not None:
                s.numeric_total += 1
                if cell is None or cell.status in ("empty",):
                    s.numeric_missing += 1
                elif cell.status == "extraction_uncertain":
                    s.numeric_uncertain += 1
                elif cell.value == value:
                    s.numeric_correct += 1
                elif cell.value is None:
                    s.numeric_missing += 1
                else:
                    s.confident_wrong += 1
                    if len(s.wrong_examples) < 5:
                        s.wrong_examples.append(f"r{r}c{c}: gold {gtext!r} got {cell.raw!r}")
            elif normalize(gtext):
                s.text_total += 1
                if cell is not None and normalize(cell.raw) == normalize(gtext):
                    s.text_exact += 1
    return s


def load_gold(root: str | Path) -> list[tuple[Path, GoldPaper]]:
    root = Path(root)
    out = []
    for f in sorted((root / "annotations").glob("*.yaml")):
        g = GoldPaper.model_validate(yaml.safe_load(f.read_text(encoding="utf-8")))
        out.append((root / "papers" / g.file, g))
    return out


def run(root: str | Path | None = None) -> BenchResult:
    from ..extract.captions import locate
    from ..extract.layout import analyze_document
    from ..extract.pdf import PdfDocument
    from ..extract.tables import extract_tables

    root = root or os.environ.get(ENV_VAR)
    if not root:
        raise ValueError(f"no gold directory: pass one or set {ENV_VAR}")
    scores: list[TableScore] = []
    extra: list[str] = []
    for pdf, gold in load_gold(root):
        with PdfDocument(pdf) as doc:
            layout = analyze_document(doc)
            tables = extract_tables(layout, locate(doc, layout), doc)
        by_id: dict[str, Any] = {}
        for t in tables:
            if t.id not in by_id or (by_id[t.id].status != "ok" and t.status == "ok"):
                by_id[t.id] = t
        gold_ids = {g.id for g in gold.tables}
        extra += [f"{gold.paper}:{t.id}" for t in tables if t.id not in gold_ids and t.status == "ok"]
        scores += [score_table(g, by_id.get(g.id), gold.paper) for g in gold.tables]
    return BenchResult(tables=scores, extra_tables=extra)
