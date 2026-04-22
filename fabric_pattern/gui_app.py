"""Tkinter UI: live preview canvases and SVG export."""

from __future__ import annotations

import sys
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog, ttk
except ImportError as e:
    print("Tkinter is not available in this Python build.", file=sys.stderr)
    print(str(e), file=sys.stderr)
    sys.exit(1)

from .geometry import (
    annular_sector_polygons_cm,
    content_radius_unified_cm,
    electrode_inter_sector_gap_outer_arc_polyline_cm,
    electrode_sector_outer_arc_polyline_cm,
    fabric_slices_square_half_side_cm,
    fabric_slices_square_side_cm,
    inter_sector_gap_outer_arc_length_cm,
    iter_board_drill_hole_centers_cm,
    iter_electrode_slices,
    ring_annular_gap_radial_cm,
    ring_center_radii,
    ring_center_spacing_cm,
    ring_circle_cut_polylines_cm,
    strip_footprint_polygon_cm,
    strip_long_edge_segments,
)
from .params import (
    FIELD_SPEC,
    OUTER_ARC_TAB_LEVEL_MAX,
    Params,
    outer_arc_tab_width_cm,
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
from .svg_export import build_svg_board, build_svg_fabric_rings, build_svg_fabric_slices

LAYER_NAMES = (
    "fabric_rings",
    "fabric_slices",
    "board",
    "all_layers",
)

# Minimum preview canvas size; actual size follows the window (see _preview_canvas_dims).
CANVAS_SIZE = 720
# Preview only: tight margin in cm (exports still use 1 cm SVG margin). Smaller = larger on-screen.
PREVIEW_MARGIN_CM = 0.02
# Use this fraction of the shorter canvas half-axis for the unified content radius (fit-to-canvas).
PREVIEW_FIT = 0.99
REDRAW_MS = 100
SIDEBAR_MIN = 340

PREVIEW_STROKE = "#ff0000"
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
    tab_cm: float,
    use_tab: bool,
) -> None:
    if use_tab and tab_cm > 0:
        for ch in ring_circle_cut_polylines_cm(r_cm, tab_cm):
            flat: list[float] = []
            for x, y in ch:
                px, py = _cm_to_canvas(x, y, cx, cy, scale)
                flat.extend([px, py])
            if len(flat) >= 4:
                canvas.create_line(*flat, fill=PREVIEW_STROKE, width=1)
    else:
        r_px = r_cm * scale
        canvas.create_oval(cx - r_px, cy - r_px, cx + r_px, cy + r_px, outline=PREVIEW_STROKE, width=1)


def _preview_board_drill_holes(canvas: tk.Canvas, cx: float, cy: float, p: Params, scale: float) -> None:
    if p.board_drill_hole_diameter <= 0:
        return
    r_px = (p.board_drill_hole_diameter / 2.0) * scale
    for x, y in iter_board_drill_hole_centers_cm(p):
        px, py = _cm_to_canvas(x, y, cx, cy, scale)
        canvas.create_oval(px - r_px, py - r_px, px + r_px, py + r_px, outline=PREVIEW_STROKE, width=1)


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
        leg = [
            f"ring_count = {p.ring_count}",
            f"ring_center diameter: {p.ring_center_diameter_min:.3g}–{p.ring_center_diameter_max:.3g} cm",
            f"outer_arc_tab arc: {tab:.3g} cm (level {p.outer_arc_tab_level})",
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
    tab = outer_arc_tab_width_cm(p)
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
                f"square side = {sq:.3g} cm (φ electrode + {p.slice_square_side_extra_cm:.3g})",
                f"sector_count = {n}  →  {ang:.3g}°/sector",
                f"outer_arc_tab: {tab:.3g} cm/end (level {p.outer_arc_tab_level})",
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
    if p.board_drill_hole_diameter <= 0:
        lines.append("board_drill_hole_diameter = 0 (no holes)")
        if include_legend:
            _preview_legend(canvas, lines)
        return

    lines.append(f"board_drill_hole_diameter = {p.board_drill_hole_diameter:.3g} cm")
    if include_legend:
        _preview_legend(canvas, lines)

    r0 = ring_center_radii(p)[0]
    _preview_dim_horizontal_cm(
        canvas,
        cx,
        cy,
        scale,
        0.0,
        r0,
        frac_y_radial * half_cm,
        f"R to inner holes = {r0:.3g} cm",
    )
    hx, hy = _cm_to_canvas(r0, 0.0, cx, cy, scale)
    canvas.create_text(
        hx,
        hy - 16.0,
        text=f"φ hole {p.board_drill_hole_diameter:.3g} cm",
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
    tab = outer_arc_tab_width_cm(p)
    gap_len = inter_sector_gap_outer_arc_length_cm(p)
    hole_line = (
        f"board drill φ {p.board_drill_hole_diameter:.3g} cm"
        if p.board_drill_hole_diameter > 0
        else "board holes off"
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
        f"square side {fabric_slices_square_side_cm(p):.3g} cm (φ + {p.slice_square_side_extra_cm:.3g})  |  "
        f"electrode R {re:.3g} cm  |  strip {p.strip_width:.3g}  |  "
        f"{p.sector_count} × {360.0 / p.sector_count:.3g}°",
        f"slice gap @ outer {gap_len:.3g} cm  |  outer_arc_tab {tab:.3g} cm (level {p.outer_arc_tab_level})",
        "— Board —",
        f"board outer φ {p.board_outer_diameter:.3g} cm  |  {hole_line}",
    ]
    _preview_legend(canvas, lines)


def draw_preview(canvas: tk.Canvas, p: Params, layer: str) -> None:
    """All tabs share one cm→px scale; scale fits unified extent to the current canvas (adaptive)."""
    cx, cy, w, h = _preview_canvas_dims(canvas)
    canvas.delete("all")
    canvas.create_rectangle(0, 0, w, h, fill=PREVIEW_BG, outline="#d4d4d4")
    canvas.create_line(0, cy, w, cy, fill="#f0f0f0")
    canvas.create_line(cx, 0, cx, h, fill="#f0f0f0")

    half = content_radius_unified_cm(p) + PREVIEW_MARGIN_CM
    r_fit = min(cx, cy)
    scale = r_fit * PREVIEW_FIT / half

    if layer == "board":
        if p.board_drill_hole_diameter <= 0:
            canvas.create_text(
                cx,
                cy,
                text="Board layer: no outer outline.\nSet board_drill_hole_diameter > 0 for holes.",
                fill="#737373",
                justify=tk.CENTER,
            )
        else:
            _preview_board_drill_holes(canvas, cx, cy, p, scale)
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
        tab_cm = outer_arc_tab_width_cm(p)
        for sector_i, (_r0, r1, cdeg, span) in enumerate(iter_electrode_slices(p)):
            arc_pts = electrode_sector_outer_arc_polyline_cm(sector_i, p, tab_cm)
            flat: list[float] = []
            for x, y in arc_pts:
                px, py = _cm_to_canvas(x, y, cx, cy, scale)
                flat.extend([px, py])
            if len(flat) >= 4:
                canvas.create_line(*flat, fill=PREVIEW_STROKE, width=1)
        for gap_lo in range(p.sector_count):
            gap_pts = electrode_inter_sector_gap_outer_arc_polyline_cm(gap_lo, p)
            gflat: list[float] = []
            for x, y in gap_pts:
                px, py = _cm_to_canvas(x, y, cx, cy, scale)
                gflat.extend([px, py])
            if len(gflat) >= 4:
                canvas.create_line(*gflat, fill=PREVIEW_STROKE, width=1)
        for i in range(p.sector_count):
            for (x0, y0), (x1, y1) in strip_long_edge_segments(i, p):
                ax, ay = _cm_to_canvas(x0, y0, cx, cy, scale)
                bx, by = _cm_to_canvas(x1, y1, cx, cy, scale)
                canvas.create_line(ax, ay, bx, by, fill=PREVIEW_STROKE, width=1)
        hs = fabric_slices_square_half_side_cm(p)
        canvas.create_rectangle(
            cx - hs * scale,
            cy - hs * scale,
            cx + hs * scale,
            cy + hs * scale,
            outline=PREVIEW_STROKE,
            width=1,
        )

    if layer in ("fabric_rings", "all_layers"):
        ring_tab_cm = outer_arc_tab_width_cm(p)
        for rc in ring_center_radii(p):
            r_in = max(0.0, rc - p.ring_width / 2.0)
            r_out = rc + p.ring_width / 2.0
            if r_in > 0:
                _preview_ring_boundary_stroke(
                    canvas, cx, cy, r_in, scale, tab_cm=ring_tab_cm, use_tab=p.ring_tab_on_inner
                )
            _preview_ring_boundary_stroke(
                canvas, cx, cy, r_out, scale, tab_cm=ring_tab_cm, use_tab=p.ring_tab_on_outer
            )
        if layer == "all_layers":
            _preview_board_drill_holes(canvas, cx, cy, p, scale)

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
                ttk.Entry(form, textvariable=v, width=14).grid(row=row, column=1, sticky=tk.EW, pady=3)
        form.columnconfigure(1, weight=1)

        tab_bar = ttk.Frame(sidebar)
        tab_bar.pack(fill=tk.X, pady=(6, 0))
        ttk.Label(
            tab_bar,
            text="Outer arc tab (0–4 · per end: level × d/200)",
            font=("TkDefaultFont", 9),
        ).pack(anchor=tk.W)
        _tab_scale = ttk.Scale(tab_bar, from_=0, to=4, orient=tk.HORIZONTAL, takefocus=0)

        def _sync_tab_scale(_v: str = "") -> None:
            try:
                tv = int(float(self._vars["outer_arc_tab_level"].get()))
            except (ValueError, tk.TclError):
                return
            tv = max(0, min(OUTER_ARC_TAB_LEVEL_MAX, tv))
            _tab_scale.set(float(tv))

        self._vars["outer_arc_tab_level"].trace_add("write", lambda *_a: _sync_tab_scale())
        _tab_scale.configure(
            command=lambda v: self._vars["outer_arc_tab_level"].set(str(int(round(float(v)))))
        )
        _tab_scale.pack(fill=tk.X)
        _sync_tab_scale()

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

        for name in LAYER_NAMES:
            draw_preview(self._canvases[name], p, name)
        self._status_var.set(
            "Cut outlines: red stroke only, 1 cm margin, 1 SVG unit = 1 cm. "
            "Preview: fit-to-window; light-blue pizza fill not exported; blue dimension text/lines are preview-only. "
            "Export all → Downloads: 6 files to ~/Downloads (overwrites same names)."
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
        }
        try:
            for name, svg in files.items():
                (folder / name).write_text(svg, encoding="utf-8")
        except OSError as e:
            messagebox.showerror("Save failed", str(e))
            return
        messagebox.showinfo("Saved", f"Wrote {len(files)} SVG files (rings, slices, board) to:\n{folder.resolve()}")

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
            f"Wrote fabric_rings.pdf, fabric_slices.pdf, and board.pdf to:\n{folder.resolve()}",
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
        }
        try:
            for name, svg in svgs.items():
                (folder / name).write_text(svg, encoding="utf-8")
            export_cut_pdfs(p, folder)
        except Exception as e:
            messagebox.showerror("Export failed", str(e))
            return
        self._status_var.set(f"Exported 6 files to {folder.resolve()}")
        messagebox.showinfo(
            "Exported",
            f"Wrote 6 files (fabric_rings.svg, fabric_slices.svg, board.svg, "
            f"fabric_rings.pdf, fabric_slices.pdf, board.pdf) to:\n{folder.resolve()}",
        )


def main() -> None:
    root = tk.Tk()
    root.title("Fabric Pattern Generator")
    root.minsize(1180, 760)
    FabricPatternApp(root)
    root.mainloop()
