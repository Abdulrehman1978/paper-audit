"""Synthetic regression tests for problems first seen on real papers in the private gold set.

Each test reproduces one failure mode with made-up content, so the fix stays covered even though
the gold set itself is not in the repository.
"""

from decimal import Decimal as D

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from fixtures_pdf import make_pdf, prose_lines, two_column_page

from paperaudit.extract.captions import locate
from paperaudit.extract.layout import analyze_document, group_lines
from paperaudit.extract.pdf import PdfDocument
from paperaudit.extract.tables import extract_tables


def tables(tmp_path, pages):
    path = make_pdf(tmp_path / "doc.pdf", pages)
    with PdfDocument(path) as doc:
        layout = analyze_document(doc)
        located = locate(doc, layout)
        return {t.id: t for t in extract_tables(layout, located, doc)}, located, layout


def row(y, *cells):
    return [("text", x, y, t) for x, t in cells]


# ── subscripts used to form rows of their own and shift every following row ──

def test_subscripts_stay_on_their_row(tmp_path):
    page = [*prose_lines(60, 2),
            ("text", 56, 100, "Table 1. Synthetic coefficients."),
            ("line", 56, 106, 400, 106),
            ("text", 56, 120, "Name"), ("text", 200, 120, "Value"),
            ("line", 56, 126, 400, 126)]
    for i, (name, val) in enumerate([("a", "0.53"), ("b", "1.41"), ("c", "-0.07")]):
        y = 140 + 14 * i
        page += [("text", 56, y, name), ("texts", 62, y + 2.5, str(i), 7), ("text", 200, y, val)]
    page += [("line", 56, 182, 400, 182), *prose_lines(220, 3)]
    t = tables(tmp_path, [page])[0]["Table 1"]
    assert len(t.rows) == 3
    assert [r.cells[1].value for r in t.rows] == [D("0.53"), D("1.41"), D("-0.07")]


def test_group_lines_attaches_superscript():
    from paperaudit.extract.pdf import Word
    base = [Word("x", 1, (50, 100, 56, 110), size=10), Word("=", 1, (60, 100, 66, 110), size=10)]
    sup = [Word("2", 1, (56, 96, 60, 103), size=7)]
    assert len(group_lines(base + sup)) == 1


# ── parameter tables: a rule under the header defines the body even if few cells are numbers ──

def test_rule_delimited_parameter_table(tmp_path):
    page = [*prose_lines(60, 2),
            ("text", 56, 100, "Table 2. Synthetic settings."),
            ("hcurve", 56, 106, 420),
            *row(120, (56, "Parameter"), (200, "Symbol"), (300, "Value")),
            ("hcurve", 56, 126, 420),
            *row(140, (56, "Dimensionality"), (200, "-"), (300, "two")),
            *row(154, (56, "Thickness"), (200, "d"), (300, "220 nm")),
            *row(168, (56, "Material"), (200, "m"), (300, "silicon")),
            ("hcurve", 56, 176, 420),
            *prose_lines(220, 3)]
    t = tables(tmp_path, [page])[0]["Table 2"]
    assert t.status == "ok"
    assert [r.key for r in t.rows] == ["Dimensionality", "Thickness", "Material"]
    assert t.cell("Thickness", "Value").value == D("220")


# ── group labels printed once per group ──

def test_group_labels_filled_down(tmp_path):
    page = [*prose_lines(60, 2),
            ("text", 56, 100, "Table 3. Synthetic grouped rows."),
            *row(120, (56, "Temp"), (150, "Sample"), (260, "Strength")),
            *row(136, (56, "RT"), (150, "A"), (260, "102.2")),
            *row(150, (150, "B"), (260, "100.7")),
            *row(164, (56, "1200"), (150, "A"), (260, "245.2")),
            *row(178, (150, "B"), (260, "163.4")),
            *prose_lines(220, 3)]
    t = tables(tmp_path, [page])[0]["Table 3"]
    assert [r.cells[0].raw for r in t.rows] == ["RT", "RT", "1200", "1200"]
    assert any("filled down" in n for n in t.rows[1].cells[0].notes)
    assert t.rows[3].cells[2].value == D("163.4")


def test_empty_value_cells_are_never_filled(tmp_path):
    page = [*prose_lines(60, 2),
            ("text", 56, 100, "Table 4. Synthetic missing values."),
            *row(120, (56, "Run"), (200, "X"), (300, "Y")),
            *row(136, (56, "r1"), (200, "1.5"), (300, "2.5")),
            *row(150, (56, "r2"), (200, "1.6")),
            *row(164, (56, "r3"), (200, "1.7"), (300, "2.7")),
            *prose_lines(220, 3)]
    t = tables(tmp_path, [page])[0]["Table 4"]
    assert t.cell("r2", "Y").raw == "" and t.cell("r2", "Y").value is None


# ── vertically merged text cells ──

def test_vertically_merged_text_cell_shared(tmp_path):
    page = [*prose_lines(60, 2),
            ("text", 56, 100, "Table 5. Synthetic merged cells."),
            *row(120, (56, "Name"), (160, "Type"), (260, "A"), (340, "B")),
            *row(136, (56, "p"), (160, "DG"), (260, "1.0"), (340, "2.0")),
            *row(150, (56, "q"), (260, "1.5"), (340, "2.5")),
            *row(157, (160, "TO")),
            *row(164, (56, "r"), (260, "1.7"), (340, "2.7")),
            *prose_lines(220, 3)]
    t = tables(tmp_path, [page])[0]["Table 5"]
    assert [r.key for r in t.rows] == ["p", "q", "r"]
    assert t.cell("q", "Type").raw == "TO" and t.cell("r", "Type").raw == "TO"


# ── safety gates: never report values confidently when the structure is unreliable ──

def test_offset_numeric_fragments_make_table_uncertain(tmp_path):
    page = [*prose_lines(60, 2),
            ("text", 56, 100, "Table 6. Synthetic offset column."),
            *row(120, (56, "Run"), (140, "X"), (220, "Y"), (300, "Z"), (380, "W"))]
    for i in range(4):
        y = 136 + 20 * i
        page += row(y, (56, f"r{i}"), (140, f"{i}.1"), (220, f"{i}.2"), (300, f"{i}.3"))
        page += row(y + 10, (380, f"{i}.9"))        # W printed half a row lower
    page += prose_lines(240, 3)
    t = tables(tmp_path, [page])[0]["Table 6"]
    assert any("unreliable" in n for n in t.notes)
    assert all(c.status != "ok" for r in t.rows for c in r.cells if c.raw)


def test_spaced_decimal_point_joined(tmp_path):
    page = [*prose_lines(60, 2),
            ("text", 56, 100, "Table 7. Synthetic letter-spaced values."),
            *row(120, (56, "Run"), (200, "IL")),
            *row(136, (56, "a"), (200, "0.29")),
            *row(150, (56, "b"), (200, "0 . 15")),
            *prose_lines(200, 3)]
    t = tables(tmp_path, [page])[0]["Table 7"]
    cell = t.cell("b", "IL")
    assert cell.value == D("0.15") and any("decimal point" in n for n in cell.notes)


# ── captions ──

def test_caption_continuation_spanning_columns(tmp_path):
    page = [*two_column_page(6, top=80),
            ("textb", 56, 200, "Table 8"),
            ("text", 56, 210, "Synthetic full width caption line continuing the table title."),
            *row(226, (56, "Run"), (200, "X"), (340, "Y"), (480, "Z")),
            *row(240, (56, "r1"), (200, "1.5"), (340, "2.5"), (480, "3.5")),
            *row(254, (56, "r2"), (200, "1.6"), (340, "2.6"), (480, "3.6")),
            *two_column_page(6, top=300)]
    ts, located, _ = tables(tmp_path, [page])
    loc = next(x for x in located if x.id == "Table 8")
    assert "continuing the table title" in loc.caption
    t = ts["Table 8"]
    assert t.columns[0] == "Run" and [r.key for r in t.rows] == ["r1", "r2"]


def test_sentence_starting_with_label_loses_to_real_caption(tmp_path):
    p1 = [*prose_lines(60, 3),
          ("text", 56, 110, "Table 1. The synthetic source illuminates the target at an angle."),
          *prose_lines(124, 3)]
    p2 = [*prose_lines(60, 2),
          ("textb", 56, 100, "Table 1. Main synthetic parameters"),
          ("line", 56, 106, 400, 106),
          *row(120, (56, "Name"), (200, "Value")),
          ("line", 56, 126, 400, 126),
          *row(140, (56, "x"), (200, "1.5")),
          *row(154, (56, "y"), (200, "2.5")),
          ("line", 56, 160, 400, 160),
          *prose_lines(200, 3)]
    _, located, _ = tables(tmp_path, [p1, p2])
    t1 = [x for x in located if x.id == "Table 1"]
    assert len(t1) == 1 and t1[0].page == 2
    assert any("running text" in n for n in t1[0].notes)


def test_offpage_text_ignored_with_note(tmp_path):
    page = [*prose_lines(60, 3), ("text", 56, -200, "Table 9. Hidden caption outside the page.")]
    _, located, layout = tables(tmp_path, [page])
    assert not [x for x in located if x.id == "Table 9"]
    assert any("outside the visible page" in n for n in layout.page(1).notes)
