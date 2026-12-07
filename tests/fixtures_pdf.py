"""Synthetic PDF builders for tests (no real papers).

Coordinates are given in points with the origin at the top-left, like the rest of paper-audit;
reportlab's bottom-left origin is converted here.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

A4 = (595.2756, 841.8898)


def make_text_pdf(path: Path, pages: list[list[tuple[float, float, str]]],
                  font_size: float = 10) -> Path:
    """Each page is a list of (x, y_from_top, text)."""
    return make_pdf(path, [[("text", x, y, t) for x, y, t in items] for items in pages],
                    font_size=font_size)


def make_pdf(path: Path, pages: Sequence[Sequence[tuple[Any, ...]]], font_size: float = 10,
             pil_images: dict[str, Any] | None = None) -> Path:
    """Generic builder. Operations per page:

    ("text", x, y_top, text)              draw a string (baseline at y_top)
    ("text2", x, y_top, text)             draw the same string twice (duplicate text layer)
    ("image", x, y_top, w, h, rgb)        draw a solid-colour image (same rgb → same XObject)
    ("textb", x, y_top, text)             draw a string in bold
    ("rect", x, y_top, w, h)              stroke a rectangle
    ("line", x0, y0_top, x1, y1_top)      draw a line
    ("pil", x, y_top, w, h, key)          draw pil_images[key]
    ("texts", x, y_top, text, size)       draw a string at another font size
    ("hcurve", x0, y_top, x1)             a flat Bezier curve (some PDFs draw table rules this way)
    """
    from PIL import Image
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    images: dict[tuple[int, int, int], Any] = {}
    c = canvas.Canvas(str(path), pagesize=A4)
    for ops in pages:
        c.setFont("Helvetica", font_size)
        for op in ops:
            kind = op[0]
            if kind in ("text", "text2"):
                _, x, y, text = op
                for _ in range(2 if kind == "text2" else 1):
                    c.drawString(x, A4[1] - y, text)
            elif kind == "textb":
                _, x, y, text = op
                c.setFont("Helvetica-Bold", font_size)
                c.drawString(x, A4[1] - y, text)
                c.setFont("Helvetica", font_size)
            elif kind == "texts":
                _, x, y, text, size = op
                c.setFont("Helvetica", size)
                c.drawString(x, A4[1] - y, text)
                c.setFont("Helvetica", font_size)
            elif kind == "hcurve":
                _, x0, y, x1 = op
                yy = A4[1] - y
                c.bezier(x0, yy, (2 * x0 + x1) / 3, yy, (x0 + 2 * x1) / 3, yy, x1, yy)
            elif kind == "rect":
                _, x, y, w, h = op
                c.rect(x, A4[1] - y - h, w, h)
            elif kind == "line":
                _, x0, y0, x1, y1 = op
                c.line(x0, A4[1] - y0, x1, A4[1] - y1)
            elif kind == "pil":
                _, x, y, w, h, key = op
                assert pil_images is not None
                c.drawImage(ImageReader(pil_images[key]), x, A4[1] - y - h, w, h)
            elif kind == "image":
                _, x, y, w, h, rgb = op
                if rgb not in images:
                    images[rgb] = ImageReader(Image.new("RGB", (32, 24), rgb))
                c.drawImage(images[rgb], x, A4[1] - y - h, w, h)
            else:
                raise ValueError(kind)
        c.showPage()
    c.save()
    return path


def two_column_page(n_lines: int = 12, top: float = 120, leading: float = 14,
                    left: str = "left", right: str = "right") -> list[tuple[Any, ...]]:
    """Two columns of text with identical baselines, like a typical journal page."""
    ops: list[tuple[Any, ...]] = []
    for i in range(n_lines):
        y = top + i * leading
        ops.append(("text", 56, y, f"{left} column line {i} with some words here"))
        ops.append(("text", 310, y, f"{right} column line {i} more words to fill it"))
    return ops


PROSE = ("The synthetic measurement was repeated under identical conditions and the results "
         "were averaged")


def prose_lines(top: float, n: int, x: float = 56, leading: float = 14,
                text: str = PROSE) -> list[tuple[Any, ...]]:
    return [("text", x, top + i * leading, text) for i in range(n)]
