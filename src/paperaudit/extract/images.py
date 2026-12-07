"""Image objects: decoded-pixel hashes, perceptual hashes and roles (task EXT-08).

* ``pixel_sha256`` hashes the decoded pixels (mode, size, bytes), so the same image placed twice
  matches regardless of how it is scaled on the page.
* ``phash`` is a 64-bit DCT perceptual hash (computed with numpy, no extra dependency), stored
  for all eight orientations so that mirrored or rotated reuse can be found later (DET-09).
* ``role``: ``logo`` (repeated across pages, or small in the page margins), ``decorative`` (tiny),
  or ``content``. ``hint`` (``photo_like`` / ``chart_like`` / ``unknown``) is a weak heuristic
  kept for triage only; the raw features are stored alongside it.

Vector graphics are not images and do not appear here (see EXT-07).
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from .captions import Located
from .pdf import BBox

ORIENTATIONS = ("identity", "rot90", "rot180", "rot270", "flip_h", "flip_v", "transpose",
                "transverse")
MARGIN_BAND = 0.10
LOGO_MAX_AREA = 0.03          # of the page area
TINY_PX = 16
REPEAT_PAGE_FRACTION = 0.5


@dataclass
class ImageRecord:
    page: int
    index: int
    bbox: BBox                                  # points, top-left origin
    px_width: int
    px_height: int
    pixel_sha256: str
    phash: dict[str, int]                       # orientation → 64-bit hash
    role: str = "content"
    hint: str = "unknown"
    features: dict[str, float] = field(default_factory=dict)
    figure_id: str | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return f"p{self.page}-img{self.index}"


@dataclass(frozen=True)
class ImagePair:
    a: str
    b: str
    distance: int
    orientation: str
    exact: bool


def _dct_matrix(n: int) -> np.ndarray:
    k = np.arange(n)[:, None]
    x = np.arange(n)[None, :]
    m = np.cos(np.pi * (2 * x + 1) * k / (2 * n))
    m[0] *= 1 / np.sqrt(2)
    return m * np.sqrt(2 / n)


_DCT32 = _dct_matrix(32)


def phash(img: Any) -> int:
    """64-bit perceptual hash of a PIL image (DCT of a 32×32 greyscale copy, top-left 8×8)."""
    from PIL import Image

    g = np.asarray(img.convert("L").resize((32, 32), Image.Resampling.LANCZOS), dtype=float)
    low = (_DCT32 @ g @ _DCT32.T)[:8, :8]
    bits = (low > np.median(low)).flatten()
    return int("".join("1" if b else "0" for b in bits), 2)


def oriented(img: Any) -> dict[str, Any]:
    from PIL import Image

    t = Image.Transpose
    return {
        "identity": img,
        "rot90": img.transpose(t.ROTATE_90),
        "rot180": img.transpose(t.ROTATE_180),
        "rot270": img.transpose(t.ROTATE_270),
        "flip_h": img.transpose(t.FLIP_LEFT_RIGHT),
        "flip_v": img.transpose(t.FLIP_TOP_BOTTOM),
        "transpose": img.transpose(t.TRANSPOSE),
        "transverse": img.transpose(t.TRANSVERSE),
    }


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def pixel_digest(img: Any) -> str:
    rgb = img.convert("RGB")
    h = hashlib.sha256(f"{rgb.size[0]}x{rgb.size[1]}".encode())
    h.update(rgb.tobytes())
    return h.hexdigest()


def features(img: Any) -> dict[str, float]:
    small = np.asarray(img.convert("RGB").resize((64, 64)), dtype=np.int32)
    quant = (small // 32).reshape(-1, 3)
    unique = len({tuple(p) for p in quant.tolist()})
    white = float(np.mean(np.all(small > 235, axis=2)))
    return {"unique_colors": float(unique), "white_fraction": white}


def _hint(f: dict[str, float]) -> str:
    if f["white_fraction"] >= 0.5:
        return "chart_like"
    if f["unique_colors"] >= 48:
        return "photo_like"
    return "unknown"


def _slot(bbox: BBox, tol: float = 5.0) -> tuple[int, int, int, int]:
    """Position bucket used to recognise an image placed at the same spot on many pages."""
    x0, y0, x1, y1 = bbox
    return (round(x0 / tol), round(y0 / tol), round(x1 / tol), round(y1 / tol))


def extract_images(pdf_path: str | Path, located: list[Located] | None = None) -> list[ImageRecord]:
    import pypdfium2 as pdfium
    import pypdfium2.raw as pdfium_c

    records: list[ImageRecord] = []
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        n_pages = len(doc)
        for pno in range(1, n_pages + 1):
            page = doc[pno - 1]
            width, height = page.get_size()
            objs = page.get_objects(filter=(pdfium_c.FPDF_PAGEOBJ_IMAGE,))
            for idx, obj in enumerate(objs):
                left, bottom, right, top = obj.get_bounds()
                bbox = (float(left), float(height - top), float(right), float(height - bottom))
                try:
                    pil = obj.get_bitmap(render=False).to_pil()
                except (pdfium.PdfiumError, OSError, ValueError) as exc:
                    records.append(ImageRecord(page=pno, index=idx, bbox=bbox, px_width=0,
                                               px_height=0, pixel_sha256="", phash={},
                                               role="undecodable", notes=[repr(exc)]))
                    continue
                rec = ImageRecord(
                    page=pno, index=idx, bbox=bbox, px_width=pil.size[0], px_height=pil.size[1],
                    pixel_sha256=pixel_digest(pil),
                    phash={k: phash(v) for k, v in oriented(pil).items()},
                    features=features(pil),
                )
                rec.hint = _hint(rec.features)
                area = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]) / (width * height)
                in_margin = bbox[3] < MARGIN_BAND * height or bbox[1] > (1 - MARGIN_BAND) * height
                if min(rec.px_width, rec.px_height) < TINY_PX:
                    rec.role = "decorative"
                elif in_margin and area < LOGO_MAX_AREA:
                    rec.role = "logo"
                records.append(rec)
    finally:
        doc.close()

    # A logo repeats the same pixels at the same place on most pages. The same pixels at
    # different places or sizes are a possible figure reuse and must stay "content".
    pages_by_slot: dict[tuple[str, tuple[int, int, int, int]], set[int]] = defaultdict(set)
    for r in records:
        if r.pixel_sha256:
            pages_by_slot[(r.pixel_sha256, _slot(r.bbox))].add(r.page)
    need = max(2, REPEAT_PAGE_FRACTION * n_pages)
    for r in records:
        pages = pages_by_slot.get((r.pixel_sha256, _slot(r.bbox)), set())
        if r.pixel_sha256 and len(pages) >= need and r.role == "content":
            r.role = "logo"
            r.notes.append(f"same pixels at the same position on {len(pages)} pages")

    for loc in located or []:
        if loc.kind not in ("figure", "scheme") or loc.region is None:
            continue
        x0, y0, x1, y1 = loc.region
        for r in records:
            cx, cy = (r.bbox[0] + r.bbox[2]) / 2, (r.bbox[1] + r.bbox[3]) / 2
            if r.page == loc.page and x0 <= cx <= x1 and y0 <= cy <= y1:
                r.figure_id = loc.id
    return records


def similar_pairs(records: list[ImageRecord], max_distance: int = 6,
                  roles: tuple[str, ...] = ("content",)) -> list[ImagePair]:
    """Candidate duplicate pairs among images with the given roles.

    ``exact`` pairs share decoded pixels. Otherwise the smallest Hamming distance between the
    first image's hash and any orientation of the second is reported. Candidates only: whether a
    repeat is legitimate (same panel shown twice, cited figure) is decided later (P dimension).
    """
    pool = [r for r in records if r.role in roles and r.phash]
    out = []
    for i, a in enumerate(pool):
        for b in pool[i + 1:]:
            if a.pixel_sha256 == b.pixel_sha256:
                out.append(ImagePair(a.id, b.id, 0, "identity", True))
                continue
            dist, orient = min((hamming(a.phash["identity"], h), o) for o, h in b.phash.items())
            if dist <= max_distance:
                out.append(ImagePair(a.id, b.id, dist, orient, False))
    return out
