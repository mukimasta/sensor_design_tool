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
    build_svg_velostat,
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


def svg_path_to_pdf(svg_path: Path, pdf_path: Path) -> None:
    """Convert one SVG file to a single-page PDF (same pipeline as cut exports)."""
    svg_path = Path(svg_path)
    _svg_string_to_single_page_pdf(svg_path.read_text(encoding="utf-8"), Path(pdf_path))


def export_cut_pdfs(p: Params, folder: Path) -> None:
    """
    Write fabric_rings.pdf, fabric_slices.pdf, board.pdf, and velostat.pdf into ``folder``.
    """
    files = {
        "fabric_rings.pdf": build_svg_fabric_rings(p),
        "fabric_slices.pdf": build_svg_fabric_slices(p),
        "board.pdf": build_svg_board(p),
        "velostat.pdf": build_svg_velostat(p),
    }
    for name, svg_str in files.items():
        _svg_string_to_single_page_pdf(svg_str, folder / name)


if __name__ == "__main__":
    import sys

    target = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path("files").resolve()
    if not target.is_dir():
        raise SystemExit(f"Not a directory: {target}")
    for svg in sorted(target.glob("*.svg")):
        out = svg.with_suffix(".pdf")
        svg_path_to_pdf(svg, out)
        print(f"{svg.name} -> {out.name}")
