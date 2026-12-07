from decimal import Decimal as D

import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from fixtures_pdf import make_pdf, prose_lines

from paperaudit.extract.captions import locate
from paperaudit.extract.layout import analyze_document
from paperaudit.extract.pdf import PdfDocument
from paperaudit.extract.tables import extract_tables

MINUS = "−"


def tables_of(tmp_path, pages):
    path = make_pdf(tmp_path / "doc.pdf", pages)
    with PdfDocument(path) as doc:
        layout = analyze_document(doc)
        return {t.id: t for t in extract_tables(layout, locate(doc, layout))}


def row(y, *cells):
    """cells: (x, text) pairs."""
    return [("text", x, y, t) for x, t in cells]


SIMPLE = [
    *prose_lines(60, 2),
    ("text", 56, 100, "Table 2. Results of the synthetic benchmark."),
    ("line", 56, 108, 400, 108),
    *row(122, (56, "Method"), (200, "PSNR"), (300, "SSIM")),
    ("line", 56, 128, 400, 128),
    *row(142, (56, "A"), (200, "31.20"), (300, "0.912")),
    *row(156, (56, "B"), (200, "32.45"), (300, "0.925")),
    *row(170, (56, "Ours (full)"), (200, f"{MINUS}0.30"), (300, "0.931")),
    ("line", 56, 178, 400, 178),
    ("text", 56, 190, "a Synthetic footnote."),
    *prose_lines(230, 3),
]


def test_simple_table(tmp_path):
    t = tables_of(tmp_path, [SIMPLE])["Table 2"]
    assert t.status == "ok"
    assert t.columns == ["Method", "PSNR", "SSIM"]
    assert [r.key for r in t.rows] == ["A", "B", "Ours (full)"]
    c = t.cell("B", "PSNR")
    assert c.value == D("32.45") and c.decimals == 2 and c.status == "ok" and c.bbox is not None
    assert t.cell("Ours (full)", "PSNR").value == D("-0.30")      # Unicode minus kept
    assert t.footnotes == ["a Synthetic footnote."]
    assert t.notes == []


MULTI = [
    *prose_lines(60, 2),
    ("text", 56, 100, "Table 1: Two datasets, two metrics each."),
    *row(120, (56, "Method"), (196, "Dataset 1"), (336, "Dataset 2")),
    *row(134, (180, "PSNR"), (250, "SSIM"), (320, "PSNR"), (390, "SSIM")),
    *row(150, (56, "A"), (180, "31.20"), (250, "0.912"), (320, "28.10"), (390, "0.850")),
    *row(164, (56, "B"), (180, "32.45"), (250, "0.925"), (320, "29.30"), (390, "0.861")),
    *prose_lines(210, 3),
]


def test_multilevel_header(tmp_path):
    t = tables_of(tmp_path, [MULTI])["Table 1"]
    assert t.columns == ["Method", "Dataset 1 / PSNR", "Dataset 1 / SSIM",
                         "Dataset 2 / PSNR", "Dataset 2 / SSIM"]
    assert t.cell("B", "Dataset 2 / SSIM").value == D("0.861")


def test_empty_cells_and_text_cells(tmp_path):
    page = [
        *prose_lines(60, 2),
        ("text", 56, 100, "Table 5. Synthetic table with gaps."),
        *row(120, (56, "Method"), (200, "Value"), (300, "Note")),
        *row(136, (56, "A"), (200, "1.5"), (300, "ok")),
        *row(150, (56, "B"), (200, "—"), (300, "n/a")),
        *row(164, (56, "C"), (200, "2.5"), (300, "3.5")),
        *prose_lines(210, 3),
    ]
    t = tables_of(tmp_path, [page])["Table 5"]
    assert t.cell("B", "Value").status == "empty"
    assert t.cell("A", "Note").status == "text"
    assert t.cell("C", "Note").value == D("3.5")


def test_two_numbers_in_one_cell_flagged(tmp_path):
    page = [
        *prose_lines(60, 2),
        ("text", 56, 100, "Table 6. Synthetic table with a merged cell."),
        *row(120, (56, "Method"), (200, "X"), (300, "Y")),
        *row(136, (56, "A"), (200, "1.5"), (300, "2.5")),
        *row(150, (56, "B"), (200, "1.6 1.7"), (300, "2.6")),
        *row(164, (56, "C"), (200, "1.8"), (300, "2.8")),
        *prose_lines(210, 3),
    ]
    t = tables_of(tmp_path, [page])["Table 6"]
    cell = t.cell("B", "X")
    assert cell.status == "extraction_uncertain" and cell.value is None
    assert t.cell("A", "X").status == "ok"


def test_continued_table_across_pages(tmp_path):
    p1 = [*prose_lines(60, 2),
          ("text", 56, 100, "Table 4. Long synthetic table."),
          *row(120, (56, "Run"), (200, "Value")),
          *[r for i in range(5) for r in row(136 + 14 * i, (56, f"r{i}"), (200, f"{i}.25"))],
          *prose_lines(230, 3)]
    p2 = [("text", 56, 80, "Table 4 (continued)"),
          *row(100, (56, "Run"), (200, "Value")),
          *[r for i in range(5, 8) for r in row(116 + 14 * (i - 5), (56, f"r{i}"), (200, f"{i}.25"))],
          *prose_lines(200, 3)]
    tables = tables_of(tmp_path, [p1, p2])
    t = tables["Table 4"]
    assert t.pages == [1, 2]
    assert [r.key for r in t.rows] == [f"r{i}" for i in range(8)]
    assert t.cell("r7", "Value").value == D("7.25")


def test_prose_region_is_not_a_table(tmp_path):
    page = [*prose_lines(60, 2),
            ("textb", 56, 100, "Table 9"), ("text", 100, 100, "lists the synthetic settings"),
            ("text", 56, 130, "alpha beta"), ("text", 56, 144, "gamma delta"),
            *prose_lines(170, 3)]
    t = tables_of(tmp_path, [page])["Table 9"]
    assert t.status == "not_tabular" and t.rows == []


def test_irregular_row_noted(tmp_path):
    page = [
        *prose_lines(60, 2),
        ("text", 56, 100, "Table 7. Synthetic table with a short row."),
        *row(120, (56, "Method"), (200, "X"), (300, "Y")),
        *row(136, (56, "A"), (200, "1.5"), (300, "2.5")),
        *row(150, (56, "B"), (200, "1.6")),
        *row(164, (56, "C"), (200, "1.8"), (300, "2.8")),
        *prose_lines(210, 3),
    ]
    t = tables_of(tmp_path, [page])["Table 7"]
    assert any("'B'" in n for n in t.notes)
