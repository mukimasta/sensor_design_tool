"""Laser/cut SVG: red stroke only, 1 cm margin, 1 user unit = 1 cm."""

from __future__ import annotations

from .geometry import (
    electrode_inter_sector_gap_outer_arc_polyline_cm,
    fabric_slices_square_half_side_cm,
    outer_sector_arc_path_d,
    path_d_from_points,
    content_radius_unified_cm,
    iter_electrode_slices,
    ring_circle_cut_path_d_cm,
    iter_board_drill_hole_centers_cm,
    ring_center_radii,
    strip_long_edges_path_d,
    view_box_half_extent_for_radius,
)
from .params import Params, outer_arc_tab_width_cm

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
    Optional tab gaps at 0° and 180° on inner and/or outer circle (uses outer_arc tab arc length).
    Stroke only, red; no fill. ViewBox matches rings/slices/board (unified extent).
    """
    half = view_box_half_extent_for_radius(content_radius_unified_cm(p))
    parts = _svg_root_lines(half, "fabric_rings — cut outlines (cm), unified viewBox")
    parts.append(
        f'<g id="fabric_rings" fill="none" stroke="{CUT_STROKE}" '
        f'stroke-width="{STROKE_WIDTH_CM}" stroke-linecap="round" stroke-linejoin="round">'
    )
    tab_g = outer_arc_tab_width_cm(p)
    for rc in ring_center_radii(p):
        r_in = rc - p.ring_width / 2.0
        r_out = rc + p.ring_width / 2.0
        if r_in <= 0:
            raise ValueError(
                "Ring inner radius must be > 0: reduce ring_width or increase ring_center_diameter_min."
            )

        def emit_ring_boundary(r: float, *, use_tab: bool) -> None:
            if use_tab and tab_g > 0:
                d = ring_circle_cut_path_d_cm(r, tab_g)
                if d:
                    parts.append(f'<path d="{d}"/>')
                    return
            parts.append(f'<circle cx="0" cy="0" r="{r:.6g}"/>')

        emit_ring_boundary(r_in, use_tab=p.ring_tab_on_inner)
        emit_ring_boundary(r_out, use_tab=p.ring_tab_on_outer)
    parts.append("</g></svg>")
    return "\n".join(parts)


def build_svg_fabric_slices(p: Params) -> str:
    """
    Cut lines: outer arc per sector (optional end tabs: level × diameter/200 per end) + strip long edges.
    Axis-aligned square frame: side = electrode_outer_diameter + slice_square_side_extra_cm.
    Stroke only, red; no fill. ViewBox matches rings/slices/board (unified extent).
    """
    half = view_box_half_extent_for_radius(content_radius_unified_cm(p))
    parts = _svg_root_lines(half, "fabric_slices — cut outlines (cm), unified viewBox")
    parts.append(
        f'<g id="fabric_slices" fill="none" stroke="{CUT_STROKE}" '
        f'stroke-width="{STROKE_WIDTH_CM}" stroke-linecap="round" stroke-linejoin="round">'
    )
    hs = fabric_slices_square_half_side_cm(p)
    side = 2.0 * hs
    parts.append('<g id="fabric_square_outline">')
    parts.append(
        f'<rect x="{-hs:.6g}" y="{-hs:.6g}" width="{side:.6g}" height="{side:.6g}"/>'
    )
    parts.append("</g>")
    parts.append('<g id="sector_outlines">')
    tab = outer_arc_tab_width_cm(p)
    for sector_i, (_r0, r1, cdeg, sp) in enumerate(iter_electrode_slices(p)):
        d = outer_sector_arc_path_d(
            r1, cdeg, sp, tab, sector_i=sector_i, p=p
        )
        if d:
            parts.append(f'<path d="{d}"/>')
    parts.append("</g>")
    parts.append('<g id="inter_sector_gap_outlines">')
    for gap_lo in range(p.sector_count):
        gp = electrode_inter_sector_gap_outer_arc_polyline_cm(gap_lo, p)
        d = path_d_from_points(gp)
        if d:
            parts.append(f'<path d="{d}"/>')
    parts.append("</g>")
    parts.append('<g id="strip_outlines">')
    for i in range(p.sector_count):
        d = strip_long_edges_path_d(i, p)
        if d:
            parts.append(f'<path d="{d}"/>')
    parts.append("</g>")
    parts.append("</g></svg>")
    return "\n".join(parts)


def build_svg_board(p: Params) -> str:
    """
    Board layer: drill holes at ring-center radii (inner ring first; 0°/90°/180°/270° per ring).
    No outer board outline. Stroke only, red.
    """
    half = view_box_half_extent_for_radius(content_radius_unified_cm(p))
    parts = _svg_root_lines(half, "board — drill holes (same viewBox framing as rings/slices)")
    parts.append(
        f'<g id="board" fill="none" stroke="{CUT_STROKE}" '
        f'stroke-width="{STROKE_WIDTH_CM}" stroke-linecap="round" stroke-linejoin="round">'
    )
    parts.append('<g id="board_drill_holes">')
    r_h = p.board_drill_hole_diameter / 2.0
    if r_h > 0:
        for x, y in iter_board_drill_hole_centers_cm(p):
            parts.append(f'<circle cx="{x:.6g}" cy="{y:.6g}" r="{r_h:.6g}"/>')
    parts.append("</g>")
    parts.append("</g></svg>")
    return "\n".join(parts)
