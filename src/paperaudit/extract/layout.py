"""Page layout analysis (task EXT-02).

Problems this module addresses (all observed in manual audits):

* **Column interleaving** — naive extraction of a two-column page reads across both columns, so a
  table row in the left column is glued to reference text in the right column.
* **Running elements** — headers, footers and review watermarks ("… FOR PEER REVIEW") repeat on
  every page and pollute body text and number searches.
* **Duplicate text layers** — some review PDFs carry a second copy of the text at the same
  position; every number then appears twice.
* **Repeated image objects** — journal logos and headers are the same image on every page and
  produce false "duplicate image" hits.

Algorithm (deterministic, geometry only):

1. Group upright words into lines by vertical position.
2. Search the central band of the page (30–70 % of the width) for a vertical gutter that few words
   cross. It is accepted as a two-column gutter only if both sides carry substantial text and few
   lines cross it.
3. Lines that cross the gutter are *full-width* (titles, wide tables, wide captions). They split
   the page into vertical segments; inside each segment the left column is read before the right.

Limitations: a wide table whose cells happen to leave the gutter empty is read as two columns.
Table reconstruction (EXT-03) works on regions and does not rely on this reading order; the
``notes`` of a page flag numeric-heavy two-column stretches for review.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import pairwise

from .pdf import BBox, Char, ImageObject, PdfDocument, Word

GUTTER_SEARCH = (0.30, 0.70)      # fraction of page width searched for a gutter
MIN_GUTTER_WIDTH = 6.0            # points
MIN_SIDE_FRACTION = 0.20          # each side must hold at least this share of body words
MAX_CROSSING_LINE_FRACTION = 0.25 # more crossing lines than this → single column
MIN_LINES_PER_SIDE = 4
RUNNING_MIN_PAGE_FRACTION = 0.5   # appears on at least half the pages (and on ≥ 2 pages)
DUP_GLYPH_FRACTION = 0.2          # share of glyphs drawn twice at the same spot
RUNNING_BAND = 0.15               # running elements live in the top/bottom 15 % of a page


@dataclass
class Line:
    words: list[Word]
    column: int | None = None     # 0 = left, 1 = right, None = full width / single column

    @property
    def bbox(self) -> BBox:
        return (min(w.bbox[0] for w in self.words), min(w.bbox[1] for w in self.words),
                max(w.bbox[2] for w in self.words), max(w.bbox[3] for w in self.words))

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def page(self) -> int:
        return self.words[0].page


@dataclass
class PageLayout:
    page: int
    width: float
    height: float
    gutter: tuple[float, float] | None
    lines: list[Line]                         # body lines in reading order
    running: list[Line] = field(default_factory=list)
    duplicate_glyph_fraction: float = 0.0
    notes: list[str] = field(default_factory=list)

    @property
    def n_columns(self) -> int:
        return 2 if self.gutter else 1

    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


@dataclass
class DocumentLayout:
    pages: list[PageLayout]
    running_keys: set[tuple[str, int]]
    repeated_images: dict[str, list[int]]     # stream hash → pages where it appears

    def page(self, number: int) -> PageLayout:
        return self.pages[number - 1]


# ───────────────────────────── line grouping ─────────────────────────────

def group_lines(words: list[Word]) -> list[Line]:
    """Group words into lines by vertical overlap; words inside a line are sorted by x."""
    lines: list[list[Word]] = []
    for w in sorted((w for w in words if w.upright), key=lambda w: (w.bbox[1], w.bbox[0])):
        if lines:
            last = lines[-1]
            ref_top = sum(x.bbox[1] for x in last) / len(last)
            tol = max(1.5, 0.3 * (w.size or 10.0))
            if abs(w.bbox[1] - ref_top) <= tol:
                last.append(w)
                continue
        lines.append([w])
    return [Line(sorted(ws, key=lambda w: w.bbox[0])) for ws in _attach_scripts(lines)]


SCRIPT_SIZE_RATIO = 0.85     # a sub/superscript is at most this fraction of its base line's size
SCRIPT_CENTRE_RATIO = 0.6    # ... and its centre lies within this fraction of the base line height


def _median_size(ws: list[Word]) -> float:
    sizes = sorted(w.size for w in ws if w.size)
    return sizes[len(sizes) // 2] if sizes else 0.0


def _attach_scripts(lines: list[list[Word]]) -> list[list[Word]]:
    """Merge lines made only of sub/superscripts into the line they belong to.

    Sub- and superscripts sit about a third of a line above or below the baseline, so grouping by
    vertical position puts them on lines of their own ("a" / "0" for a₀, "TiO" / "2" for TiO₂).
    In tables that shifts every following row. A line is attached to the nearest neighbouring line
    whose font is clearly larger and whose vertical centre is close. Size is compared with the
    neighbour, not with the page, because whole tables are often set in a smaller font.
    """
    if len(lines) < 2:
        return lines

    def span(ws: list[Word]) -> tuple[float, float]:
        return min(w.bbox[1] for w in ws), max(w.bbox[3] for w in ws)

    merged = True
    while merged:
        merged = False
        for i, small in enumerate(lines):
            s_size = max((w.size or 0.0) for w in small)
            if s_size <= 0:
                continue
            s_top, s_bottom = span(small)
            s_centre = (s_top + s_bottom) / 2
            best, best_d = None, float("inf")
            for j in (i - 1, i + 1):
                if not 0 <= j < len(lines):
                    continue
                base = lines[j]
                b_size = _median_size(base)
                b_top, b_bottom = span(base)
                height = b_bottom - b_top
                d = abs(s_centre - (b_top + b_bottom) / 2)
                if s_size <= SCRIPT_SIZE_RATIO * b_size and d <= SCRIPT_CENTRE_RATIO * height \
                        and d < best_d:
                    best, best_d = j, d
            if best is not None:
                lines[best] = lines[best] + small
                del lines[i]
                merged = True
                break
    return lines


def _split_by_gutter(line: Line, gutter: tuple[float, float]) -> list[Line]:
    """Split a non-crossing line into its left and right parts."""
    mid = (gutter[0] + gutter[1]) / 2
    left = [w for w in line.words if w.bbox[2] <= mid]
    right = [w for w in line.words if w.bbox[0] >= mid]
    out = []
    if left:
        out.append(Line(left, column=0))
    if right:
        out.append(Line(right, column=1))
    return out


def blocks(line: Line, x: float) -> bool:
    """True if ``line`` prevents a column gutter at ``x``.

    A line blocks ``x`` when ``x`` falls on one of its words, or in a gap between two of its
    words that is narrower than a gutter (an ordinary word space, e.g. inside a full-width title).
    """
    ws = line.words
    if x < ws[0].bbox[0] or x > ws[-1].bbox[2]:
        return False
    for w in ws:
        if w.bbox[0] <= x <= w.bbox[2]:
            return True
    for a, b in pairwise(ws):
        if a.bbox[2] < x < b.bbox[0]:
            return (b.bbox[0] - a.bbox[2]) < MIN_GUTTER_WIDTH
    return False


def _crosses(line: Line, gutter: tuple[float, float]) -> bool:
    return blocks(line, (gutter[0] + gutter[1]) / 2)


# ───────────────────────────── gutter detection ─────────────────────────────

def find_gutter(words: list[Word], width: float) -> tuple[float, float] | None:
    body = [w for w in words if w.upright]
    if len(body) < 2 * MIN_LINES_PER_SIDE:
        return None
    lines = group_lines(body)
    lo, hi = int(width * GUTTER_SEARCH[0]), int(width * GUTTER_SEARCH[1])
    profile = [sum(blocks(line, x) for line in lines) for x in range(lo, hi + 1)]
    best = min(profile)
    runs, start = [], None
    for i, c in enumerate([*profile, best + 1]):
        if c == best and start is None:
            start = i
        elif c != best and start is not None:
            runs.append((start, i - 1))
            start = None
    s, e = max(runs, key=lambda r: r[1] - r[0])
    mid = lo + (s + e) / 2

    open_lines = [line for line in lines if not blocks(line, mid)]
    left_edges = [w.bbox[2] for line in open_lines for w in line.words if w.bbox[2] <= mid]
    right_edges = [w.bbox[0] for line in open_lines for w in line.words if w.bbox[0] >= mid]
    if not left_edges or not right_edges:
        return None
    g0, g1 = max(left_edges), min(right_edges)
    if g1 - g0 < MIN_GUTTER_WIDTH:
        return None

    parts = [p for line in open_lines for p in _split_by_gutter(line, (g0, g1))]
    n_left = sum(len(p.words) for p in parts if p.column == 0)
    n_right = sum(len(p.words) for p in parts if p.column == 1)
    if min(n_left, n_right) < MIN_SIDE_FRACTION * len(body):
        return None
    if min(sum(p.column == 0 for p in parts), sum(p.column == 1 for p in parts)) < MIN_LINES_PER_SIDE:
        return None
    if best > MAX_CROSSING_LINE_FRACTION * len(lines):
        return None
    return (g0, g1)


# ───────────────────────────── reading order ─────────────────────────────

def reading_order(lines: list[Line], gutter: tuple[float, float] | None) -> list[Line]:
    if gutter is None:
        for line in lines:
            line.column = None
        return sorted(lines, key=lambda line: line.bbox[1])

    full = sorted((line for line in lines if _crosses(line, gutter)), key=lambda x: x.bbox[1])
    parts = [p for line in lines if not _crosses(line, gutter) for p in _split_by_gutter(line, gutter)]
    for line in full:
        line.column = None

    ordered: list[Line] = []
    boundaries = [line.bbox[1] for line in full] + [float("inf")]
    prev = float("-inf")
    for i, bound in enumerate(boundaries):
        segment = [p for p in parts if prev <= p.bbox[1] < bound]
        for col in (0, 1):
            ordered += sorted((p for p in segment if p.column == col), key=lambda p: p.bbox[1])
        if i < len(full):
            ordered.append(full[i])
            prev = bound
    return ordered


def naive_order(lines: list[Line]) -> list[Line]:
    """What a layout-unaware extractor produces: one line per baseline across the whole page."""
    return sorted(lines, key=lambda line: line.bbox[1])


# ───────────────────────────── cross-page signals ─────────────────────────────

_DIGITS = re.compile(r"\d+")


def in_running_band(line: Line, page_height: float) -> bool:
    _, top, _, bottom = line.bbox
    return top < RUNNING_BAND * page_height or bottom > (1 - RUNNING_BAND) * page_height


def running_key(line: Line, page_height: float) -> tuple[str, int]:
    """Key that is stable across pages: digits normalised (page numbers), position bucketed."""
    text = _DIGITS.sub("#", line.text.strip().lower())
    return (text, round(line.bbox[1] / page_height * 50))


def duplicate_glyph_fraction(chars: list[Char]) -> float:
    if not chars:
        return 0.0
    counts = Counter((c.text, round(c.bbox[0], 1), round(c.bbox[1], 1)) for c in chars
                     if not c.text.isspace())
    total = sum(counts.values())
    dup = sum(n - 1 for n in counts.values() if n > 1)
    return dup / total if total else 0.0


def repeated_images(objs: list[ImageObject], n_pages: int) -> dict[str, list[int]]:
    pages_by_hash: dict[str, set[int]] = defaultdict(set)
    for o in objs:
        if o.stream_sha256:
            pages_by_hash[o.stream_sha256].add(o.page)
    need = max(2, RUNNING_MIN_PAGE_FRACTION * n_pages)
    return {h: sorted(p) for h, p in pages_by_hash.items() if len(p) >= need}


# ───────────────────────────── public entry points ─────────────────────────────

def analyze_page(words: list[Word], width: float, height: float, page: int,
                 chars: list[Char] | None = None,
                 running_keys: set[tuple[str, int]] | None = None) -> PageLayout:
    """Analyse one page. Pass words built with ``dedupe=True`` if the page has a duplicate layer."""
    notes: list[str] = []
    dup = duplicate_glyph_fraction(chars or [])
    if dup >= DUP_GLYPH_FRACTION:
        notes.append(f"{dup:.0%} of glyphs are drawn twice at the same position "
                     "(duplicate text layer); duplicates removed")

    lines = group_lines(words)
    running = []
    if running_keys:
        is_running = [in_running_band(ln, height) and running_key(ln, height) in running_keys
                      for ln in lines]
        running = [ln for ln, r in zip(lines, is_running, strict=True) if r]
        lines = [ln for ln, r in zip(lines, is_running, strict=True) if not r]

    body_words = [w for ln in lines for w in ln.words]
    gutter = find_gutter(body_words, width)
    ordered = reading_order(lines, gutter)
    if gutter:
        notes.append("two-column layout; naive extraction would interleave columns")
        numeric = [ln for ln in ordered if ln.column is not None and
                   sum(bool(_DIGITS.search(w.text)) for w in ln.words) >= 0.6 * len(ln.words)]
        if len(numeric) >= 6:
            notes.append("numeric-heavy lines inside columns: check for a wide table "
                         "split at the gutter")
    return PageLayout(page=page, width=width, height=height, gutter=gutter, lines=ordered,
                      running=running, duplicate_glyph_fraction=dup, notes=notes)


def analyze_document(doc: PdfDocument) -> DocumentLayout:
    chars_by_page = {p: doc.chars(p) for p in range(1, doc.n_pages + 1)}
    words_by_page = {
        p: doc.words(p, dedupe=duplicate_glyph_fraction(chars_by_page[p]) >= DUP_GLYPH_FRACTION)
        for p in range(1, doc.n_pages + 1)
    }
    sizes = {p: doc.page_size(p) for p in range(1, doc.n_pages + 1)}

    # running elements: identical (normalised) lines at the same height on many pages
    pages_by_key: dict[tuple[str, int], set[int]] = defaultdict(set)
    for p, words in words_by_page.items():
        for line in group_lines(words):
            if in_running_band(line, sizes[p][1]):
                pages_by_key[running_key(line, sizes[p][1])].add(p)
    need = max(2, RUNNING_MIN_PAGE_FRACTION * doc.n_pages)
    running_keys = {k for k, pages in pages_by_key.items() if len(pages) >= need and k[0]}

    pages = [analyze_page(words_by_page[p], sizes[p][0], sizes[p][1], p,
                          chars=chars_by_page[p], running_keys=running_keys)
             for p in range(1, doc.n_pages + 1)]
    for pl in pages:
        hidden = doc.offpage_words.get(pl.page, 0)
        if hidden:
            pl.notes.append(f"{hidden} words lie outside the visible page area and were ignored "
                            "(hidden text; worth a look)")
    images = [o for p in range(1, doc.n_pages + 1) for o in doc.image_objects(p)]
    return DocumentLayout(pages=pages, running_keys=running_keys,
                          repeated_images=repeated_images(images, doc.n_pages))
