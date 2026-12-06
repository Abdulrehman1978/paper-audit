"""Synthetic PDF builders for tests (no real papers)."""

from __future__ import annotations

from pathlib import Path

A4 = (595.2756, 841.8898)


def make_text_pdf(path: Path, pages: list[list[tuple[float, float, str]]],
                  font_size: float = 10) -> Path:
    """Write a PDF where each page has strings at (x, y_from_top) in points."""
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path), pagesize=A4)
    for items in pages:
        c.setFont("Helvetica", font_size)
        for x, y_top, text in items:
            c.drawString(x, A4[1] - y_top, text)   # reportlab uses a bottom-left origin
        c.showPage()
    c.save()
    return path
