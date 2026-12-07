import numpy as np
import pytest

pytest.importorskip("pypdfium2")
pytest.importorskip("reportlab")

from fixtures_pdf import make_pdf, prose_lines
from PIL import Image

from paperaudit.extract.captions import locate
from paperaudit.extract.images import extract_images, hamming, phash, similar_pairs
from paperaudit.extract.layout import analyze_document
from paperaudit.extract.pdf import PdfDocument


def noise(seed: int, size=(96, 72)) -> Image.Image:
    """A smooth random 'micrograph': low-frequency structure so pHash is stable."""
    rng = np.random.default_rng(seed)
    small = rng.integers(0, 255, (6, 8, 3), dtype=np.uint8)
    return Image.fromarray(small).resize(size, Image.Resampling.BICUBIC)


IMAGES = {
    "A": noise(1),
    "A_mirror": noise(1).transpose(Image.Transpose.FLIP_LEFT_RIGHT),
    "A_small": noise(1).resize((64, 48), Image.Resampling.LANCZOS),
    "B": noise(2),
    "logo": Image.new("RGB", (40, 16), (10, 40, 160)),
    "dot": Image.new("RGB", (6, 6), (0, 0, 0)),
}

PAGES = [
    [("pil", 40, 20, 50, 20, "logo"), *prose_lines(80, 3),
     ("pil", 100, 160, 200, 150, "A"),
     ("text", 56, 330, "Fig. 1. Synthetic micrograph."),
     *prose_lines(360, 3),
     ("pil", 500, 500, 6, 6, "dot")],
    [("pil", 40, 20, 50, 20, "logo"), *prose_lines(80, 3),
     ("pil", 100, 160, 120, 90, "A"),            # same pixels, smaller on the page
     ("pil", 300, 160, 120, 90, "A_mirror"),
     ("pil", 100, 300, 120, 90, "A_small"),
     ("pil", 300, 300, 120, 90, "B")],
    [("pil", 40, 20, 50, 20, "logo"), *prose_lines(80, 3)],
]


@pytest.fixture(scope="module")
def records(tmp_path_factory):
    path = make_pdf(tmp_path_factory.mktemp("img") / "doc.pdf", PAGES, pil_images=IMAGES)
    with PdfDocument(path) as doc:
        layout = analyze_document(doc)
        located = locate(doc, layout)
    return extract_images(path, located)


def find(records, page, x, y):
    return next(r for r in records
                if r.page == page and abs(r.bbox[0] - x) < 1 and abs(r.bbox[1] - y) < 1)


def test_roles(records):
    logos = [r for r in records if r.role == "logo"]
    assert len(logos) == 3                                   # repeated on every page
    assert find(records, 1, 500, 500).role == "decorative"        # 6×6 px
    assert find(records, 1, 100, 160).role == "content"


def test_bbox_in_top_left_points(records):
    r = find(records, 1, 100, 160)
    assert r.bbox == pytest.approx((100, 160, 300, 310), abs=0.5)


def test_figure_association(records):
    assert find(records, 1, 100, 160).figure_id == "Fig. 1"
    assert find(records, 2, 300, 300).figure_id is None


def test_same_pixels_at_different_display_size_are_exact(records):
    pairs = similar_pairs(list(records))
    a1, a2 = find(records, 1, 100, 160).id, find(records, 2, 100, 160).id
    exact = {(p.a, p.b) for p in pairs if p.exact}
    assert (a1, a2) in exact


def test_mirrored_copy_found_with_orientation(records):
    pairs = similar_pairs(list(records))
    a1, mirror = find(records, 1, 100, 160).id, find(records, 2, 300, 160).id
    hit = next(p for p in pairs if {p.a, p.b} == {a1, mirror})
    assert not hit.exact and hit.orientation == "flip_h" and hit.distance <= 2


def test_rescaled_copy_is_near(records):
    pairs = similar_pairs(list(records))
    a1, small = find(records, 1, 100, 160).id, find(records, 2, 100, 300).id
    hit = next(p for p in pairs if {p.a, p.b} == {a1, small})
    assert not hit.exact and hit.distance <= 4


def test_different_image_not_paired(records):
    pairs = similar_pairs(list(records))
    a1 = find(records, 1, 100, 160).id
    b = find(records, 2, 300, 300).id
    assert not any({p.a, p.b} == {a1, b} for p in pairs)


def test_logos_excluded_from_pairs_by_default(records):
    logo_ids = {r.id for r in records if r.role == "logo"}
    assert not any(p.a in logo_ids or p.b in logo_ids for p in similar_pairs(list(records)))


def test_phash_properties():
    a, b = noise(5), noise(6)
    assert hamming(phash(a), phash(a)) == 0
    assert hamming(phash(a), phash(a.resize((50, 40)))) <= 4
    assert hamming(phash(a), phash(b)) > 12
