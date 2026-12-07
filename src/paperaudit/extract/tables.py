"""Table reconstruction from word boxes (task EXT-03).

Input: a table region (from :mod:`captions`) and the page's words. Output: rows, columns,
multi-level header labels and cells that keep the raw string, the parsed value, the displayed
precision and the cell's bounding box.

Method:

1. Rows: words inside the region grouped by vertical position.
2. Data rows: rows where most cells after the first are numbers. Column boundaries come from the
   horizontal projection of data-row words only — header cells are often centred across several
   columns and would bridge the gaps.
3. Header rows: rows above the first data row. A header cell spanning several columns contributes
   its text to each of them, giving keys such as ``"Dataset 1 / PSNR"``.
4. Rows after the last data row that are not tabular are kept as footnotes.

Quality gates (never guess):

* a cell containing more than one number → ``extraction_uncertain`` (a column gap was too narrow
  or two values were typeset together);
* a word straddling a column boundary → ``extraction_uncertain``;
* rows whose occupied-column pattern differs from the majority are listed in ``notes``.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal

from .captions import Located
from .layout import DocumentLayout, Line, group_lines
from .numparse import find_numbers, parse_number
from .pdf import BBox, Word

_EMPTY = {"", "-", "—", "–", "/", "n/a", "N/A", "NA", "–/–", "×", "x"}
_NUMERIC_TOKEN = re.compile(r"\d")


@dataclass
class Cell:
    row: int
    col: int
    raw: str
    bbox: BBox | None
    value: Decimal | None = None
    decimals: int | None = None
    unit: str | None = None
    status: str = "ok"           # ok | empty | text | extraction_uncertain
    notes: list[str] = field(default_factory=list)


@dataclass
class TableRow:
    index: int
    key: str
    cells: list[Cell]
    page: int


@dataclass
class Table:
    id: str
    pages: list[int]
    caption: str
    columns: list[str]                   # column keys (joined header labels)
    header_rows: list[list[str]]         # header text per row, per column
    rows: list[TableRow]
    footnotes: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    status: str = "ok"                   # ok | not_tabular | no_region

    def cell(self, row_key: str, col_key: str) -> Cell:
        c = self.columns.index(col_key)
        for r in self.rows:
            if r.key == row_key:
                return r.cells[c]
        raise KeyError(row_key)

    @property
    def n_cols(self) -> int:
        return len(self.columns)


_SPLIT_SIGN = re.compile(r"^([-\u2212\u2013+])\s+(?=[\d.])")


def _join_sign(raw: str) -> str:
    """'- 0.30' → '-0.30': a sign glyph extracted as its own word (common with math fonts)."""
    return _SPLIT_SIGN.sub(r"\1", raw.strip())


def _is_number_token(text: str) -> bool:
    return bool(_NUMERIC_TOKEN.search(text)) and parse_number(text).status == "ok"


def _is_data_row(line: Line, gap: float) -> bool:
    """Most cells after the first are numbers. Cells are phrases, so a header such as
    'Dataset 1' does not count as numeric because it contains a digit."""
    cells = _phrases(line, gap)
    if len(cells) < 2:
        return False
    rest = [_join_sign(" ".join(w.text for w in c)) for c in cells[1:]]
    return sum(_is_number_token(t) for t in rest) >= 0.5 * len(rest)


def _column_intervals(rows: list[Line], min_gap: float) -> list[tuple[float, float]]:
    spans = sorted((w.bbox[0], w.bbox[2]) for row in rows for w in row.words)
    merged: list[list[float]] = []
    for x0, x1 in spans:
        if merged and x0 - merged[-1][1] < min_gap:
            merged[-1][1] = max(merged[-1][1], x1)
        else:
            merged.append([x0, x1])
    return [(a, b) for a, b in merged]


def _assign(word: Word, cols: list[tuple[float, float]]) -> tuple[list[int], bool]:
    """Columns a word belongs to, and whether it straddles a boundary inside the data area."""
    hit = [i for i, (a, b) in enumerate(cols) if word.bbox[0] < b and word.bbox[2] > a]
    if hit:
        return hit, len(hit) > 1
    cx = (word.bbox[0] + word.bbox[2]) / 2
    nearest = min(range(len(cols)), key=lambda i: min(abs(cx - cols[i][0]), abs(cx - cols[i][1])))
    return [nearest], False


def _phrases(line: Line, gap: float) -> list[list[Word]]:
    out: list[list[Word]] = []
    for w in line.words:
        if out and w.bbox[0] - out[-1][-1].bbox[2] < gap:
            out[-1].append(w)
        else:
            out.append([w])
    return out


def _header_texts(line: Line, cols: list[tuple[float, float]], gap: float) -> list[str]:
    """Header text per column. A phrase centred over several columns (a spanning header) is given
    to every column whose centre lies closer to it than to any other phrase and within its reach.
    """
    phrases = _phrases(line, gap)
    extents = [(p[0].bbox[0], p[-1].bbox[2]) for p in phrases]
    centres = [(a + b) / 2 for a, b in extents]
    texts = [""] * len(cols)
    for i, (a, b) in enumerate(cols):
        c = (a + b) / 2
        j = min(range(len(phrases)), key=lambda k: abs(c - centres[k]))
        lo, hi = extents[j]
        distance = 0.0 if lo <= c <= hi else min(abs(c - lo), abs(c - hi))
        if distance <= 0.75 * (hi - lo) + gap:
            texts[i] = " ".join(w.text for w in phrases[j])
    return texts


def _union(boxes: list[BBox]) -> BBox | None:
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def _make_cell(row: int, col: int, words: list[Word], uncertain: bool) -> Cell:
    raw = " ".join(w.text for w in words)
    cell = Cell(row=row, col=col, raw=raw, bbox=_union([w.bbox for w in words]))
    if raw.strip() in _EMPTY:
        cell.status = "empty"
        return cell
    joined = _join_sign(raw)
    if joined != raw.strip():
        cell.notes.append("sign glyph separated from digits; joined")
        raw = joined
    nums = find_numbers(raw)
    if len(nums) > 1 and parse_number(raw).status != "ok":
        cell.status = "extraction_uncertain"
        cell.notes.append(f"{len(nums)} numbers in one cell")
        return cell
    pn = parse_number(raw)
    if pn.status == "ok":
        cell.value, cell.decimals, cell.unit = pn.value, pn.decimals, pn.unit
    else:
        cell.status = "text"
    if uncertain:
        cell.status = "extraction_uncertain"
        cell.notes.append("word straddles a column boundary")
    return cell


def build_table(words: list[Word], table_id: str, caption: str, page: int,
                min_gap: float | None = None) -> Table:
    rows = group_lines(words)
    sizes = [w.size for w in words if w.size]
    size = sorted(sizes)[len(sizes) // 2] if sizes else 10.0
    gap = min_gap if min_gap is not None else 0.6 * size
    data_idx = [i for i, r in enumerate(rows) if _is_data_row(r, gap)]
    if not data_idx:
        return Table(id=table_id, pages=[page], caption=caption, columns=[], header_rows=[],
                     rows=[], status="not_tabular",
                     notes=["no row where most cells are numbers"])

    first, last = data_idx[0], data_idx[-1]
    body = rows[first:last + 1]
    cols = _column_intervals([rows[i] for i in data_idx], gap)
    n = len(cols)

    # header: rows above the first data row
    header_rows = [_header_texts(r, cols, gap) for r in rows[:first]]
    columns = []
    for i in range(n):
        parts: list[str] = []
        for hr in header_rows:
            if hr[i] and (not parts or parts[-1] != hr[i]):
                parts.append(hr[i])
        columns.append(" / ".join(parts) if parts else f"col{i}")
    if len(set(columns)) != len(columns):
        seen: Counter[str] = Counter()
        for i, c in enumerate(columns):
            seen[c] += 1
            if seen[c] > 1:
                columns[i] = f"{c} [{seen[c]}]"

    table = Table(id=table_id, pages=[page], caption=caption, columns=columns,
                  header_rows=header_rows, rows=[])
    patterns: Counter[tuple[int, ...]] = Counter()
    last_key = ""
    for idx, r in enumerate(body):
        buckets: list[list[Word]] = [[] for _ in range(n)]
        straddle = [False] * n
        for w in r.words:
            hit, crosses = _assign(w, cols)
            buckets[hit[0]].append(w)
            if crosses:
                straddle[hit[0]] = True
        cells = [_make_cell(idx, c, buckets[c], straddle[c]) for c in range(n)]
        key = cells[0].raw if cells[0].raw else ""
        if not key:
            key = f"{last_key} (cont.)" if last_key and not _is_data_row(r, gap) else f"row{idx}"
        last_key = key if not key.endswith("(cont.)") else last_key
        table.rows.append(TableRow(index=idx, key=key, cells=cells, page=page))
        patterns[tuple(i for i, b in enumerate(buckets) if b)] += 1

    common = patterns.most_common(1)[0][0] if patterns else ()
    odd = [row.key for row in table.rows
           if tuple(i for i, c in enumerate(row.cells) if c.raw) != common]
    if odd:
        table.notes.append(f"rows with a different occupied-column pattern: {odd}")
    table.footnotes = [r.text for r in rows[last + 1:]]
    keys = [row.key for row in table.rows]
    if len(set(keys)) != len(keys):
        table.notes.append("duplicate row keys; use row indices to address cells")
    return table


def _words_in(region: BBox, words: list[Word], exclude: BBox | None) -> list[Word]:
    x0, top, x1, bottom = region
    out = []
    for w in words:
        if not (x0 - 1 <= w.bbox[0] and w.bbox[2] <= x1 + 1 and top - 1 <= w.bbox[1]
                and w.bbox[3] <= bottom + 1):
            continue
        if exclude and exclude[1] - 1 <= w.bbox[1] and w.bbox[3] <= exclude[3] + 1:
            continue
        out.append(w)
    return out


def extract_tables(layout: DocumentLayout, located: list[Located]) -> list[Table]:
    """Build every located table; continued parts are appended to the preceding table."""
    tables: list[Table] = []
    by_label: dict[str, Table] = {}
    for loc in located:
        if loc.kind != "table":
            continue
        tid = loc.id
        if loc.region is None:
            tables.append(Table(id=tid, pages=[loc.page], caption=loc.caption, columns=[],
                                header_rows=[], rows=[], status="no_region",
                                notes=loc.notes))
            continue
        page = layout.page(loc.page)
        words = [w for ln in page.lines for w in ln.words]
        part = build_table(_words_in(loc.region, words, loc.caption_bbox), tid, loc.caption,
                           loc.page)
        prev = by_label.get(tid)
        if loc.continued and prev is not None and prev.status == "ok" and part.status == "ok":
            _append_continuation(prev, part)
            continue
        if loc.continued and prev is None:
            part.notes.append("continuation without a preceding part")
        tables.append(part)
        by_label.setdefault(tid, part)
    return tables


def _append_continuation(prev: Table, part: Table) -> None:
    prev.pages.append(part.pages[0])
    if part.n_cols != prev.n_cols:
        prev.notes.append(f"continuation on page {part.pages[0]} has {part.n_cols} columns, "
                          f"expected {prev.n_cols}; rows kept with their own layout")
    offset = len(prev.rows)
    for r in part.rows:
        r.index += offset
        for c in r.cells:
            c.row += offset
        prev.rows.append(r)
    prev.footnotes += part.footnotes
    prev.notes += [f"page {part.pages[0]}: {n}" for n in part.notes]
