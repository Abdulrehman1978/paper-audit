import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("reportlab")

from fixtures_pdf import make_pdf, two_column_page

from paperaudit.extract.layout import analyze_document, naive_order
from paperaudit.extract.pdf import PdfDocument

TITLE = "A Synthetic Title Spanning The Full Width Of The Page For Layout Testing Purposes Only"
SINGLE = ("This single column paragraph has many words that run straight across the middle "
          "of the page")


def layout_of(tmp_path, pages):
    path = make_pdf(tmp_path / "doc.pdf", pages)
    with PdfDocument(path) as doc:
        return analyze_document(doc)


# ── positives: two columns are detected and read column by column ──

def test_two_columns_read_left_then_right(tmp_path):
    page = [("text", 56, 80, TITLE), *two_column_page(12)]
    lay = layout_of(tmp_path, [page]).page(1)
    assert lay.n_columns == 2
    g0, g1 = lay.gutter
    assert 200 < g0 < 240 and 305 < g1 <= 310.5   # end of left text … start of right column
    texts = [ln.text for ln in lay.lines]
    assert texts[0] == TITLE
    assert texts[1].startswith("left column line 0")
    assert texts[12].startswith("left column line 11")
    assert texts[13].startswith("right column line 0")
    assert any("interleave" in n for n in lay.notes)


def test_naive_order_would_interleave(tmp_path):
    lay = layout_of(tmp_path, [two_column_page(12)]).page(1)
    from paperaudit.extract.layout import group_lines
    words = [w for ln in lay.lines for w in ln.words]
    first = naive_order(group_lines(words))[0].text
    assert "left column line 0" in first and "right column line 0" in first


def test_table_row_not_glued_to_reference(tmp_path):
    page = two_column_page(10)
    page.append(("text", 56, 300, "Ours 72.15 2.104 1.52"))
    page.append(("text", 310, 300, "[12] A. Synthetic, J. Test. 3, 45 (2001)"))
    lay = layout_of(tmp_path, [page]).page(1)
    lines = [ln.text for ln in lay.lines]
    assert "Ours 72.15 2.104 1.52" in lines
    assert "[12] A. Synthetic, J. Test. 3, 45 (2001)" in lines


def test_full_width_table_splits_segments(tmp_path):
    page = [*two_column_page(6, top=120)]
    wide = "Table 1 Method A 12.5 13.7 14.2 15.9 Method B 11.1 12.0 13.3 14.8 Method C 10.2 11.9"
    page.append(("text", 56, 230, wide))
    page += two_column_page(6, top=260, left="lower-left", right="lower-right")
    lay = layout_of(tmp_path, [page]).page(1)
    texts = [ln.text for ln in lay.lines]
    i_table = texts.index(wide)
    assert all(t.startswith(("left", "right")) for t in texts[:i_table])
    assert texts[i_table - 1].startswith("right column line 5")
    assert texts[i_table + 1].startswith("lower-left column line 0")
    assert texts[-1].startswith("lower-right column line 5")


# ── negatives: single column stays single column ──

def test_single_column_has_no_gutter(tmp_path):
    page = [("text", 56, 120 + 14 * i, SINGLE) for i in range(20)]
    lay = layout_of(tmp_path, [page]).page(1)
    assert lay.gutter is None and lay.n_columns == 1
    assert [ln.text for ln in lay.lines] == [SINGLE] * 20


def test_too_few_lines_no_gutter(tmp_path):
    lay = layout_of(tmp_path, [two_column_page(2)]).page(1)
    assert lay.gutter is None


# ── running headers / footers ──

def test_running_header_and_footer_removed(tmp_path):
    pages = []
    for p in range(1, 5):
        pages.append([
            ("text", 56, 40, f"Synthetic Journal of Tests 7 (2001) {p}"),
            ("text", 56, 400, "Results"),                      # same text, mid-page: keep
            ("text", 56, 420 + p, f"body text unique to page {p}"),
            ("text", 280, 810, f"Page {p} of 4"),
        ])
    lay = layout_of(tmp_path, pages)
    for p in range(1, 5):
        body = [ln.text for ln in lay.page(p).lines]
        running = [ln.text for ln in lay.page(p).running]
        assert body == ["Results", f"body text unique to page {p}"]
        assert running == [f"Synthetic Journal of Tests 7 (2001) {p}", f"Page {p} of 4"]


def test_single_page_has_no_running_elements(tmp_path):
    lay = layout_of(tmp_path, [[("text", 56, 40, "Header"), ("text", 56, 200, "Body")]])
    assert lay.page(1).running == []


def test_review_watermark_removed(tmp_path):
    pages = [[("text", 200, 30, "Sensors 2001, 1, x FOR PEER REVIEW"),
              ("text", 56, 300, f"content {p}")] for p in range(3)]
    lay = layout_of(tmp_path, pages)
    assert all(ln.text.startswith("content") for p in range(1, 4) for ln in lay.page(p).lines)


# ── duplicate text layer ──

def test_duplicate_text_layer_detected_and_removed(tmp_path):
    page = [("text2", 56, 120 + 14 * i, f"value {i} = 12.{i}5") for i in range(10)]
    lay = layout_of(tmp_path, [page]).page(1)
    assert lay.duplicate_glyph_fraction > 0.4
    assert any("duplicate text layer" in n for n in lay.notes)
    assert [ln.text for ln in lay.lines] == [f"value {i} = 12.{i}5" for i in range(10)]


def test_normal_text_has_no_duplicate_layer(tmp_path):
    lay = layout_of(tmp_path, [two_column_page(8)]).page(1)
    assert lay.duplicate_glyph_fraction == 0.0


# ── repeated images (logos) ──

def test_repeated_logo_found_but_unique_image_not(tmp_path):
    logo = ("image", 40, 20, 60, 20, (10, 20, 200))
    pages = [[logo, ("text", 56, 300, "a")],
             [logo, ("text", 56, 300, "b"), ("image", 100, 400, 100, 80, (200, 30, 30))],
             [logo, ("text", 56, 300, "c")]]
    lay = layout_of(tmp_path, pages)
    assert len(lay.repeated_images) == 1
    assert next(iter(lay.repeated_images.values())) == [1, 2, 3]
