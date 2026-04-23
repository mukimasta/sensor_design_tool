"""Export cut outlines as PDF (vector), one file per layer — same SVG as Save SVG."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from reportlab.graphics import renderPDF
from reportlab.pdfgen import canvas as pdf_canvas

from .params import Params
from .svg_export import (
    build_svg_board,
    build_svg_fabric_rings,
    build_svg_fabric_slices,
    build_svg_ring_max_envelope,
)


def _svg_string_to_single_page_pdf(svg_str: str, path: Path) -> None:
    from svglib.svglib import svg2rlg

    drawing = svg2rlg(BytesIO(svg_str.encode("utf-8")))
    c = pdf_canvas.Canvas(str(path))
    w, h = drawing.width, drawing.height
    if w and h:
        c.setPageSize((w, h))
    renderPDF.draw(drawing, c, 0, 0)
    c.save()


def export_cut_pdfs(p: Params, folder: Path) -> None:
    """
    Write fabric_rings.pdf, fabric_slices.pdf, board.pdf, and ring_max_envelope.pdf into ``folder``.
    """
    files = {
        "fabric_rings.pdf": build_svg_fabric_rings(p),
        "fabric_slices.pdf": build_svg_fabric_slices(p),
        "board.pdf": build_svg_board(p),
        "ring_max_envelope.pdf": build_svg_ring_max_envelope(p),
    }
    for name, svg_str in files.items():
        _svg_string_to_single_page_pdf(svg_str, folder / name)
