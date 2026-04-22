"""Geometry in centimeters (origin = mat center). Used by SVG export and preview."""

from __future__ import annotations

import math

from .params import Params

# 1 user unit in SVG = 1 cm; viewBox margin around content (cm).
SVG_MARGIN_CM = 1.0


def ring_center_radii(p: Params) -> list[float]:
    if p.ring_count < 1:
        raise ValueError("ring_count must be >= 1")
    if p.ring_center_radius_max < p.ring_center_radius_min:
        raise ValueError("ring_center_diameter_max must be >= ring_center_diameter_min")
    if p.ring_count == 1:
        return [(p.ring_center_radius_min + p.ring_center_radius_max) / 2.0]
    span = p.ring_center_radius_max - p.ring_center_radius_min
    return [
        p.ring_center_radius_min + span * i / (p.ring_count - 1) for i in range(p.ring_count)
    ]


def ring_center_spacing_cm(p: Params) -> float | None:
    """Radial distance between adjacent ring centers (same for all gaps); None if only one ring."""
    if p.ring_count < 2:
        return None
    return (p.ring_center_radius_max - p.ring_center_radius_min) / (p.ring_count - 1)


def ring_annular_gap_radial_cm(p: Params) -> float | None:
    """
    Radial gap between adjacent annuli: inner ring outer edge to outer ring inner edge
    on the same radial line (center spacing minus ring_width). None if only one ring.
    """
    s = ring_center_spacing_cm(p)
    if s is None:
        return None
    return s - p.ring_width


def fabric_slices_square_side_cm(p: Params) -> float:
    """Axis-aligned square cut around electrode: side = electrode_outer_diameter + slice_square_side_extra_cm."""
    return float(p.electrode_outer_diameter) + float(p.slice_square_side_extra_cm)


def fabric_slices_square_half_side_cm(p: Params) -> float:
    return fabric_slices_square_side_cm(p) / 2.0


def iter_board_drill_hole_centers_cm(p: Params):
    """
    Board-layer drill holes at the same radii/angles as ring centers: innermost ring first;
    per ring 0°, 90°, 180°, 270° on that ring's center radius. Yields (x, y) in cm.
    No yields if board_drill_hole_diameter is 0.
    """
    if p.board_drill_hole_diameter <= 0:
        return
    for rc in ring_center_radii(p):
        for deg in (0, 90, 180, 270):
            rad = math.radians(deg)
            yield (rc * math.cos(rad), rc * math.sin(rad))


def beat_center_degrees(i: int, p: Params) -> float:
    return (360.0 / p.sector_count) * i


def iter_electrode_slices(p: Params) -> list[tuple[float, float, float, float]]:
    """(r_in, r_out, center_deg, span_deg) — full pizza from center."""
    r_out = p.electrode_outer_radius
    span = 360.0 / p.sector_count
    return [(0.0, r_out, beat_center_degrees(i, p) + span / 2.0, span) for i in range(p.sector_count)]


def _intersect_infinite_rays(
    s0: tuple[float, float],
    u: tuple[float, float],
    s1: tuple[float, float],
    v: tuple[float, float],
) -> tuple[float, float] | None:
    """Return (t, s) with s0 + t u = s1 + s v, or None if parallel."""
    dx = s1[0] - s0[0]
    dy = s1[1] - s0[1]
    det_uv = u[0] * v[1] - u[1] * v[0]
    if abs(det_uv) < 1e-15:
        return None
    t = (dx * v[1] - dy * v[0]) / det_uv
    s = (dx * u[1] - dy * u[0]) / det_uv
    return (t, s)


def _outer_only_starts(inter: tuple[float, float] | None, r_len: float) -> tuple[float, float]:
    """
    Where two strips cross inside (0, R), keep the ray segment from the intersection *outward*
    to r_len (drop the hub-side [0, t)). Returns (t_first, t_second) start parameters on each ray.
    """
    if inter is None:
        return (0.0, 0.0)
    t, s = inter
    if t > 0 and s > 0 and t < r_len - 1e-12 and s < r_len - 1e-12:
        return (t, s)
    return (0.0, 0.0)


def _strip_edge_start_dir(theta_rad: float, y_local: float) -> tuple[tuple[float, float], tuple[float, float]]:
    """Inner endpoint and unit direction (radial outward) for local edge y = y_local."""
    c, s = math.cos(theta_rad), math.sin(theta_rad)
    return ((-y_local * s, y_local * c), (c, s))


def strip_long_edge_segments(i: int, p: Params) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Two long edges; hub-side of each X is removed, outer span from intersection to r_len kept."""
    n = p.sector_count
    r_len = p.electrode_outer_radius
    half_w = p.strip_width / 2.0

    th_i = math.radians(beat_center_degrees(i, p))
    th_im = math.radians(beat_center_degrees((i - 1) % n, p))
    th_ip = math.radians(beat_center_degrees((i + 1) % n, p))

    s_m, u_m = _strip_edge_start_dir(th_i, -half_w)
    s_pim, u_pim = _strip_edge_start_dir(th_im, half_w)
    inter_lo = _intersect_infinite_rays(s_m, u_m, s_pim, u_pim)
    t_m, _t_prev = _outer_only_starts(inter_lo, r_len)

    s_p, u_p = _strip_edge_start_dir(th_i, half_w)
    s_mip, u_mip = _strip_edge_start_dir(th_ip, -half_w)
    inter_hi = _intersect_infinite_rays(s_p, u_p, s_mip, u_mip)
    t_p, _t_next = _outer_only_starts(inter_hi, r_len)

    start_m = (s_m[0] + t_m * u_m[0], s_m[1] + t_m * u_m[1])
    end_m = (s_m[0] + r_len * u_m[0], s_m[1] + r_len * u_m[1])
    start_p = (s_p[0] + t_p * u_p[0], s_p[1] + t_p * u_p[1])
    end_p = (s_p[0] + r_len * u_p[0], s_p[1] + r_len * u_p[1])
    return [(start_m, end_m), (start_p, end_p)]


def strip_long_edges_path_d(i: int, p: Params) -> str:
    parts: list[str] = []
    for (x0, y0), (x1, y1) in strip_long_edge_segments(i, p):
        parts.append(f"M {x0:.6g} {y0:.6g} L {x1:.6g} {y1:.6g}")
    return " ".join(parts)


def strip_footprint_polygon_cm(i: int, p: Params) -> list[tuple[float, float]]:
    """Strip quadrilateral (cm); GUI preview: subtract from pizza wedge fill."""
    theta = math.radians(beat_center_degrees(i, p))
    r_len = p.electrode_outer_radius
    half_w = p.strip_width / 2.0
    c, s = math.cos(theta), math.sin(theta)

    def rot(x: float, y: float) -> tuple[float, float]:
        return (x * c - y * s, x * s + y * c)

    return [
        rot(0.0, -half_w),
        rot(r_len, -half_w),
        rot(r_len, half_w),
        rot(0.0, half_w),
    ]


def annular_sector_polygons_cm(
    r_inner: float, r_outer: float, center_deg: float, span_deg: float, nseg: int = 36
) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    half = span_deg / 2.0
    a0 = math.radians(center_deg - half)
    a1 = math.radians(center_deg + half)
    nseg = max(2, nseg)

    def pt(r: float, a: float) -> tuple[float, float]:
        return (r * math.cos(a), r * math.sin(a))

    outer = [pt(r_outer, a0 + (a1 - a0) * i / nseg) for i in range(nseg + 1)]
    if r_inner <= 0:
        inner: list[tuple[float, float]] = []
    else:
        inner = [pt(r_inner, a1 - (a1 - a0) * i / nseg) for i in range(nseg + 1)]
    return outer, inner


def _line_unit_direction_circle_intersections(
    px: float, py: float, ux: float, uy: float, R: float
) -> list[tuple[float, float]]:
    """Infinite line (px,py) + t*(ux,uy), |U|=1, intersect circle x^2+y^2=R^2."""
    pu = px * ux + py * uy
    pp = px * px + py * py - R * R
    disc = pu * pu - pp
    if disc < -1e-12:
        return []
    if disc < 0:
        disc = 0.0
    sd = math.sqrt(disc)
    t1 = -pu - sd
    t2 = -pu + sd
    return [(px + t1 * ux, py + t1 * uy), (px + t2 * ux, py + t2 * uy)]


def _polar_deg(xy: tuple[float, float]) -> float:
    return (math.degrees(math.atan2(xy[1], xy[0])) + 360.0) % 360.0


def _angle_in_sector_deg(a_deg: float, sector_lo_deg: float, span_deg: float) -> bool:
    """a_deg in electrode sector [sector_lo, sector_lo+span] (handles last sector meeting 0°)."""
    lo = sector_lo_deg % 360.0
    hi = sector_lo_deg + span_deg
    a = (a_deg % 360.0 + 360.0) % 360.0
    if hi <= 360.0 + 1e-7:
        if hi >= 360.0 - 1e-5:
            return a >= lo - 1e-2 or a <= 1e-2
        return (lo - 1e-2) <= a <= (hi + 1e-2)
    hi_mod = hi % 360.0
    return a >= lo - 1e-2 or a <= hi_mod + 1e-2


def _pick_strip_outer_hit(
    theta_deg: float, y_local: float, R: float, sector_lo_deg: float, span_deg: float
) -> tuple[float, float] | None:
    """Intersection of strip long edge with r=R; prefer outward (larger t along radial), in sector wedge."""
    th = math.radians(theta_deg)
    c, s = math.cos(th), math.sin(th)
    px = -y_local * s
    py = y_local * c
    hits = _line_unit_direction_circle_intersections(px, py, c, s, R)
    if not hits:
        return None

    def proj_t(xy: tuple[float, float]) -> float:
        hx, hy = xy
        return (hx - px) * c + (hy - py) * s

    for cand in sorted(hits, key=proj_t, reverse=True):
        if _angle_in_sector_deg(_polar_deg(cand), sector_lo_deg, span_deg):
            return cand
    return max(hits, key=proj_t)


def electrode_sector_outer_arc_endpoints_strip_edges(
    sector_i: int, p: Params
) -> tuple[tuple[float, float], tuple[float, float]]:
    """
    Outer electrode arc endpoints: intersections of strip *rectangle long edges* (±strip_width/2)
    with the electrode circle — not the strip centerline ∩ circle.
    Lower angle boundary (beat i): strip i, local y = +half_w (into sector CCW).
    Upper boundary (beat i+1): strip i+1, local y = -half_w (into sector CW).
    """
    R = p.electrode_outer_radius
    half_w = p.strip_width / 2.0
    n = p.sector_count
    span_deg = 360.0 / n
    lo_deg = beat_center_degrees(sector_i, p)
    p_lo = _pick_strip_outer_hit(beat_center_degrees(sector_i, p), half_w, R, lo_deg, span_deg)
    p_hi = _pick_strip_outer_hit(beat_center_degrees((sector_i + 1) % n, p), -half_w, R, lo_deg, span_deg)
    if p_lo is None or p_hi is None:
        outer, _ = annular_sector_polygons_cm(
            0.0, R, beat_center_degrees(sector_i, p) + span_deg / 2.0, span_deg
        )
        return (outer[0], outer[-1]) if len(outer) >= 2 else ((R, 0.0), (R, 0.0))
    return (p_lo, p_hi)


def _strip_long_line_outer_hit(theta_deg: float, y_local: float, R: float) -> tuple[float, float]:
    """Outer intersection (larger t along radial) of strip long edge with circle r=R."""
    th = math.radians(theta_deg)
    c, s = math.cos(th), math.sin(th)
    px = -y_local * s
    py = y_local * c
    hits = _line_unit_direction_circle_intersections(px, py, c, s, R)
    if not hits:
        return (R * math.cos(th), R * math.sin(th))
    return max(hits, key=lambda q: (q[0] - px) * c + (q[1] - py) * s)


def polyline_short_arc_two_points_on_circle(
    R: float, p_a: tuple[float, float], p_b: tuple[float, float], nseg: int
) -> list[tuple[float, float]]:
    """Shorter arc on r=R between two points on the circle."""
    a0 = math.atan2(p_a[1], p_a[0])
    a1 = math.atan2(p_b[1], p_b[0])
    d_ccw = (a1 - a0 + 2 * math.pi) % (2 * math.pi)
    if d_ccw <= math.pi:
        span = d_ccw
        ang0 = a0
    else:
        span = 2 * math.pi - d_ccw
        ang0 = a1
    pts: list[tuple[float, float]] = []
    for i in range(nseg + 1):
        t = i / nseg
        ang = ang0 + t * span
        pts.append((R * math.cos(ang), R * math.sin(ang)))
    return pts


def electrode_inter_sector_gap_outer_arc_polyline_cm(sector_lo: int, p: Params, nseg: int = 20) -> list[tuple[float, float]]:
    """
    Outer rim arc between electrode sector sector_lo and sector_lo+1: on r=R from
    strip (sector_lo+1) -w/2 ∩ circle to strip (sector_lo+1) +w/2 ∩ circle (short arc = gap).
    """
    R = p.electrode_outer_radius
    half_w = p.strip_width / 2.0
    n = p.sector_count
    k = (sector_lo + 1) % n
    th_k = beat_center_degrees(k, p)
    p_m = _strip_long_line_outer_hit(th_k, -half_w, R)
    p_p = _strip_long_line_outer_hit(th_k, half_w, R)
    return polyline_short_arc_two_points_on_circle(R, p_m, p_p, nseg)


def inter_sector_gap_outer_arc_length_cm(p: Params) -> float:
    """Polyline length along outer rim (r = electrode outer) of the cut gap between two adjacent sectors."""
    pts = electrode_inter_sector_gap_outer_arc_polyline_cm(0, p)
    if len(pts) < 2:
        return 0.0
    return sum(
        math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        for i in range(len(pts) - 1)
    )


def path_d_from_points(pts: list[tuple[float, float]]) -> str:
    if len(pts) < 2:
        return ""
    parts = [f"M {pts[0][0]:.6g} {pts[0][1]:.6g}"]
    for x, y in pts[1:]:
        parts.append(f"L {x:.6g} {y:.6g}")
    return " ".join(parts)


def ring_circle_cut_polylines_cm(
    radius: float, gap_arc_len_cm: float, nseg_per_arc: int = 40
) -> list[list[tuple[float, float]]]:
    """
    Polylines for a circle of r = radius with two uncut (no laser) arcs, centered at 0° and 180°
    (math coords: θ=0 on +x), each of arc length gap_arc_len_cm. Returns one or two open chains.
    """
    if radius <= 0:
        return []
    if gap_arc_len_cm <= 0:
        pts: list[tuple[float, float]] = []
        n = max(3, nseg_per_arc)
        for i in range(n + 1):
            ang = 2.0 * math.pi * (i / n)
            pts.append((radius * math.cos(ang), radius * math.sin(ang)))
        return [pts]
    # Clamp so the two gaps do not overlap: 2 * gap_len < 2π r
    max_gap = math.pi * radius * (1.0 - 1e-9)
    g = min(gap_arc_len_cm, max_gap)
    dt = g / radius

    def sample_arc(a0: float, a1: float) -> list[tuple[float, float]]:
        n = max(2, nseg_per_arc)
        out: list[tuple[float, float]] = []
        for i in range(n + 1):
            t = i / n
            ang = a0 + t * (a1 - a0)
            out.append((radius * math.cos(ang), radius * math.sin(ang)))
        return out

    arc_lo = sample_arc(dt / 2.0, math.pi - dt / 2.0)
    arc_hi = sample_arc(math.pi + dt / 2.0, 2.0 * math.pi - dt / 2.0)
    return [arc_lo, arc_hi]


def ring_circle_cut_path_d_cm(radius: float, gap_arc_len_cm: float) -> str:
    """SVG d= for cut lines: gaps (tabs) at 0° and 180° when gap_arc_len_cm > 0; else closed-ish full circle polyline."""
    parts: list[str] = []
    for ch in ring_circle_cut_polylines_cm(radius, gap_arc_len_cm):
        d = path_d_from_points(ch)
        if d:
            parts.append(d)
    return " ".join(parts)


def electrode_sector_outer_arc_polyline_cm(
    sector_i: int, p: Params, tab_arc_cm_per_end: float, nseg: int = 48
) -> list[tuple[float, float]]:
    """
    Arc on circle r = electrode_outer_radius from strip-edge vertices; optional tab trim along arc length.
    """
    R = p.electrode_outer_radius
    p_lo, p_hi = electrode_sector_outer_arc_endpoints_strip_edges(sector_i, p)
    a_lo = math.atan2(p_lo[1], p_lo[0])
    a_hi = math.atan2(p_hi[1], p_hi[0])
    span_a = (a_hi - a_lo + 2 * math.pi) % (2 * math.pi)
    if span_a < 1e-12:
        return []
    if tab_arc_cm_per_end <= 0:
        a0 = a_lo
        a1 = a_lo + span_a
    else:
        dt = tab_arc_cm_per_end / R
        if 2 * dt >= span_a - 1e-9:
            return []
        a0 = a_lo + dt
        a1 = a_lo + span_a - dt
    pts: list[tuple[float, float]] = []
    for i in range(nseg + 1):
        t = i / nseg
        ang = a0 + t * (a1 - a0)
        pts.append((R * math.cos(ang), R * math.sin(ang)))
    return pts


def outer_sector_arc_path_d(
    r_outer: float,
    center_deg: float,
    span_deg: float,
    tab_arc_cm_per_end: float = 0.0,
    *,
    sector_i: int | None = None,
    p: Params | None = None,
) -> str:
    """
    Open path: electrode outer arc between strip-edge ∩ circle vertices.
    Pass sector_i and p for correct geometry; r_outer/center_deg/span_deg kept for call-site compat (ignored when sector_i set).
    """
    if sector_i is not None and p is not None:
        pts = electrode_sector_outer_arc_polyline_cm(sector_i, p, tab_arc_cm_per_end)
    else:
        outer, _ = annular_sector_polygons_cm(0.0, r_outer, center_deg, span_deg)
        if not outer:
            return ""
        if tab_arc_cm_per_end <= 0:
            pts = outer
        else:
            pts = _polyline_trim_both_ends_cm_legacy(outer, tab_arc_cm_per_end, tab_arc_cm_per_end)
    if len(pts) < 2:
        return ""
    parts = [f"M {pts[0][0]:.6g} {pts[0][1]:.6g}"]
    for x, y in pts[1:]:
        parts.append(f"L {x:.6g} {y:.6g}")
    return " ".join(parts)


def _polyline_trim_both_ends_cm_legacy(
    pts: list[tuple[float, float]], trim_start_cm: float, trim_end_cm: float
) -> list[tuple[float, float]]:
    if len(pts) < 2:
        return []
    cum = [0.0]
    for i in range(1, len(pts)):
        d = math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
        cum.append(cum[-1] + d)
    total = cum[-1]
    if total < 1e-12:
        return []
    ts = max(0.0, trim_start_cm)
    te = max(0.0, trim_end_cm)
    max_each = total * 0.5 - 1e-6
    ts = min(ts, max_each)
    te = min(te, max_each)
    if ts + te >= total - 1e-9:
        return []
    s_lo = ts
    s_hi = total - te
    if s_hi <= s_lo + 1e-9:
        return []

    def _interp_along_polyline(
        pts2: list[tuple[float, float]], cum2: list[float], s: float
    ) -> tuple[float, float]:
        if s <= cum2[0]:
            return pts2[0]
        if s >= cum2[-1]:
            return pts2[-1]
        for j in range(len(cum2) - 1):
            if cum2[j] <= s <= cum2[j + 1]:
                if abs(cum2[j + 1] - cum2[j]) < 1e-15:
                    return pts2[j]
                tt = (s - cum2[j]) / (cum2[j + 1] - cum2[j])
                return (
                    pts2[j][0] + tt * (pts2[j + 1][0] - pts2[j][0]),
                    pts2[j][1] + tt * (pts2[j + 1][1] - pts2[j][1]),
                )
        return pts2[-1]

    out: list[tuple[float, float]] = [_interp_along_polyline(pts, cum, s_lo)]
    for j in range(len(pts)):
        if s_lo + 1e-9 < cum[j] < s_hi - 1e-9:
            out.append(pts[j])
    out.append(_interp_along_polyline(pts, cum, s_hi))
    dedup: list[tuple[float, float]] = [out[0]]
    for q in out[1:]:
        if math.hypot(q[0] - dedup[-1][0], q[1] - dedup[-1][1]) > 1e-7:
            dedup.append(q)
    return dedup


def content_radius_cm(p: Params) -> float:
    """Max radius from origin that any cut geometry reaches (cm)."""
    centers = ring_center_radii(p)
    ring_env = max(centers) + p.ring_width / 2.0
    return max(ring_env, content_radius_slices_only_cm(p), p.board_outer_radius)


def content_radius_rings_only_cm(p: Params) -> float:
    """Bounding radius for ring cut lines only."""
    centers = ring_center_radii(p)
    return max(centers) + p.ring_width / 2.0


def content_radius_slices_only_cm(p: Params) -> float:
    """Bounding radius for sector + strip cut lines + outer square corners."""
    elec_r = p.electrode_outer_radius
    strip_r = math.hypot(elec_r, p.strip_width / 2.0)
    h = fabric_slices_square_half_side_cm(p)
    square_corner_r = h * math.sqrt(2.0)
    return max(elec_r, strip_r, square_corner_r)


def content_radius_board_cm(p: Params) -> float:
    """board_outer_radius — used for validation vs drill extent, not for viewBox zoom."""
    return p.board_outer_radius


def content_radius_board_drill_extent_cm(p: Params) -> float:
    """Outermost board drill hole edge from origin (cm). 0 if board_drill_hole_diameter is 0."""
    if p.board_drill_hole_diameter <= 0:
        return 0.0
    max_rc = max(ring_center_radii(p))
    return max_rc + p.board_drill_hole_diameter / 2.0


def content_radius_unified_cm(p: Params) -> float:
    """
    Max of rings / slices / board drill pattern — same framing for preview and stacked SVGs.

    Does not use board_outer_diameter: that parameter can be much larger than the fabric and
    would shrink the whole drawing to a tiny blob in the center if used as the view extent.
    """
    return max(
        content_radius_rings_only_cm(p),
        content_radius_slices_only_cm(p),
        content_radius_board_drill_extent_cm(p),
    )


def view_box_half_extent_for_radius(content_radius: float) -> float:
    return content_radius + SVG_MARGIN_CM
