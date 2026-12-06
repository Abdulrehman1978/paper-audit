import pytest

pytest.importorskip("pdfplumber")
pytest.importorskip("pypdfium2")
pytest.importorskip("reportlab")

from fixtures_pdf import A4, make_text_pdf

from paperaudit.extract.pdf import (
    PdfDocument,
    assess_text,
    bbox_to_pixels,
    render_name,
    sha256_file,
)


@pytest.fixture
def two_page_pdf(tmp_path):
    return make_text_pdf(tmp_path / "doc.pdf", [
        [(72, 100, "Table 1 Results"), (72, 120, "Ours 72.15 2.104")],
        [(300, 400, "Second page")],
    ])


def test_words_have_one_based_pages_and_top_left_bboxes(two_page_pdf):
    with PdfDocument(two_page_pdf) as doc:
        assert doc.n_pages == 2
        words = doc.words(1)
        texts = [w.text for w in words]
        assert texts == ["Table", "1", "Results", "Ours", "72.15", "2.104"]
        ours = words[3]
        assert ours.page == 1
        x0, top, _x1, bottom = ours.bbox
        assert x0 == pytest.approx(72, abs=0.5)
        # baseline at 120 pt from top; glyph box lies just above it
        assert 105 < top < 120 and 118 < bottom < 125
        assert ours.size == pytest.approx(10)
        assert [w.text for w in doc.words(2)] == ["Second", "page"]


def test_page_range_is_checked(two_page_pdf):
    with PdfDocument(two_page_pdf) as doc:
        with pytest.raises(IndexError):
            doc.words(0)
        with pytest.raises(IndexError):
            doc.words(3)


def test_render_dimensions_and_deterministic_name(two_page_pdf, tmp_path):
    with PdfDocument(two_page_pdf) as doc:
        out = doc.render(2, 144, tmp_path / "renders")
    assert out.name == "p0002@144dpi.png"
    from PIL import Image
    w, h = Image.open(out).size
    assert w == round(A4[0] * 2) and abs(h - A4[1] * 2) <= 1


def test_render_names_sort_in_page_order():
    names = [render_name(p, 144) for p in (1, 2, 9, 10, 11, 100)]
    assert names == sorted(names)
    with pytest.raises(ValueError):
        render_name(0, 144)


def test_bbox_to_pixels():
    assert bbox_to_pixels((72, 36, 144, 72), 144) == (144, 72, 288, 144)


def test_word_bbox_lands_on_ink(two_page_pdf, tmp_path):
    """The pixel box computed from a word bbox must contain dark pixels in the rendering."""
    from PIL import Image
    with PdfDocument(two_page_pdf) as doc:
        word = next(w for w in doc.words(1) if w.text == "72.15")
        img = Image.open(doc.render(1, 144, tmp_path)).convert("L")
    crop = img.crop(bbox_to_pixels(word.bbox, 144))
    assert crop.getextrema()[0] < 100          # ink inside the box
    blank = img.crop(bbox_to_pixels((400, 700, 450, 720), 144))
    assert blank.getextrema()[0] > 200         # nothing where no text was drawn


def test_sha256_stable(two_page_pdf):
    assert sha256_file(two_page_pdf) == sha256_file(two_page_pdf)
    with PdfDocument(two_page_pdf) as doc:
        assert doc.sha256 == sha256_file(two_page_pdf)


def test_text_quality_flags():
    assert not assess_text("normal text 1.2", 1).suspicious
    q = assess_text("x\x02yz�", 1)
    assert q.n_control == 1 and q.n_private_use == 1 and q.n_replacement == 1
    assert "no text layer" in assess_text("", 3).notes[0]


def test_text_quality_on_real_pdf(two_page_pdf):
    with PdfDocument(two_page_pdf) as doc:
        assert not doc.text_quality(1).suspicious
