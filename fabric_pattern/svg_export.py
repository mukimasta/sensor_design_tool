"""Laser/cut SVG: red stroke only, 1 cm margin, 1 user unit = 1 cm."""

from __future__ import annotations

from .geometry import (
    electrode_inter_sector_gap_outer_arc_polyline_cm,
    fabric_slices_square_half_side_cm,
    outer_sector_arc_path_d,
    path_d_from_points,
    content_radius_unified_cm,
    iter_electrode_slices,
    fabric_ring_tab_gaps_at_0_180_cm,
    ring_circle_cut_path_d_cm,
    ring_outer_circle_cut_path_d_cm,
    ring_outer_hole_lead_path_d,
    board_slot_path_ds_all_rings,
    ring_center_radii,
    fabric_slice_strip_cut_polylines_cm,
    velostat_slice_centerline_polylines_cm,
    view_box_half_extent_for_radius,
    fiducial_centers_cm,
    FIDUCIAL_RADIUS_CM,
    content_radius_fiducials_cm,
)
from .params import Params, outer_arc_tab_width_cm

# Cutting lines: red hairline in cm user space (0.001 cm = 0.01 mm).
CUT_STROKE = "#ff0000"
STROKE_WIDTH_CM = "0.001"
# Board SVG: duplicate of fabric_slices layer (same group id + paths) in blue; plus fiducials.
BOARD_REF_STROKE = "#2563eb"
# Reference strokes must be thicker than STROKE_WIDTH_CM or they disappear in PDF/viewer at typical zoom.
BOARD_REFERENCE_STROKE_WIDTH_CM = "0.03"


def _xml_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _svg_fiducial_group_lines(p: Params) -> list[str]:
    """Four 1 mm circles at electrode-corner locations; blue stroke, fill none."""
    lines = [
        f'<g id="fiducials" fill="none" stroke="{BOARD_REF_STROKE}" '
        f'stroke-width="{BOARD_REFERENCE_STROKE_WIDTH_CM}" stroke-linecap="round" stroke-linejoin="round">',
    ]
    r = FIDUCIAL_RADIUS_CM
    for x, y in fiducial_centers_cm(p):
        lines.append(f'<circle cx="{x:.6g}" cy="{y:.6g}" r="{r:.6g}"/>')
    lines.append("</g>")
    return lines


def _svg_fabric_slices_inner_geometry_lines(p: Params) -> list[str]:
    """Square frame + sector / gap / strip paths (shared by red fabric_slices export and blue board overlay)."""
    lines: list[str] = []
    hs = fabric_slices_square_half_side_cm(p)
    side = 2.0 * hs
    lines.append('<g id="fabric_square_outline">')
    lines.append(
        f'<rect x="{-hs:.6g}" y="{-hs:.6g}" width="{side:.6g}" height="{side:.6g}"/>'
    )
    lines.append("</g>")
    lines.append('<g id="sector_outlines">')
    tab = outer_arc_tab_width_cm(p)
    for sector_i, (_r0, r1, cdeg, sp) in enumerate(iter_electrode_slices(p)):
        d = outer_sector_arc_path_d(
            r1, cdeg, sp, tab, sector_i=sector_i, p=p
        )
        if d:
            lines.append(f'<path d="{d}"/>')
    lines.append("</g>")
    lines.append('<g id="inter_sector_gap_outlines">')
    for gap_lo in range(p.sector_count):
        gp = electrode_inter_sector_gap_outer_arc_polyline_cm(gap_lo, p)
        d = path_d_from_points(gp)
        if d:
            lines.append(f'<path d="{d}"/>')
    lines.append("</g>")
    lines.append('<g id="strip_outlines">')
    for pl in fabric_slice_strip_cut_polylines_cm(p):
        d = path_d_from_points(pl)
        if d:
            lines.append(f'<path d="{d}"/>')
    lines.append("</g>")
    return lines


def _svg_fabric_slices_group_lines(
    p: Params,
    *,
    stroke: str,
    stroke_width_cm: str,
    group_id: str,
) -> list[str]:
    """One `<g id=…>` wrapping the fabric_slices geometry (square, sectors, gaps, strips)."""
    lines = [
        f'<g id="{group_id}" fill="none" stroke="{stroke}" '
        f'stroke-width="{stroke_width_cm}" stroke-linecap="round" stroke-linejoin="round">',
    ]
    lines.extend(_svg_fabric_slices_inner_geometry_lines(p))
    lines.append("</g>")
    return lines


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
    Optional tab gaps at 0° and 180°. Inner circle: symmetric, outer_arc_tab only. Outer circle: with board
    slots, gap in line with the board slot uses 0.8× slot long edge; the opposite uses outer_arc tab; if
    board slots off, outer also uses outer_arc only. When board + outer tab, extra open path: from drill-tab
    end, radial W_rad, 90° CW on r = r_out + W_rad, then radial return to r_out with a gap = outer_arc tab on
    the tail only.
    Plus four registration holes (1 mm diameter) at electrode-square corners, same as board fiducials.
    Stroke only, red; no fill. ViewBox matches rings/slices/board (unified extent).
    """
    half = view_box_half_extent_for_radius(content_radius_unified_cm(p))
    parts = _svg_root_lines(half, "fabric_rings — cut outlines (cm), unified viewBox")
    parts.append(
        f'<g id="fabric_rings" fill="none" stroke="{CUT_STROKE}" '
        f'stroke-width="{STROKE_WIDTH_CM}" stroke-linecap="round" stroke-linejoin="round">'
    )
    for ring_i, rc in enumerate(ring_center_radii(p)):
        r_in = rc - p.ring_width / 2.0
        r_out = rc + p.ring_width / 2.0
        if r_in <= 0:
            raise ValueError(
                "Ring inner radius must be > 0: reduce ring_width or increase ring_center_diameter_min."
            )
        g_out_0, g_out_180 = fabric_ring_tab_gaps_at_0_180_cm(p, ring_i)
        tab_inner = outer_arc_tab_width_cm(p)

        def emit_inner(r: float) -> None:
            if not p.ring_tab_on_inner:
                parts.append(f'<circle cx="0" cy="0" r="{r:.6g}"/>')
                return
            if tab_inner > 1e-12:
                d = ring_circle_cut_path_d_cm(r, tab_inner)
                if d:
                    parts.append(f'<path d="{d}"/>')
                return
            parts.append(f'<circle cx="0" cy="0" r="{r:.6g}"/>')

        def emit_outer(r: float) -> None:
            if not p.ring_tab_on_outer:
                parts.append(f'<circle cx="0" cy="0" r="{r:.6g}"/>')
                return
            if g_out_0 > 1e-12 or g_out_180 > 1e-12:
                d = ring_outer_circle_cut_path_d_cm(p, r, ring_i)
                if d:
                    parts.append(f'<path d="{d}"/>')
                return
            parts.append(f'<circle cx="0" cy="0" r="{r:.6g}"/>')

        emit_inner(r_in)
        emit_outer(r_out)
        d_lead = ring_outer_hole_lead_path_d(p, r_out, ring_i)
        if d_lead:
            parts.append(f'<path d="{d_lead}"/>')
    r_hole = FIDUCIAL_RADIUS_CM
    parts.append('<g id="ring_registration_holes">')
    for hx, hy in fiducial_centers_cm(p):
        parts.append(f'<circle cx="{hx:.6g}" cy="{hy:.6g}" r="{r_hole:.6g}"/>')
    parts.append("</g>")
    parts.append("</g></svg>")
    return "\n".join(parts)


def build_svg_fabric_slices(p: Params) -> str:
    """
    Cut lines: outer arc per sector (optional end tabs: level × diameter/200 per end) + strip long edges
    (inner ends shortened by strip_inner_tab_level × diameter/200 per edge, independent of outer arc).
    Axis-aligned square frame: side = fabric_square_side_cm.
    Stroke only, red; no fill. ViewBox matches rings/slices/board (unified extent).
    """
    half = view_box_half_extent_for_radius(content_radius_unified_cm(p))
    parts = _svg_root_lines(half, "fabric_slices — cut outlines (cm), unified viewBox")
    parts.extend(
        _svg_fabric_slices_group_lines(
            p,
            stroke=CUT_STROKE,
            stroke_width_cm=STROKE_WIDTH_CM,
            group_id="fabric_slices",
        )
    )
    parts.append("</svg>")
    return "\n".join(parts)


def build_svg_velostat(p: Params) -> str:
    """
    Single circle: diameter = fabric_square_side_cm / board_outer_diameter outer size.
    Optional slice boundary centerlines: no strip-width gap, radial cuts to the velostat edge.
    Red stroke only; viewBox tight to this circle + standard margin.
    """
    r_velostat = p.fabric_square_side_cm / 2.0
    half = view_box_half_extent_for_radius(r_velostat)
    parts = _svg_root_lines(half, "velostat — outer size (cm)")
    parts.append(
        f'<g id="velostat" fill="none" stroke="{CUT_STROKE}" '
        f'stroke-width="{STROKE_WIDTH_CM}" stroke-linecap="round" stroke-linejoin="round">'
    )
    parts.append(f'<circle cx="0" cy="0" r="{r_velostat:.6g}"/>')
    if p.velostat_slice_centerlines:
        parts.append('<g id="velostat_slice_centerlines">')
        for pl in velostat_slice_centerline_polylines_cm(p):
            d = path_d_from_points(pl)
            if d:
                parts.append(f'<path d="{d}"/>')
        parts.append("</g>")
    parts.append("</g></svg>")
    return "\n".join(parts)


def build_svg_board(p: Params) -> str:
    """
    Board layer: red ring-slot cuts. Second group is the same ``fabric_slices`` geometry as
    ``fabric_slices.svg`` (id ``fabric_slices``): square + sector arcs + gaps + strip edges — duplicated here
    in blue for alignment. Blue 1 mm fiducials at electrode corners. Blue strokes use
    BOARD_REFERENCE_STROKE_WIDTH_CM; red cuts use hairline STROKE_WIDTH_CM for laser.
    """
    half = view_box_half_extent_for_radius(
        max(content_radius_unified_cm(p), content_radius_fiducials_cm(p))
    )
    parts = _svg_root_lines(
        half,
        "board — red slots + blue fabric_slices (same paths as fabric_slices.svg) + fiducials",
    )
    parts.append(
        f'<g id="board" fill="none" stroke="{CUT_STROKE}" '
        f'stroke-width="{STROKE_WIDTH_CM}" stroke-linecap="round" stroke-linejoin="round">'
    )
    parts.append('<g id="board_ring_slots">')
    for d in board_slot_path_ds_all_rings(p):
        if d:
            parts.append(f'<path d="{d}"/>')
    parts.append("</g>")
    parts.append("</g>")
    parts.extend(
        _svg_fabric_slices_group_lines(
            p,
            stroke=BOARD_REF_STROKE,
            stroke_width_cm=BOARD_REFERENCE_STROKE_WIDTH_CM,
            group_id="fabric_slices",
        )
    )
    parts.extend(_svg_fiducial_group_lines(p))
    parts.append("</svg>")
    return "\n".join(parts)
