"""Tkinter UI: live preview canvases and SVG export."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk
except ImportError as e:
    print("Tkinter is not available in this Python build.", file=sys.stderr)
    print(str(e), file=sys.stderr)
    sys.exit(1)

from .geometry import (
    BOARD_SLOT_RADIAL_SCALE,
    BOARD_SLOT_TANGENT_SCALE,
    annular_sector_polygons_cm,
    content_radius_fiducials_cm,
    content_radius_unified_cm,
    electrode_inter_sector_gap_outer_arc_polyline_cm,
    electrode_sector_outer_arc_polyline_cm,
    fabric_slices_square_half_side_cm,
    fabric_slices_square_side_cm,
    inter_sector_gap_outer_arc_length_cm,
    board_slot_world_polylines_cm,
    fiducial_centers_cm,
    FIDUCIAL_RADIUS_CM,
    iter_electrode_slices,
    ring_annular_gap_radial_cm,
    ring_center_radii,
    ring_center_spacing_cm,
    ring_circle_cut_polylines_two_gaps_cm,
    ring_outer_circle_cut_polylines_cm,
    ring_outer_hole_lead_points_cm,
    strip_footprint_polygon_cm,
    fabric_slice_strip_cut_polylines_cm,
    velostat_slice_centerline_polylines_cm,
)
from .params import (
    FIELD_SPEC,
    OUTER_ARC_TAB_LEVEL_MAX,
    Params,
    outer_arc_tab_width_cm,
    strip_inner_tab_width_cm,
    params_from_strings,
    validate,
)
from .state import (
    list_named_configs,
    load_named_config,
    load_params,
    save_named_config,
    save_params,
)
from .pdf_export import export_cut_pdfs
from .svg_export import (
    build_svg_board,
    build_svg_fabric_rings,
    build_svg_fabric_slices,
    build_svg_velostat,
)

LAYER_NAMES = (
    "fabric_rings",
    "fabric_slices",
    "board",
    "velostat",
    "all_layers",
)

# Imperial quick-set: outer fabric square side = 22 inches on a side.
FABRIC_SQUARE_SIDE_22IN_CM = 22.0 * 2.54

# Minimum preview canvas size; actual size follows the window (see _preview_canvas_dims).
CANVAS_SIZE = 720
# Preview only: tight margin in cm (exports still use 1 cm SVG margin). Smaller = larger on-screen.
PREVIEW_MARGIN_CM = 0.02
# Use this fraction of the shorter canvas half-axis for the unified content radius (fit-to-canvas).
PREVIEW_FIT = 0.99
REDRAW_MS = 100
SIDEBAR_MIN = 340

PREVIEW_STROKE = "#ff0000"
# Board tab: reference geometry only (not exported); slots/cuts stay PREVIEW_STROKE red.
PREVIEW_BOARD_REF_STROKE = "#2563eb"
PREVIEW_BG = "#ffffff"
PREVIEW_FILL_PIZZA = "#dbeafe"
PREVIEW_FILL_RING = "#dcfce7"

# Preview-only dimension annotations (not in SVG/PDF export).
DIM_COLOR = "#1d4ed8"
DIM_EXT_COLOR = "#94a3b8"
DIM_FONT = ("TkDefaultFont", 8)

# y_dim = frac * half_cm (horizontal dims); strip_x_off adds frac*half to R for vertical strip dim.
_DEFAULT_RING_FRAC = {
    "phi_outer": -0.72,
    "phi_inner": -0.82,
    "r_center_max": -0.56,
    "r_center_min": -0.62,
    "ring_width": 0.54,
    "ring_spacing_cc": 0.68,
    "ring_spacing_min": 0.76,
}
_ALL_LAYERS_RING_FRAC = {
    "phi_outer": -0.90,
    "phi_inner": -0.84,
    "r_center_max": -0.74,
    "r_center_min": -0.68,
    "ring_width": 0.46,
    "ring_spacing_cc": 0.60,
    "ring_spacing_min": 0.68,
}
_DEFAULT_SLICE_FRAC = {"phi_electrode": -0.46, "strip_x_off": 0.22}
_ALL_LAYERS_SLICE_FRAC = {"phi_electrode": -0.56, "strip_x_off": 0.16}

BOARD_OVERLAY_KEYS = (
    "board_outer",
    "fabric_square",
    "center_cross",
    "ring_outer",
    "ring_inner",
    "ring_centers",
)
BOARD_OVERLAY_DEFAULTS: dict[str, bool] = {
    "board_outer": True,
    "fabric_square": True,
    "center_cross": True,
    "ring_outer": True,
    "ring_inner": False,
    "ring_centers": False,
}
BOARD_OVERLAY_LABELS: dict[str, str] = {
    "board_outer": "Board outer circle (φ board)",
    "fabric_square": "Fabric slice square",
    "center_cross": "Center cross",
    "ring_outer": "Ring outer circles",
    "ring_inner": "Ring inner circles",
    "ring_centers": "Ring center circles",
}


@dataclass(frozen=True)
class BoardOverlayFlags:
    board_outer: bool
    fabric_square: bool
    center_cross: bool
    ring_outer: bool
    ring_inner: bool
    ring_centers: bool

    def any_on(self) -> bool:
        return any(
            (
                self.board_outer,
                self.fabric_square,
                self.center_cross,
                self.ring_outer,
                self.ring_inner,
                self.ring_centers,
            )
        )


def _cm_to_canvas(x: float, y: float, cx: float, cy: float, s: float) -> tuple[float, float]:
    return (cx + x * s, cy + y * s)


def _preview_legend(canvas: tk.Canvas, lines: list[str], *, x: float = 8.0, y: float = 8.0) -> None:
    text = "\n".join(lines)
    canvas.create_text(
        x,
        y,
        text=text,
        anchor=tk.NW,
        fill=DIM_COLOR,
        font=DIM_FONT,
        justify=tk.LEFT,
    )


def _preview_dim_horizontal_cm(
    canvas: tk.Canvas,
    cx: float,
    cy: float,
    scale: float,
    x0_cm: float,
    x1_cm: float,
    y_dim_cm: float,
    label: str,
    *,
    ext_y0_cm: float = 0.0,
    ext_y1_cm: float = 0.0,
) -> None:
    """Horizontal dimension line in cm space; dashed extensions from (xi, ext_yi) to the dim line."""
    xa, ya = _cm_to_canvas(x0_cm, ext_y0_cm, cx, cy, scale)
    xb, yb = _cm_to_canvas(x1_cm, ext_y1_cm, cx, cy, scale)
    x0, yd = _cm_to_canvas(x0_cm, y_dim_cm, cx, cy, scale)
    x1, _ = _cm_to_canvas(x1_cm, y_dim_cm, cx, cy, scale)
    canvas.create_line(xa, ya, x0, yd, fill=DIM_EXT_COLOR, dash=(2, 3))
    canvas.create_line(xb, yb, x1, yd, fill=DIM_EXT_COLOR, dash=(2, 3))
    canvas.create_line(x0, yd, x1, yd, fill=DIM_COLOR, width=1)
    tick = 4.0
    canvas.create_line(x0, yd - tick, x0, yd + tick, fill=DIM_COLOR)
    canvas.create_line(x1, yd - tick, x1, yd + tick, fill=DIM_COLOR)
    mid = (x0 + x1) / 2.0
    off = -11.0 if y_dim_cm <= 0 else 11.0
    canvas.create_text(mid, yd + off, text=label, fill=DIM_COLOR, font=DIM_FONT)


def _preview_dim_vertical_cm(
    canvas: tk.Canvas,
    cx: float,
    cy: float,
    scale: float,
    x_dim_cm: float,
    y0_cm: float,
    y1_cm: float,
    label: str,
    *,
    ext_x0_cm: float,
    ext_x1_cm: float,
) -> None:
    """Vertical dimension line in cm space; extensions from (ext_xi, yi) to (x_dim, yi)."""
    ex0, ey0 = _cm_to_canvas(ext_x0_cm, y0_cm, cx, cy, scale)
    ex1, ey1 = _cm_to_canvas(ext_x1_cm, y1_cm, cx, cy, scale)
    xd, y0 = _cm_to_canvas(x_dim_cm, y0_cm, cx, cy, scale)
    _, y1 = _cm_to_canvas(x_dim_cm, y1_cm, cx, cy, scale)
    canvas.create_line(ex0, ey0, xd, y0, fill=DIM_EXT_COLOR, dash=(2, 3))
    canvas.create_line(ex1, ey1, xd, y1, fill=DIM_EXT_COLOR, dash=(2, 3))
    canvas.create_line(xd, y0, xd, y1, fill=DIM_COLOR, width=1)
    tick = 4.0
    canvas.create_line(xd - tick, y0, xd + tick, y0, fill=DIM_COLOR)
    canvas.create_line(xd - tick, y1, xd + tick, y1, fill=DIM_COLOR)
    mid_y = (y0 + y1) / 2.0
    off = 14.0
    canvas.create_text(xd + off, mid_y, text=label, fill=DIM_COLOR, font=DIM_FONT, anchor=tk.W)


def _preview_canvas_dims(canvas: tk.Canvas) -> tuple[float, float, float, float]:
    """Center (cx, cy) and size (w, h) in pixels for adaptive preview scaling."""
    canvas.update_idletasks()
    w = float(canvas.winfo_width())
    h = float(canvas.winfo_height())
    if w <= 1.0 or h <= 1.0:
        w = h = float(CANVAS_SIZE)
    cx = w / 2.0
    cy = h / 2.0
    return cx, cy, w, h


def _preview_ring_boundary_stroke(
    canvas: tk.Canvas,
    cx: float,
    cy: float,
    r_cm: float,
    scale: float,
    *,
    gap_0: float,
    gap_180: float,
    use_tab: bool,
) -> None:
    if use_tab and (gap_0 > 1e-12 or gap_180 > 1e-12):
        for ch in ring_circle_cut_polylines_two_gaps_cm(r_cm, gap_0, gap_180):
            flat: list[float] = []
            for x, y in ch:
                px, py = _cm_to_canvas(x, y, cx, cy, scale)
                flat.extend([px, py])
            if len(flat) >= 4:
                canvas.create_line(*flat, fill=PREVIEW_STROKE, width=1)
    else:
        r_px = r_cm * scale
        canvas.create_oval(cx - r_px, cy - r_px, cx + r_px, cy + r_px, outline=PREVIEW_STROKE, width=1)


def _preview_ring_outer_boundary_stroke(
    canvas: tk.Canvas,
    cx: float,
    cy: float,
    p: Params,
    ring_i: int,
    r_cm: float,
    scale: float,
    *,
    use_tab: bool,
) -> None:
    if use_tab:
        for ch in ring_outer_circle_cut_polylines_cm(p, r_cm, ring_i):
            flat: list[float] = []
            for x, y in ch:
                px, py = _cm_to_canvas(x, y, cx, cy, scale)
                flat.extend([px, py])
            if len(flat) >= 4:
                canvas.create_line(*flat, fill=PREVIEW_STROKE, width=1)
    else:
        r_px = r_cm * scale
        canvas.create_oval(cx - r_px, cy - r_px, cx + r_px, cy + r_px, outline=PREVIEW_STROKE, width=1)


def _preview_board_slot_outlines(canvas: tk.Canvas, cx: float, cy: float, p: Params, scale: float) -> None:
    if p.board_slot_size_cm <= 0:
        return
    for pts in board_slot_world_polylines_cm(p):
        if len(pts) < 2:
            continue
        flat: list[float] = []
        for x, y in pts:
            px, py = _cm_to_canvas(x, y, cx, cy, scale)
            flat.extend([px, py])
        if len(flat) >= 4:
            flat.append(flat[0])
            flat.append(flat[1])
        canvas.create_line(*flat, fill=PREVIEW_STROKE, width=1)


def _preview_board_ref_overlays(
    canvas: tk.Canvas,
    cx: float,
    cy: float,
    p: Params,
    scale: float,
    flags: BoardOverlayFlags,
) -> None:
    """Preview-only: alignment guides in blue. Does not change exports."""
    if not flags.any_on():
        return
    w = 1
    dblue = (4, 3)

    def circle(r_cm: float, *, dash: tuple[int, int] | None = None) -> None:
        if r_cm < 1e-12:
            return
        rp = r_cm * scale
        kwargs: dict = {
            "fill": "",
            "outline": PREVIEW_BOARD_REF_STROKE,
            "width": w,
        }
        if dash is not None:
            kwargs["dash"] = dash
        canvas.create_oval(cx - rp, cy - rp, cx + rp, cy + rp, **kwargs)

    r_board = p.board_outer_radius
    w_ring = p.ring_width

    if flags.board_outer:
        circle(r_board)

    for rc in ring_center_radii(p):
        r_in = max(0.0, rc - w_ring / 2.0)
        r_out = rc + w_ring / 2.0
        if flags.ring_inner and r_in > 1e-9:
            circle(r_in, dash=dblue)
        if flags.ring_centers:
            circle(rc, dash=dblue)
        if flags.ring_outer:
            circle(r_out)

    if flags.fabric_square:
        hs = fabric_slices_square_half_side_cm(p)
        if hs > 1e-12:
            canvas.create_rectangle(
                cx - hs * scale,
                cy - hs * scale,
                cx + hs * scale,
                cy + hs * scale,
                outline=PREVIEW_BOARD_REF_STROKE,
                width=w,
                dash=dblue,
            )

    if flags.center_cross and r_board > 1e-12:
        x0, y0 = _cm_to_canvas(-r_board, 0.0, cx, cy, scale)
        x1, y1 = _cm_to_canvas(r_board, 0.0, cx, cy, scale)
        canvas.create_line(x0, y0, x1, y1, fill=PREVIEW_BOARD_REF_STROKE, width=w, dash=dblue)
        u0, v0 = _cm_to_canvas(0.0, -r_board, cx, cy, scale)
        u1, v1 = _cm_to_canvas(0.0, r_board, cx, cy, scale)
        canvas.create_line(u0, v0, u1, v1, fill=PREVIEW_BOARD_REF_STROKE, width=w, dash=dblue)


def _preview_fabric_slices_cut_strokes(
    canvas: tk.Canvas,
    cx: float,
    cy: float,
    p: Params,
    scale: float,
    stroke: str,
) -> None:
    """Same cut lines as fabric_slices.svg: outer arcs, gap arcs, strip long edges, fabric square (stroke only)."""
    tab_cm = outer_arc_tab_width_cm(p)
    for sector_i, (_r0, r1, cdeg, span) in enumerate(iter_electrode_slices(p)):
        arc_pts = electrode_sector_outer_arc_polyline_cm(sector_i, p, tab_cm)
        flat: list[float] = []
        for x, y in arc_pts:
            px, py = _cm_to_canvas(x, y, cx, cy, scale)
            flat.extend([px, py])
        if len(flat) >= 4:
            canvas.create_line(*flat, fill=stroke, width=1)
    for gap_lo in range(p.sector_count):
        gap_pts = electrode_inter_sector_gap_outer_arc_polyline_cm(gap_lo, p)
        gflat: list[float] = []
        for x, y in gap_pts:
            px, py = _cm_to_canvas(x, y, cx, cy, scale)
            gflat.extend([px, py])
        if len(gflat) >= 4:
            canvas.create_line(*gflat, fill=stroke, width=1)
    for pl in fabric_slice_strip_cut_polylines_cm(p):
        flat_pl: list[float] = []
        for x, y in pl:
            px, py = _cm_to_canvas(x, y, cx, cy, scale)
            flat_pl.extend([px, py])
        if len(flat_pl) >= 4:
            canvas.create_line(*flat_pl, fill=stroke, width=1)
    hs = fabric_slices_square_half_side_cm(p)
    canvas.create_rectangle(
        cx - hs * scale,
        cy - hs * scale,
        cx + hs * scale,
        cy + hs * scale,
        outline=stroke,
        width=1,
    )


def _preview_fiducials(
    canvas: tk.Canvas, cx: float, cy: float, p: Params, scale: float
) -> None:
    """1 mm diameter circles at electrode-corner locations; blue stroke (matches SVG fiducials)."""
    r_px = FIDUCIAL_RADIUS_CM * scale
    for x, y in fiducial_centers_cm(p):
        px, py = _cm_to_canvas(x, y, cx, cy, scale)
        canvas.create_oval(
            px - r_px,
            py - r_px,
            px + r_px,
            py + r_px,
            fill="",
            outline=PREVIEW_BOARD_REF_STROKE,
            width=1,
        )


def _preview_ring_registration_holes(
    canvas: tk.Canvas, cx: float, cy: float, p: Params, scale: float
) -> None:
    """1 mm drill circles at electrode corners; red stroke (fabric_rings SVG cut layer)."""
    r_px = FIDUCIAL_RADIUS_CM * scale
    for x, y in fiducial_centers_cm(p):
        px, py = _cm_to_canvas(x, y, cx, cy, scale)
        canvas.create_oval(
            px - r_px,
            py - r_px,
            px + r_px,
            py + r_px,
            fill="",
            outline=PREVIEW_STROKE,
            width=1,
        )


def _preview_ring_fills(canvas: tk.Canvas, cx: float, cy: float, p: Params, scale: float) -> None:
    annuli: list[tuple[float, float]] = []
    for rc in ring_center_radii(p):
        r_in = max(0.0, rc - p.ring_width / 2.0)
        r_out = rc + p.ring_width / 2.0
        if r_in > 0:
            annuli.append((r_in, r_out))
    for r_in, r_out in sorted(annuli, key=lambda t: -t[1]):
        ri, ro = r_in * scale, r_out * scale
        canvas.create_oval(cx - ro, cy - ro, cx + ro, cy + ro, fill=PREVIEW_FILL_RING, outline="")
        canvas.create_oval(cx - ri, cy - ri, cx + ri, cy + ri, fill=PREVIEW_BG, outline="")


def _preview_dims_fabric_rings(
    canvas: tk.Canvas,
    cx: float,
    cy: float,
    scale: float,
    p: Params,
    half_cm: float,
    *,
    frac: dict[str, float] | None = None,
    include_legend: bool = True,
) -> None:
    f = {**_DEFAULT_RING_FRAC, **(frac or {})}
    w = p.ring_width
    rc_list = ring_center_radii(p)
    rmin = p.ring_center_radius_min
    rmax = p.ring_center_radius_max
    r_out_outer = rc_list[-1] + w / 2.0
    r_in_inner = max(0.0, rc_list[0] - w / 2.0)
    rc_out = rc_list[-1]
    rin = max(0.0, rc_out - w / 2.0)
    rout = rc_out + w / 2.0
    tab = outer_arc_tab_width_cm(p)

    _preview_dim_horizontal_cm(
        canvas,
        cx,
        cy,
        scale,
        0.0,
        r_out_outer,
        f["phi_outer"] * half_cm,
        f"φ overall outer = {2.0 * r_out_outer:.3g} cm",
    )
    if r_in_inner > 1e-12:
        _preview_dim_horizontal_cm(
            canvas,
            cx,
            cy,
            scale,
            0.0,
            r_in_inner,
            f["phi_inner"] * half_cm,
            f"φ overall inner = {2.0 * r_in_inner:.3g} cm",
        )
    _preview_dim_horizontal_cm(
        canvas,
        cx,
        cy,
        scale,
        0.0,
        rmax,
        f["r_center_max"] * half_cm,
        f"R center max = {rmax:.3g} cm",
    )
    _preview_dim_horizontal_cm(
        canvas,
        cx,
        cy,
        scale,
        0.0,
        rmin,
        f["r_center_min"] * half_cm,
        f"R center min = {rmin:.3g} cm",
    )
    if rin > 0:
        _preview_dim_horizontal_cm(
            canvas,
            cx,
            cy,
            scale,
            rin,
            rout,
            f["ring_width"] * half_cm,
            f"ring_width = {w:.3g} cm",
        )

    spacing = ring_center_spacing_cm(p)
    gap_min = ring_annular_gap_radial_cm(p)
    if spacing is not None:
        _preview_dim_horizontal_cm(
            canvas,
            cx,
            cy,
            scale,
            rc_list[0],
            rc_list[1],
            f["ring_spacing_cc"] * half_cm,
            f"ring center spacing = {spacing:.3g} cm",
        )
    if spacing is not None and gap_min is not None:
        e0 = rc_list[0] + w / 2.0
        e1 = rc_list[1] - w / 2.0
        if abs(e1 - e0) > 1e-9:
            x_lo, x_hi = (e0, e1) if e0 <= e1 else (e1, e0)
            _preview_dim_horizontal_cm(
                canvas,
                cx,
                cy,
                scale,
                x_lo,
                x_hi,
                f["ring_spacing_min"] * half_cm,
                f"ring min gap (edges) = {gap_min:.3g} cm",
            )

    if include_legend:
        slot_note = (
            f"  |  outer: 0.8×slot + tail gap {tab:.3g}  |  inner: symmetric {tab:.3g}"
            if p.board_slot_size_cm > 0
            else ""
        )
        leg = [
            f"ring_count = {p.ring_count}",
            f"ring_center diameter: {p.ring_center_diameter_min:.3g}–{p.ring_center_diameter_max:.3g} cm",
            f"outer_arc_tab: {tab:.3g} cm/end (level {p.outer_arc_tab_level}){slot_note}",
        ]
        if spacing is not None and gap_min is not None:
            leg.append(f"center spacing {spacing:.3g} cm  |  min gap {gap_min:.3g} cm")
        _preview_legend(canvas, leg)


def _preview_dims_fabric_slices(
    canvas: tk.Canvas,
    cx: float,
    cy: float,
    scale: float,
    p: Params,
    half_cm: float,
    *,
    frac: dict[str, float] | None = None,
    include_legend: bool = True,
) -> None:
    sf = {**_DEFAULT_SLICE_FRAC, **(frac or {})}
    re = p.electrode_outer_radius
    sw = p.strip_width
    n = p.sector_count
    ang = 360.0 / n
    otab = outer_arc_tab_width_cm(p)
    sit = strip_inner_tab_width_cm(p)
    gap_len = inter_sector_gap_outer_arc_length_cm(p)
    x_off = sf["strip_x_off"] * half_cm

    _preview_dim_horizontal_cm(
        canvas,
        cx,
        cy,
        scale,
        0.0,
        re,
        sf["phi_electrode"] * half_cm,
        f"R electrode = {re:.3g} cm (φ {p.electrode_outer_diameter:.3g})",
    )
    _preview_dim_vertical_cm(
        canvas,
        cx,
        cy,
        scale,
        re + x_off,
        -sw / 2.0,
        sw / 2.0,
        f"strip_width = {sw:.3g} cm",
        ext_x0_cm=re,
        ext_x1_cm=re,
    )

    gap_pts = electrode_inter_sector_gap_outer_arc_polyline_cm(0, p)
    if len(gap_pts) >= 2:
        mid = len(gap_pts) // 2
        mx, my = gap_pts[mid]
        px, py = _cm_to_canvas(mx, my, cx, cy, scale)
        canvas.create_text(
            px,
            py - 12.0,
            text=f"slice gap (outer arc) = {gap_len:.3g} cm",
            fill=DIM_COLOR,
            font=DIM_FONT,
            anchor=tk.S,
        )

    if include_legend:
        sq = fabric_slices_square_side_cm(p)
        _preview_legend(
            canvas,
            [
                f"square side = {sq:.3g} cm (fabric_square_side_cm, φ electrode = {p.electrode_outer_diameter:.3g})",
                f"sector_count = {n}  →  {ang:.3g}°/sector",
                f"outer_arc_tab: {otab:.3g} cm/end (L{p.outer_arc_tab_level})  |  "
                f"strip_inner: {sit:.3g} cm/edge (L{p.strip_inner_tab_level})",
                f"inter-sector gap @ outer: {gap_len:.3g} cm",
            ],
        )


def _preview_dims_board(
    canvas: tk.Canvas,
    cx: float,
    cy: float,
    scale: float,
    p: Params,
    half_cm: float,
    *,
    include_legend: bool = True,
    frac_y_radial: float = -0.5,
) -> None:
    lines = [f"board_outer_diameter = {p.board_outer_diameter:.3g} cm"]
    if p.board_slot_size_cm <= 0:
        lines.append("board_slot_size_cm = 0 (no board slots)")
        if include_legend:
            _preview_legend(canvas, lines)
        return

    w = p.ring_width
    rc0 = ring_center_radii(p)[0]
    r_slot0 = rc0 + w * 0.5
    lines.append(
        f"board_slot_size_cm = {p.board_slot_size_cm:.3g} (tan : rad = {BOARD_SLOT_TANGENT_SCALE} : {BOARD_SLOT_RADIAL_SCALE} from size)"
    )
    if include_legend:
        _preview_legend(canvas, lines)

    _preview_dim_horizontal_cm(
        canvas,
        cx,
        cy,
        scale,
        0.0,
        r_slot0,
        frac_y_radial * half_cm,
        f"R inner slot center = {r_slot0:.3g} cm (on ring outer circle)",
    )
    hx, hy = _cm_to_canvas(r_slot0, 0.0, cx, cy, scale)
    canvas.create_text(
        hx,
        hy - 16.0,
        text=f"slot size {p.board_slot_size_cm:.3g} cm",
        fill=DIM_COLOR,
        font=DIM_FONT,
        anchor=tk.S,
    )


def _preview_dims_all_layers(canvas: tk.Canvas, cx: float, cy: float, scale: float, p: Params, half_cm: float) -> None:
    _preview_dims_fabric_rings(
        canvas, cx, cy, scale, p, half_cm, frac=_ALL_LAYERS_RING_FRAC, include_legend=False
    )
    _preview_dims_fabric_slices(
        canvas, cx, cy, scale, p, half_cm, frac=_ALL_LAYERS_SLICE_FRAC, include_legend=False
    )
    _preview_dims_board(canvas, cx, cy, scale, p, half_cm, include_legend=False, frac_y_radial=0.72)

    rmin = p.ring_center_radius_min
    rmax = p.ring_center_radius_max
    w = p.ring_width
    rc_list = ring_center_radii(p)
    r_out_outer = rc_list[-1] + w / 2.0
    r_in_inner = max(0.0, rc_list[0] - w / 2.0)
    spacing = ring_center_spacing_cm(p)
    gap_m = ring_annular_gap_radial_cm(p)
    re = p.electrode_outer_radius
    otab = outer_arc_tab_width_cm(p)
    sit = strip_inner_tab_width_cm(p)
    gap_len = inter_sector_gap_outer_arc_length_cm(p)
    hole_line = (
        f"board slots size {p.board_slot_size_cm:.3g} cm (0=off)"
        if p.board_slot_size_cm > 0
        else "board slots off"
    )
    inner_txt = f"{2.0 * r_in_inner:.3g} cm" if r_in_inner > 1e-12 else "n/a"
    lines = [
        "— Rings —",
        f"φ overall outer {2.0 * r_out_outer:.3g} cm  |  φ inner {inner_txt}  |  ring_width {w:.3g} cm",
        f"ring centers R {rmin:.3g}–{rmax:.3g} cm  |  rings {p.ring_count}"
        + (
            f"  |  center spacing {spacing:.3g} cm  |  min gap {gap_m:.3g} cm"
            if spacing is not None and gap_m is not None
            else ""
        ),
        "— Slices —",
        f"square side {fabric_slices_square_side_cm(p):.3g} cm (param)  |  φ electrode {p.electrode_outer_diameter:.3g} cm  |  "
        f"electrode R {re:.3g} cm  |  strip {p.strip_width:.3g}  |  "
        f"{p.sector_count} × {360.0 / p.sector_count:.3g}°",
        f"slice gap @ outer {gap_len:.3g} cm  |  "
        f"outer_arc_tab {otab:.3g} (L{p.outer_arc_tab_level})  strip_inner {sit:.3g} (L{p.strip_inner_tab_level})",
        "— Board —",
        f"board outer φ {p.board_outer_diameter:.3g} cm  |  {hole_line}",
    ]
    _preview_legend(canvas, lines)


def draw_preview(
    canvas: tk.Canvas,
    p: Params,
    layer: str,
    *,
    board_overlay: BoardOverlayFlags | None = None,
) -> None:
    """All tabs share one cm→px scale; scale fits unified extent to the current canvas (adaptive)."""
    cx, cy, w, h = _preview_canvas_dims(canvas)
    canvas.delete("all")
    canvas.create_rectangle(0, 0, w, h, fill=PREVIEW_BG, outline="#d4d4d4")
    canvas.create_line(0, cy, w, cy, fill="#f0f0f0")
    canvas.create_line(cx, 0, cx, h, fill="#f0f0f0")

    base_r = content_radius_unified_cm(p)
    if layer in ("board", "all_layers"):
        half = max(base_r, content_radius_fiducials_cm(p)) + PREVIEW_MARGIN_CM
    else:
        half = base_r + PREVIEW_MARGIN_CM
    r_fit = min(cx, cy)
    scale = r_fit * PREVIEW_FIT / half

    if layer == "velostat":
        r_cm = p.fabric_square_side_cm / 2.0
        r_px = r_cm * scale
        canvas.create_oval(
            cx - r_px,
            cy - r_px,
            cx + r_px,
            cy + r_px,
            fill="",
            outline=PREVIEW_STROKE,
            width=1,
        )
        if p.velostat_slice_centerlines:
            for pl in velostat_slice_centerline_polylines_cm(p):
                flat: list[float] = []
                for x, y in pl:
                    px, py = _cm_to_canvas(x, y, cx, cy, scale)
                    flat.extend([px, py])
                if len(flat) >= 4:
                    canvas.create_line(*flat, fill=PREVIEW_STROKE, width=1)
        _preview_legend(
            canvas,
            [
                "velostat",
                f"φ = outer size = {p.fabric_square_side_cm:.3g} cm",
                f"R = {r_cm:.3g} cm",
                (
                    "slice centerlines on (no strip gap)"
                    if p.velostat_slice_centerlines
                    else "slice centerlines off"
                ),
            ],
        )
        return

    if layer == "board":
        ovl = board_overlay or BoardOverlayFlags(
            board_outer=False,
            fabric_square=False,
            center_cross=False,
            ring_outer=False,
            ring_inner=False,
            ring_centers=False,
        )
        _preview_board_ref_overlays(canvas, cx, cy, p, scale, ovl)
        if p.board_slot_size_cm > 0:
            _preview_board_slot_outlines(canvas, cx, cy, p, scale)
        elif not ovl.any_on():
            canvas.create_text(
                cx,
                cy,
                text="Board layer: no slot outlines.\nSet board_slot_size_cm > 0 for ring slots,\nor enable blue reference items below.",
                fill="#737373",
                justify=tk.CENTER,
            )
        _preview_fabric_slices_cut_strokes(
            canvas, cx, cy, p, scale, PREVIEW_BOARD_REF_STROKE
        )
        _preview_fiducials(canvas, cx, cy, p, scale)
        _preview_dims_board(canvas, cx, cy, scale, p, half)
        return

    if layer == "fabric_rings":
        _preview_ring_fills(canvas, cx, cy, p, scale)

    if layer in ("fabric_slices", "all_layers"):
        px0, py0 = _cm_to_canvas(0.0, 0.0, cx, cy, scale)
        for r0, r1, cdeg, span in iter_electrode_slices(p):
            outer, _ = annular_sector_polygons_cm(r0, r1, cdeg, span)
            poly: list[float] = [px0, py0]
            for x, y in outer:
                px, py = _cm_to_canvas(x, y, cx, cy, scale)
                poly.extend([px, py])
            poly.extend([px0, py0])
            canvas.create_polygon(poly, fill=PREVIEW_FILL_PIZZA, outline="")
        for i in range(p.sector_count):
            hole: list[float] = []
            for x, y in strip_footprint_polygon_cm(i, p):
                px, py = _cm_to_canvas(x, y, cx, cy, scale)
                hole.extend([px, py])
            canvas.create_polygon(hole, fill=PREVIEW_BG, outline="")
        hub_px = (p.strip_width / 2.0) * scale
        canvas.create_oval(
            cx - hub_px,
            cy - hub_px,
            cx + hub_px,
            cy + hub_px,
            fill=PREVIEW_BG,
            outline="",
        )

    if layer == "all_layers":
        _preview_ring_fills(canvas, cx, cy, p, scale)

    if layer in ("fabric_slices", "all_layers"):
        _preview_fabric_slices_cut_strokes(canvas, cx, cy, p, scale, PREVIEW_STROKE)

    if layer in ("fabric_rings", "all_layers"):
        tab_sym = outer_arc_tab_width_cm(p)
        for ring_i, rc in enumerate(ring_center_radii(p)):
            r_in = max(0.0, rc - p.ring_width / 2.0)
            r_out = rc + p.ring_width / 2.0
            if r_in > 0:
                _preview_ring_boundary_stroke(
                    canvas, cx, cy, r_in, scale, gap_0=tab_sym, gap_180=tab_sym, use_tab=p.ring_tab_on_inner
                )
            _preview_ring_outer_boundary_stroke(canvas, cx, cy, p, ring_i, r_out, scale, use_tab=p.ring_tab_on_outer)
            for lead_pl in ring_outer_hole_lead_points_cm(p, r_out, ring_i):
                if len(lead_pl) < 2:
                    continue
                f_lead: list[float] = []
                for x, y in lead_pl:
                    qx, qy = _cm_to_canvas(x, y, cx, cy, scale)
                    f_lead.extend([qx, qy])
                if len(f_lead) >= 4:
                    canvas.create_line(*f_lead, fill=PREVIEW_STROKE, width=1)
        if layer == "fabric_rings":
            _preview_ring_registration_holes(canvas, cx, cy, p, scale)
        if layer == "all_layers":
            _preview_board_slot_outlines(canvas, cx, cy, p, scale)

    if layer == "all_layers":
        _preview_fiducials(canvas, cx, cy, p, scale)

    if layer == "fabric_rings":
        _preview_dims_fabric_rings(canvas, cx, cy, scale, p, half)
    elif layer == "fabric_slices":
        _preview_dims_fabric_slices(canvas, cx, cy, scale, p, half)
    elif layer == "all_layers":
        _preview_dims_all_layers(canvas, cx, cy, scale, p, half)


class FabricPatternApp(ttk.Frame):
    def __init__(self, master: tk.Tk) -> None:
        super().__init__(master, padding=(10, 10, 10, 6))
        self.master = master
        self.pack(fill=tk.BOTH, expand=True)
        self._after_id: str | None = None
        self._vars: dict[str, tk.StringVar] = {}
        self._bool_vars: dict[str, tk.BooleanVar] = {}
        self._status_var = tk.StringVar(value="")
        self._initial_params = load_params()

        self.grid_columnconfigure(0, minsize=SIDEBAR_MIN)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ttk.Frame(self)
        sidebar.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 10))

        cfg_frame = ttk.LabelFrame(sidebar, text="Config", padding=(6, 4, 6, 6))
        cfg_frame.pack(fill=tk.X, pady=(0, 8))
        cfg_row = ttk.Frame(cfg_frame)
        cfg_row.pack(fill=tk.X)
        self._config_combo_var = tk.StringVar(value="")
        self._config_combo = ttk.Combobox(
            cfg_row,
            textvariable=self._config_combo_var,
            width=22,
            state="readonly",
        )
        self._config_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        ttk.Button(cfg_row, text="Load", command=self._on_load_config).pack(side=tk.LEFT)
        cfg_row2 = ttk.Frame(cfg_frame)
        cfg_row2.pack(fill=tk.X, pady=(6, 0))
        ttk.Button(cfg_row2, text="Save current as…", command=self._on_save_config).pack(side=tk.LEFT)
        self._refresh_config_combo()

        ttk.Label(sidebar, text="Parameters", font=("TkDefaultFont", 11, "bold")).pack(anchor=tk.W, pady=(0, 6))
        form = ttk.Frame(sidebar)
        form.pack(fill=tk.X)

        for row, (key, label, kind) in enumerate(FIELD_SPEC):
            if kind == "bool":
                bv = tk.BooleanVar(value=bool(getattr(self._initial_params, key)))
                self._bool_vars[key] = bv
                ttk.Checkbutton(
                    form,
                    text=label,
                    variable=bv,
                    command=self._schedule_redraw,
                ).grid(row=row, column=0, columnspan=2, sticky=tk.W, pady=2)
            else:
                v = tk.StringVar(value=str(getattr(self._initial_params, key)))
                self._vars[key] = v
                v.trace_add("write", self._schedule_redraw)
                ttk.Label(form, text=label).grid(row=row, column=0, sticky=tk.W, padx=(0, 6), pady=3)
                if key == "fabric_square_side_cm":
                    ent_row = ttk.Frame(form)
                    ent_row.grid(row=row, column=1, sticky=tk.EW, pady=3)
                    ent_row.columnconfigure(0, weight=1)
                    ttk.Entry(ent_row, textvariable=v, width=10).grid(row=0, column=0, sticky=tk.EW)
                    ttk.Button(
                        ent_row,
                        text='22"',
                        width=4,
                        command=self._set_fabric_square_22in,
                    ).grid(row=0, column=1, padx=(6, 0))
                else:
                    ttk.Entry(form, textvariable=v, width=14).grid(row=row, column=1, sticky=tk.EW, pady=3)
        form.columnconfigure(1, weight=1)

        tab_bar = ttk.Frame(sidebar)
        tab_bar.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(
            tab_bar,
            text="Outer arc tab (0–4 · per end: level × d/200)",
            font=("TkDefaultFont", 9),
        ).pack(anchor=tk.W)
        _outer_tab_scale = ttk.Scale(tab_bar, from_=0, to=4, orient=tk.HORIZONTAL, takefocus=0)

        def _sync_outer_tab_scale(_v: str = "") -> None:
            try:
                tv = int(float(self._vars["outer_arc_tab_level"].get()))
            except (ValueError, tk.TclError):
                return
            tv = max(0, min(OUTER_ARC_TAB_LEVEL_MAX, tv))
            _outer_tab_scale.set(float(tv))

        self._vars["outer_arc_tab_level"].trace_add("write", lambda *_a: _sync_outer_tab_scale())
        _outer_tab_scale.configure(
            command=lambda v: self._vars["outer_arc_tab_level"].set(str(int(round(float(v)))))
        )
        _outer_tab_scale.pack(fill=tk.X)
        _sync_outer_tab_scale()

        tab_bar2 = ttk.Frame(sidebar)
        tab_bar2.pack(fill=tk.X, pady=(4, 0))
        ttk.Label(
            tab_bar2,
            text="Strip inner (tip) tab (0–4 · hub long edge: level × d/200, linear cm)",
            font=("TkDefaultFont", 9),
        ).pack(anchor=tk.W)
        _strip_tab_scale = ttk.Scale(tab_bar2, from_=0, to=4, orient=tk.HORIZONTAL, takefocus=0)

        def _sync_strip_tab_scale(_v: str = "") -> None:
            try:
                tv = int(float(self._vars["strip_inner_tab_level"].get()))
            except (ValueError, tk.TclError):
                return
            tv = max(0, min(OUTER_ARC_TAB_LEVEL_MAX, tv))
            _strip_tab_scale.set(float(tv))

        self._vars["strip_inner_tab_level"].trace_add("write", lambda *_a: _sync_strip_tab_scale())
        _strip_tab_scale.configure(
            command=lambda v: self._vars["strip_inner_tab_level"].set(str(int(round(float(v)))))
        )
        _strip_tab_scale.pack(fill=tk.X)
        _sync_strip_tab_scale()

        board_ov_frame = ttk.LabelFrame(
            sidebar, text="Board tab — reference (blue, preview only)", padding=(6, 4, 6, 6)
        )
        board_ov_frame.pack(fill=tk.X, pady=(6, 0))
        self._board_ov_vars: dict[str, tk.BooleanVar] = {}
        for key in BOARD_OVERLAY_KEYS:
            bv = tk.BooleanVar(value=BOARD_OVERLAY_DEFAULTS[key])
            self._board_ov_vars[key] = bv
            ttk.Checkbutton(
                board_ov_frame,
                text=BOARD_OVERLAY_LABELS[key],
                variable=bv,
                command=self._schedule_redraw,
            ).pack(anchor=tk.W, pady=1)

        ttk.Label(
            sidebar,
            textvariable=self._status_var,
            wraplength=SIDEBAR_MIN - 12,
            foreground="#525252",
            font=("TkDefaultFont", 9),
        ).pack(anchor=tk.W, pady=(12, 0))

        right = ttk.Frame(self)
        right.grid(row=0, column=1, sticky=tk.NSEW)
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=1)

        notebook = ttk.Notebook(right)
        notebook.grid(row=0, column=0, sticky=tk.NSEW)
        self._canvases: dict[str, tk.Canvas] = {}
        for name in LAYER_NAMES:
            f = ttk.Frame(notebook, padding=6)
            f.grid_columnconfigure(0, weight=1)
            f.grid_rowconfigure(0, weight=1)
            c = tk.Canvas(
                f,
                width=CANVAS_SIZE,
                height=CANVAS_SIZE,
                bg="#ffffff",
                highlightthickness=1,
                highlightbackground="#d4d4d4",
            )
            c.grid(row=0, column=0, sticky=tk.NSEW)
            c.bind("<Configure>", lambda _e: self._schedule_redraw(), add="+")
            self._canvases[name] = c
            notebook.add(f, text=name)

        bottom = ttk.Frame(self, padding=(0, 10, 0, 0))
        bottom.grid(row=1, column=0, columnspan=2, sticky=tk.EW)
        ttk.Button(bottom, text="Save SVG", command=self._on_save).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(bottom, text="Export PDF", command=self._on_export_pdf).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(bottom, text="Export all → Downloads", command=self._on_export_all_downloads).pack(
            side=tk.LEFT, padx=(0, 8)
        )
        ttk.Button(bottom, text="Quit", command=self._quit).pack(side=tk.LEFT)

        self._do_redraw()

    def _set_fabric_square_22in(self) -> None:
        self._vars["fabric_square_side_cm"].set(f"{FABRIC_SQUARE_SIDE_22IN_CM:.6g}")
        self._schedule_redraw()

    def _refresh_config_combo(self) -> None:
        self._config_combo["values"] = list_named_configs()

    def _apply_params_to_ui(self, p: Params) -> None:
        for key, _l, kind in FIELD_SPEC:
            if kind == "bool":
                self._bool_vars[key].set(bool(getattr(p, key)))
            else:
                self._vars[key].set(str(getattr(p, key)))

    def _on_load_config(self) -> None:
        name = self._config_combo_var.get().strip()
        if not name:
            messagebox.showinfo("Config", "Choose a preset from the dropdown, then click Load.")
            return
        try:
            p = load_named_config(name)
        except FileNotFoundError:
            messagebox.showerror("Config", f"Preset not found: {name!r}")
            self._refresh_config_combo()
            return
        except (OSError, ValueError, TypeError) as e:
            messagebox.showerror("Config", f"Could not load preset: {e}")
            return
        self._apply_params_to_ui(p)
        save_params(p)
        self._do_redraw()

    def _on_save_config(self) -> None:
        p = self._try_params()
        if p is None:
            messagebox.showerror("Config", "Fix parameters until previews are valid before saving.")
            return
        name = simpledialog.askstring(
            "Save config",
            "Preset name (saved under config/ as <name>.json):",
            parent=self.master,
        )
        if not name or not str(name).strip():
            return
        try:
            path = save_named_config(str(name).strip(), p)
        except ValueError as e:
            messagebox.showerror("Config", str(e))
            return
        except OSError as e:
            messagebox.showerror("Config", f"Save failed: {e}")
            return
        self._refresh_config_combo()
        self._config_combo_var.set(path.stem)
        self._status_var.set(f"Saved config preset: {path.name}")

    def _quit(self) -> None:
        self.master.destroy()

    def _schedule_redraw(self, *_args: object) -> None:
        p = self._try_params()
        if p is not None:
            save_params(p)
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        self._after_id = self.after(REDRAW_MS, self._do_redraw)

    def _try_params(self) -> Params | None:
        try:
            values: dict[str, str] = {}
            for key, _l, kind in FIELD_SPEC:
                if kind == "bool":
                    values[key] = "true" if self._bool_vars[key].get() else "false"
                else:
                    values[key] = self._vars[key].get()
            p = params_from_strings(values)
        except ValueError:
            return None
        if validate(p) is not None:
            return None
        return p

    def _board_overlay_flags(self) -> BoardOverlayFlags:
        return BoardOverlayFlags(
            board_outer=self._board_ov_vars["board_outer"].get(),
            fabric_square=self._board_ov_vars["fabric_square"].get(),
            center_cross=self._board_ov_vars["center_cross"].get(),
            ring_outer=self._board_ov_vars["ring_outer"].get(),
            ring_inner=self._board_ov_vars["ring_inner"].get(),
            ring_centers=self._board_ov_vars["ring_centers"].get(),
        )

    def _do_redraw(self) -> None:
        self._after_id = None
        p = self._try_params()
        if p is None:
            for c in self._canvases.values():
                c.delete("all")
                tcx, tcy, _, _ = _preview_canvas_dims(c)
                c.create_text(
                    tcx,
                    tcy,
                    text="Enter valid parameters.\nPreviews update automatically.",
                    fill="#737373",
                    justify=tk.CENTER,
                )
            self._status_var.set("Invalid or incomplete input.")
            return

        bflags = self._board_overlay_flags()
        for name in LAYER_NAMES:
            draw_preview(self._canvases[name], p, name, board_overlay=bflags)
        self._status_var.set(
            "Cut outlines: red stroke only; board SVG/PDF embeds the same fabric_slices group as fabric_slices.svg "
            "(blue stroke) plus corner fiducials. Fiducials on all_layers preview only. "
            "1 cm margin, 1 SVG unit = 1 cm. Board tab: reference guides (checkboxes) "
            "are extra blue lines, preview only; slots stay red. Other tabs: light-blue pizza fill not exported; "
            "blue dimension text/lines are preview-only. Export all → Downloads: 8 files to ~/Downloads "
            "(overwrites same names)."
        )

    def _on_save(self) -> None:
        p = self._try_params()
        if p is None:
            messagebox.showerror("Cannot save", "Fix inputs until previews are valid.")
            return

        out_dir = filedialog.askdirectory(title="Choose folder for layer SVG files")
        if not out_dir:
            return
        folder = Path(out_dir)
        files = {
            "fabric_rings.svg": build_svg_fabric_rings(p),
            "fabric_slices.svg": build_svg_fabric_slices(p),
            "board.svg": build_svg_board(p),
            "velostat.svg": build_svg_velostat(p),
        }
        try:
            for name, svg in files.items():
                (folder / name).write_text(svg, encoding="utf-8")
        except OSError as e:
            messagebox.showerror("Save failed", str(e))
            return
        messagebox.showinfo(
            "Saved",
            f"Wrote {len(files)} SVG files (rings, slices, board, velostat) to:\n{folder.resolve()}",
        )

    def _on_export_pdf(self) -> None:
        p = self._try_params()
        if p is None:
            messagebox.showerror("Cannot export", "Fix inputs until previews are valid.")
            return
        out_dir = filedialog.askdirectory(title="Choose folder for PDF files")
        if not out_dir:
            return
        folder = Path(out_dir)
        try:
            export_cut_pdfs(p, folder)
        except Exception as e:
            messagebox.showerror("Export PDF failed", str(e))
            return
        messagebox.showinfo(
            "Exported",
            f"Wrote fabric_rings.pdf, fabric_slices.pdf, board.pdf, and velostat.pdf to:\n{folder.resolve()}",
        )

    def _on_export_all_downloads(self) -> None:
        p = self._try_params()
        if p is None:
            messagebox.showerror("Cannot export", "Fix inputs until previews are valid.")
            return
        folder = Path.home() / "Downloads"
        folder.mkdir(parents=True, exist_ok=True)
        svgs = {
            "fabric_rings.svg": build_svg_fabric_rings(p),
            "fabric_slices.svg": build_svg_fabric_slices(p),
            "board.svg": build_svg_board(p),
            "velostat.svg": build_svg_velostat(p),
        }
        try:
            for name, svg in svgs.items():
                (folder / name).write_text(svg, encoding="utf-8")
            export_cut_pdfs(p, folder)
        except Exception as e:
            messagebox.showerror("Export failed", str(e))
            return
        self._status_var.set(f"Exported 8 files to {folder.resolve()}")
        messagebox.showinfo(
            "Exported",
            f"Wrote 8 files (4 SVG + 4 PDF, including velostat) to:\n{folder.resolve()}",
        )


def main() -> None:
    root = tk.Tk()
    root.title("Fabric Pattern Generator")
    root.minsize(1180, 760)
    FabricPatternApp(root)
    root.mainloop()
