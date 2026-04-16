"""Laser/cut SVG: red stroke only, 1 cm margin, 1 user unit = 1 cm."""

from __future__ import annotations

from .geometry import (
    annular_sector_path_d,
    closed_polygon_path_d,
    content_radius_rings_only_cm,
    content_radius_slices_only_cm,
    iter_electrode_slices,
    ring_center_radii,
    strip_polygon_vertices,
    view_box_half_extent_for_radius,
)
from .params import Params

# Cutting lines: red hairline in cm user space (0.001 cm = 0.01 mm).
CUT_STROKE = "#ff0000"
STROKE_WIDTH_CM = "0.001"


def _xml_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _svg_root_lines(half_cm: float, title: str) -> list[str]:
    """Opening lines: coordinate system 1 unit = 1 cm; physical size matches viewBox in cm."""
    size = 2 * half_cm
    vb = -half_cm
    return [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb:.6g} {vb:.6g} {size:.6g} {size:.6g}" '
        f'width="{size:.6g}cm" height="{size:.6g}cm">',
        f"<title>{_xml_escape(title)}</title>",
    ]


def build_svg_fabric_rings(p: Params) -> str:
    """
    Cut lines: inner and outer circle per ring (annulus boundaries only).
    Stroke only, red; no fill.
    """
    half = view_box_half_extent_for_radius(content_radius_rings_only_cm(p))
    parts = _svg_root_lines(half, "fabric_rings — cut outlines (cm)")
    parts.append(
        f'<g id="fabric_rings" fill="none" stroke="{CUT_STROKE}" '
        f'stroke-width="{STROKE_WIDTH_CM}" stroke-linecap="round" stroke-linejoin="round">'
    )
    for rc in ring_center_radii(p):
        r_in = rc - p.ring_width / 2.0
        r_out = rc + p.ring_width / 2.0
        if r_in <= 0:
            raise ValueError(
                "Ring inner radius must be > 0: reduce ring_width or increase ring_center_diameter_min."
            )
        parts.append(f'<circle cx="0" cy="0" r="{r_in:.6g}"/>')
        parts.append(f'<circle cx="0" cy="0" r="{r_out:.6g}"/>')
    parts.append("</g></svg>")
    return "\n".join(parts)


def build_svg_fabric_slices(p: Params) -> str:
    """
    Cut lines: closed path along each sector boundary + closed path for each strip outline.
    Stroke only, red; no fill.
    """
    half = view_box_half_extent_for_radius(content_radius_slices_only_cm(p))
    parts = _svg_root_lines(half, "fabric_slices — cut outlines (cm)")
    parts.append(
        f'<g id="fabric_slices" fill="none" stroke="{CUT_STROKE}" '
        f'stroke-width="{STROKE_WIDTH_CM}" stroke-linecap="round" stroke-linejoin="round">'
    )
    parts.append('<g id="sector_outlines">')
    for r0, r1, cdeg, sp in iter_electrode_slices(p):
        d = annular_sector_path_d(r0, r1, cdeg, sp)
        parts.append(f'<path d="{d}"/>')
    parts.append("</g>")
    parts.append('<g id="strip_outlines">')
    for i in range(p.sector_count):
        d = closed_polygon_path_d(strip_polygon_vertices(i, p))
        if d:
            parts.append(f'<path d="{d}"/>')
    parts.append("</g>")
    parts.append("</g></svg>")
    return "\n".join(parts)
