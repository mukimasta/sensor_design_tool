"""Geometry in centimeters (origin = mat center). Used by SVG export and preview."""

from __future__ import annotations

import math

from .params import Params, outer_arc_tab_width_cm, strip_inner_tab_width_cm

# 1 user unit in SVG = 1 cm; viewBox margin around content (cm).
SVG_MARGIN_CM = 1.0

# Registration fiducials: 1 mm diameter circles at electrode square corners (see fiducial_centers_cm).
FIDUCIAL_DIAMETER_CM = 0.1
FIDUCIAL_RADIUS_CM = FIDUCIAL_DIAMETER_CM / 2.0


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


def largest_ring_outer_radius_cm(p: Params) -> float:
    """Outer radius of the largest fabric ring: R_center_max + ring_width/2 (φ_outer_max = φ_center_max + ring_width)."""
    return p.ring_center_radius_max + p.ring_width / 2.0


def ring_annular_gap_radial_cm(p: Params) -> float | None:
    """
    Radial gap between adjacent annuli: inner ring outer edge to outer ring inner edge
    on the same radial line (center spacing minus ring_width). None if only one ring.
    """
    s = ring_center_spacing_cm(p)
    if s is None:
        return None
    return s - p.ring_width


def slice_merge_boundary_radius_cm(p: Params) -> float | None:
    """Radius at the center of the gap after ring m, or None when slice merging is disabled/invalid."""
    m = int(p.slice_merge_ring_index)
    if m < 0 or p.sector_count % 2 != 0:
        return None
    radii = ring_center_radii(p)
    if m >= len(radii) - 1:
        return None
    r_m_out = radii[m] + p.ring_width / 2.0
    r_next_in = radii[m + 1] - p.ring_width / 2.0
    return (r_m_out + r_next_in) / 2.0


def fabric_slices_square_side_cm(p: Params) -> float:
    """Axis-aligned square cut around electrode: side = fabric_square_side_cm."""
    return float(p.fabric_square_side_cm)


def fabric_slices_square_half_side_cm(p: Params) -> float:
    return fabric_slices_square_side_cm(p) / 2.0


# Board slot: one rounded rect per ring, center on ring **outer** circle; 0° / 180° by ring index (inner=0).
# Long edge tangential, short along radial. Single size param scales W_tan and W_rad.
BOARD_SLOT_TANGENT_SCALE = 1.0
BOARD_SLOT_RADIAL_SCALE = 0.5
BOARD_SLOT_RRECT_CORNER_FRAC = 0.2
# Fabric ring tab (no-cut arc) at the same azimuth as the board slot: 0.8 × slot long edge (tangent)
RING_TAB_HOLE_ALIGN_SCALE = 0.8
# Simplified inter-ring tail: extend the current ring's outer a_lo side by 2 mm.
SIMPLIFIED_TAIL_A_LO_EXTRA_TAB_CM = 0.2
# Extra slice-edge no-cut tabs in the gaps immediately outside these 1-based ring numbers.
# The merge gap from slice_merge_ring_index is added automatically.
SLICE_EDGE_TAB_AFTER_RING_NUMBERS = (5,)


def board_slot_tangent_radial_rx_cm(p: Params) -> tuple[float, float, float]:
    """If board_slot_size_cm > 0: (w_tan, w_rad, corner_r). Otherwise (0,0,0)."""
    s = float(p.board_slot_size_cm)
    if s <= 0.0:
        return (0.0, 0.0, 0.0)
    w_tan = s * BOARD_SLOT_TANGENT_SCALE
    w_rad = s * BOARD_SLOT_RADIAL_SCALE
    r_c = min(w_tan, w_rad) * BOARD_SLOT_RRECT_CORNER_FRAC
    m = 0.5 * min(w_tan, w_rad)
    r_c = min(r_c, m)
    return (w_tan, w_rad, r_c)


def _rrect_s_v_path_points(
    w: float, h: float, r_corner: float, n_arc: int = 6
) -> list[tuple[float, float]]:
    """
    (s, v) CCW, centered at 0, s = tangential axis, v = radial axis; y-up in local 2D.
    """
    w2, h2 = w * 0.5, h * 0.5
    if w <= 0 or h <= 0:
        return []
    r = min(float(r_corner), w2, h2)
    if r < 1e-9:
        return [(-w2, -h2), (w2, -h2), (w2, h2), (-w2, h2), (-w2, -h2)]
    c_br = (w2 - r, -h2 + r)
    c_tr = (w2 - r, h2 - r)
    c_tl = (-w2 + r, h2 - r)
    c_bl = (-w2 + r, -h2 + r)
    n_arc = max(2, n_arc)

    def add_arc(
        cxy: tuple[float, float], a0: float, a1: float, out: list[tuple[float, float]]
    ) -> None:
        for i in range(1, n_arc + 1):
            t = a0 + (a1 - a0) * (i / n_arc)
            x = cxy[0] + r * math.cos(t)
            y = cxy[1] + r * math.sin(t)
            if out and abs(x - out[-1][0]) < 1e-9 and abs(y - out[-1][1]) < 1e-9:
                continue
            out.append((x, y))

    out: list[tuple[float, float]] = [(-w2 + r, -h2)]
    out.append((w2 - r, -h2))
    add_arc(c_br, -0.5 * math.pi, 0.0, out)
    out.append((w2, h2 - r))
    add_arc(c_tr, 0.0, 0.5 * math.pi, out)
    out.append((-w2 + r, h2))
    add_arc(c_tl, 0.5 * math.pi, math.pi, out)
    out.append((-w2, -h2 + r))
    add_arc(c_bl, math.pi, 1.5 * math.pi, out)
    if abs(out[0][0] - out[-1][0]) < 1e-7 and abs(out[0][1] - out[-1][1]) < 1e-7:
        out.pop()
    return out


def _board_slot_world_path_points(
    p: Params, rc: float, ang_deg: float, w_tan: float, w_rad: float, r_c: float
) -> list[tuple[float, float]]:
    R = rc + p.ring_width * 0.5
    th = math.radians(ang_deg)
    tdx, tdy = -math.sin(th), math.cos(th)
    rdx, rdy = math.cos(th), math.sin(th)
    cx = R * math.cos(th)
    cy = R * math.sin(th)
    pts: list[tuple[float, float]] = []
    for s, v in _rrect_s_v_path_points(w_tan, w_rad, r_c):
        pts.append((cx + s * tdx + v * rdx, cy + s * tdy + v * rdy))
    return pts


def board_slot_path_d(p: Params, rc: float, ring_index: int) -> str:
    """One closed rounded-rect path d= for a ring, or "" if off."""
    w_tan, w_rad, r_c = board_slot_tangent_radial_rx_cm(p)
    if w_tan <= 0.0 or w_rad <= 0.0:
        return ""
    ang_deg = 0.0 if (ring_index % 2 == 0) else 180.0
    pts = _board_slot_world_path_points(p, rc, ang_deg, w_tan, w_rad, r_c)
    if len(pts) < 3:
        return ""
    parts = [f"M {pts[0][0]:.6g} {pts[0][1]:.6g}"]
    for x, y in pts[1:]:
        parts.append(f"L {x:.6g} {y:.6g}")
    if parts:
        parts.append("Z")
    return " ".join(parts)


def board_slot_path_ds_all_rings(p: Params) -> list[str]:
    """One path d= per ring (inner first), or empty if slots off."""
    if p.board_slot_size_cm <= 0.0:
        return []
    out: list[str] = []
    for i, rc in enumerate(ring_center_radii(p)):
        d = board_slot_path_d(p, rc, i)
        if d:
            out.append(d)
    return out


def board_slot_world_polylines_cm(p: Params) -> list[list[tuple[float, float]]]:
    """Closed polylines for preview (one per ring)."""
    w_tan, w_rad, r_c = board_slot_tangent_radial_rx_cm(p)
    if w_tan <= 0.0 or w_rad <= 0.0:
        return []
    out: list[list[tuple[float, float]]] = []
    for i, rc in enumerate(ring_center_radii(p)):
        ang = 0.0 if (i % 2 == 0) else 180.0
        pts = _board_slot_world_path_points(p, rc, ang, w_tan, w_rad, r_c)
        if len(pts) >= 2:
            out.append(pts)
    return out


def _board_slot_corner_farthest_radius(
    w_tan: float, w_rad: float, r_c: float, R: float, ang_deg: float
) -> float:
    th = math.radians(ang_deg)
    tdx, tdy = -math.sin(th), math.cos(th)
    rdx, rdy = math.cos(th), math.sin(th)
    cx, cy = R * math.cos(th), R * math.sin(th)
    m = 0.0
    for s, v in _rrect_s_v_path_points(w_tan, w_rad, r_c, n_arc=4):
        x, y = cx + s * tdx + v * rdx, cy + s * tdy + v * rdy
        m = max(m, math.hypot(x, y))
    return m


def board_slot_max_clearance_radius_cm(p: Params) -> float:
    """Outermost distance from origin that any board slot point reaches; 0 if none."""
    w_tan, w_rad, r_c = board_slot_tangent_radial_rx_cm(p)
    if w_tan <= 0.0 or w_rad <= 0.0:
        return 0.0
    m = 0.0
    for i, rc in enumerate(ring_center_radii(p)):
        R = rc + p.ring_width * 0.5
        ang = 0.0 if (i % 2 == 0) else 180.0
        m = max(m, _board_slot_corner_farthest_radius(w_tan, w_rad, r_c, R, ang))
    return m


def beat_center_degrees(i: int, p: Params) -> float:
    return (360.0 / p.sector_count) * i


def iter_electrode_slices(p: Params) -> list[tuple[float, float, float, float]]:
    """(r_in, r_out, center_deg, span_deg) — full pizza from center."""
    r_out = p.electrode_outer_radius
    span = 360.0 / p.sector_count
    return [(0.0, r_out, beat_center_degrees(i, p) + span / 2.0, span) for i in range(p.sector_count)]


def velostat_slice_centerline_polylines_cm(p: Params) -> list[list[tuple[float, float]]]:
    """Slice centerline cuts for velostat: no strip-width offset, preserving merge topology."""
    r_outer = fabric_slices_square_side_cm(p) / 2.0
    r_merge = slice_merge_boundary_radius_cm(p)
    n = p.sector_count
    out: list[list[tuple[float, float]]] = []

    def pt(radius: float, angle_rad: float) -> tuple[float, float]:
        return (radius * math.cos(angle_rad), radius * math.sin(angle_rad))

    def radial(angle_rad: float, r0: float, r1: float) -> list[tuple[float, float]]:
        return [pt(r0, angle_rad), pt(r1, angle_rad)]

    if r_merge is None:
        for i in range(n):
            a = math.radians(beat_center_degrees(i, p))
            out.append(radial(a, 0.0, r_outer))
        return out

    for i in range(n):
        a = math.radians(beat_center_degrees(i, p))
        out.append(radial(a, r_merge, r_outer))

    half_step = math.pi / n
    for sector_i in range(n):
        a0 = math.radians(beat_center_degrees(sector_i, p))
        a1 = math.radians(beat_center_degrees((sector_i + 1) % n, p))
        if sector_i % 2 == 1:
            out.append(polyline_short_arc_two_points_on_circle(r_merge, pt(r_merge, a0), pt(r_merge, a1), nseg=8))
        else:
            amid = a0 + half_step
            out.append(radial(amid, 0.0, r_merge))
            out.append(
                polyline_short_arc_two_points_on_circle(
                    r_merge, pt(r_merge, amid), pt(r_merge, a1), nseg=4
                )
            )
    return out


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


def _trim_strip_long_edge_segment_inner(
    start: tuple[float, float],
    end: tuple[float, float],
    trim_cm: float,
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Shorten the segment at the inner (hub-side) end by trim_cm along the line. None if no cut left."""
    if trim_cm <= 0:
        return (start, end)
    x0, y0 = start
    x1, y1 = end
    dx = x1 - x0
    dy = y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-12:
        return None
    if trim_cm >= length - 1e-9:
        return None
    s = trim_cm / length
    return ((x0 + s * dx, y0 + s * dy), (x1, y1))


def strip_long_edge_cut_segments(
    i: int, p: Params
) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """
    Long-edge segments as in SVG: same as strip_long_edge_segments but each inner end is pulled outward by
    strip_inner_tab_width_cm (linear along the cut).
    """
    t = strip_inner_tab_width_cm(p)
    out: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for seg in strip_long_edge_segments(i, p):
        trimmed = _trim_strip_long_edge_segment_inner(seg[0], seg[1], t)
        if trimmed is not None:
            out.append(trimmed)
    return out


def _segment_outer_part_from_radius(
    start: tuple[float, float],
    end: tuple[float, float],
    radius: float,
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Clip a segment to the part at r >= radius, assuming the segment runs broadly outward."""
    r0 = math.hypot(start[0], start[1])
    r1 = math.hypot(end[0], end[1])
    if r1 <= radius + 1e-9:
        return None
    if r0 >= radius - 1e-9:
        return (start, end)

    dx = end[0] - start[0]
    dy = end[1] - start[1]
    a = dx * dx + dy * dy
    if a < 1e-18:
        return None
    b = 2.0 * (start[0] * dx + start[1] * dy)
    c = start[0] * start[0] + start[1] * start[1] - radius * radius
    disc = b * b - 4.0 * a * c
    if disc < -1e-12:
        return None
    disc = max(0.0, disc)
    sd = math.sqrt(disc)
    roots = [(-b - sd) / (2.0 * a), (-b + sd) / (2.0 * a)]
    candidates = [t for t in roots if -1e-9 <= t <= 1.0 + 1e-9]
    if not candidates:
        return None
    t = max(0.0, min(1.0, max(candidates)))
    hit = (start[0] + t * dx, start[1] + t * dy)
    return (hit, end)


def _segment_point_at_radius(
    seg: tuple[tuple[float, float], tuple[float, float]],
    radius: float,
) -> tuple[float, float] | None:
    outer = _segment_outer_part_from_radius(seg[0], seg[1], radius)
    if outer is None:
        return None
    return outer[0]


def _segment_param_at_radius(
    start: tuple[float, float],
    end: tuple[float, float],
    radius: float,
) -> float | None:
    """Parameter t for the outward-side circle hit on start + t*(end-start), t in [0, 1]."""
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    a = dx * dx + dy * dy
    if a < 1e-18:
        return None
    b = 2.0 * (start[0] * dx + start[1] * dy)
    c = start[0] * start[0] + start[1] * start[1] - radius * radius
    disc = b * b - 4.0 * a * c
    if disc < -1e-12:
        return None
    disc = max(0.0, disc)
    sd = math.sqrt(disc)
    roots = [(-b - sd) / (2.0 * a), (-b + sd) / (2.0 * a)]
    candidates = [t for t in roots if -1e-9 <= t <= 1.0 + 1e-9]
    if not candidates:
        return None
    return max(0.0, min(1.0, max(candidates)))


def _point_lerp(
    a: tuple[float, float], b: tuple[float, float], t: float
) -> tuple[float, float]:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _slice_edge_tab_outer_radius_ranges_cm(p: Params) -> list[tuple[float, float]]:
    """Radius ranges to skip on slice edge cuts, measured on the outer side of selected ring gaps."""
    tab = outer_arc_tab_width_cm(p)
    if tab <= 1e-12:
        return []
    radii = ring_center_radii(p)
    out: list[tuple[float, float]] = []
    ring_numbers: list[int] = list(SLICE_EDGE_TAB_AFTER_RING_NUMBERS)
    if p.slice_merge_ring_index >= 0:
        ring_numbers.append(int(p.slice_merge_ring_index) + 1)
    for ring_no in sorted(set(ring_numbers)):
        m = ring_no - 1
        if m < 0 or m >= len(radii) - 1:
            continue
        r_m_out = radii[m] + p.ring_width / 2.0
        r_next_in = radii[m + 1] - p.ring_width / 2.0
        r_boundary = (r_m_out + r_next_in) / 2.0
        r_tab_start = r_boundary + p.strip_width / 2.0
        out.append((r_tab_start, r_tab_start + tab))
    return out


def _split_segment_by_radius_ranges(
    start: tuple[float, float],
    end: tuple[float, float],
    radius_ranges: list[tuple[float, float]],
) -> list[list[tuple[float, float]]]:
    """Split one straight slice edge segment, omitting no-cut radius ranges."""
    if not radius_ranges:
        return [[start, end]]
    cuts: list[tuple[float, float]] = []
    for r0, r1 in radius_ranges:
        t0 = _segment_param_at_radius(start, end, r0)
        t1 = _segment_param_at_radius(start, end, r1)
        if t0 is None or t1 is None:
            continue
        lo, hi = sorted((t0, t1))
        if hi <= 1e-9 or lo >= 1.0 - 1e-9:
            continue
        cuts.append((max(0.0, lo), min(1.0, hi)))
    if not cuts:
        return [[start, end]]

    merged: list[tuple[float, float]] = []
    for lo, hi in sorted(cuts):
        if not merged or lo > merged[-1][1] + 1e-9:
            merged.append((lo, hi))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))

    out: list[list[tuple[float, float]]] = []
    cur = 0.0
    for lo, hi in merged:
        if lo > cur + 1e-9:
            out.append([_point_lerp(start, end, cur), _point_lerp(start, end, lo)])
        cur = max(cur, hi)
    if cur < 1.0 - 1e-9:
        out.append([_point_lerp(start, end, cur), end])
    return out


def _odd_slice_merge_boundary_slot_cm(
    p: Params, odd_sector_i: int, radius: float, nseg: int = 8
) -> list[tuple[float, float]]:
    """Strip-width slot across an odd slice at the merge boundary."""
    n = p.sector_count
    half_w = p.strip_width / 2.0
    r_inner = max(1e-9, radius - half_w)
    r_outer = radius + half_w
    left_edge = strip_long_edge_segments(odd_sector_i, p)[1]
    right_edge = strip_long_edge_segments((odd_sector_i + 1) % n, p)[0]
    left_inner = _segment_point_at_radius(left_edge, r_inner)
    right_inner = _segment_point_at_radius(right_edge, r_inner)
    left_outer = _segment_point_at_radius(left_edge, r_outer)
    right_outer = _segment_point_at_radius(right_edge, r_outer)
    if (
        left_inner is None
        or right_inner is None
        or left_outer is None
        or right_outer is None
    ):
        return []
    outer_arc = polyline_short_arc_two_points_on_circle(r_outer, left_outer, right_outer, nseg=nseg)
    inner_arc = polyline_short_arc_two_points_on_circle(r_inner, left_inner, right_inner, nseg=nseg)
    if len(inner_arc) < 2 or len(outer_arc) < 2:
        return []
    return outer_arc + list(reversed(inner_arc)) + [outer_arc[0]]


def _strip_edge_segment_at_theta(
    theta_rad: float, y_local: float, r_len: float
) -> tuple[tuple[float, float], tuple[float, float]]:
    start, direction = _strip_edge_start_dir(theta_rad, y_local)
    return (
        start,
        (start[0] + r_len * direction[0], start[1] + r_len * direction[1]),
    )


def _merged_slice_strip_edge_polylines_cm(
    p: Params,
    strip_i: int,
    edge_i: int,
    boundary_radius: float,
    line_start_radius: float | None = None,
) -> list[list[tuple[float, float]]]:
    """Merged slice strip edge cuts; optional radial tab moves only the straight edge start outward."""
    if line_start_radius is None:
        line_start_radius = boundary_radius
    outer_seg = strip_long_edge_segments(strip_i, p)[edge_i]
    outer_part = _segment_outer_part_from_radius(outer_seg[0], outer_seg[1], line_start_radius)
    if outer_part is None:
        return []
    if strip_i % 2 == 1 and edge_i == 0:
        boundary_part = _segment_outer_part_from_radius(
            outer_seg[0], outer_seg[1], boundary_radius
        )
        if boundary_part is None:
            return [[outer_part[0], outer_part[1]]]
        start = boundary_part[0]
        a0 = math.atan2(start[1], start[0])
        a1 = a0 - math.pi / p.sector_count
        arc = [
            (
                boundary_radius * math.cos(a0 + (a1 - a0) * (j / 8)),
                boundary_radius * math.sin(a0 + (a1 - a0) * (j / 8)),
            )
            for j in range(1, 9)
        ]
        if line_start_radius > boundary_radius + 1e-9:
            return [[outer_part[1], outer_part[0]], [start, *arc]]
        return [[outer_part[1], start, *arc]]
    return [[outer_part[0], outer_part[1]]]


def _merged_slice_plus_cap_polyline_cm(
    p: Params, even_strip_i: int, radius: float, nseg: int = 8
) -> list[tuple[float, float]]:
    n = p.sector_count
    left_plus = _segment_point_at_radius(strip_long_edge_segments(even_strip_i - 1, p)[1], radius)
    right_plus = _segment_point_at_radius(strip_long_edge_segments(even_strip_i % n, p)[0], radius)
    if left_plus is None or right_plus is None:
        return []
    return polyline_short_arc_two_points_on_circle(radius, left_plus, right_plus, nseg=nseg)


def _merged_slice_minus_cap_polyline_cm(
    p: Params, odd_strip_i: int, radius: float, nseg: int = 8
) -> list[tuple[float, float]]:
    n = p.sector_count
    left_minus = _segment_point_at_radius(strip_long_edge_segments(odd_strip_i % n, p)[0], radius)
    right_minus = _segment_point_at_radius(strip_long_edge_segments((odd_strip_i + 1) % n, p)[1], radius)
    if left_minus is None or right_minus is None:
        return []
    return polyline_short_arc_two_points_on_circle(radius, left_minus, right_minus, nseg=nseg)


def _merged_slice_minus_inset_arcs_cm(
    p: Params, odd_strip_i: int, radius: float, outer_radius: float, nseg: int = 8
) -> list[list[tuple[float, float]]]:
    """For an odd slice, draw both minus endpoints inward to the center strip edges."""
    n = p.sector_count
    left_minus = _segment_point_at_radius(strip_long_edge_segments(odd_strip_i - 1, p)[1], radius)
    right_minus = _segment_point_at_radius(strip_long_edge_segments(odd_strip_i % n, p)[0], radius)
    if left_minus is None or right_minus is None:
        return []
    theta = math.radians(beat_center_degrees((odd_strip_i - 1) % n, p) + 180.0 / p.sector_count)
    left_center_seg = _strip_edge_segment_at_theta(theta, -p.strip_width / 2.0, p.electrode_outer_radius)
    right_center_seg = _strip_edge_segment_at_theta(theta, p.strip_width / 2.0, p.electrode_outer_radius)
    left_center_edge = _segment_point_at_radius(left_center_seg, radius)
    right_center_edge = _segment_point_at_radius(right_center_seg, radius)
    left_center_outer_edge = _segment_point_at_radius(left_center_seg, outer_radius)
    if left_center_edge is None or right_center_edge is None:
        return []
    left_inner = _trim_strip_long_edge_segment_inner(
        left_center_seg[0], left_center_edge, strip_inner_tab_width_cm(p)
    )
    right_inner = _trim_strip_long_edge_segment_inner(
        right_center_seg[0], right_center_edge, strip_inner_tab_width_cm(p)
    )
    if left_inner is None or right_inner is None or left_center_outer_edge is None:
        return []
    right_arc = polyline_short_arc_two_points_on_circle(radius, right_center_edge, right_minus, nseg=nseg)
    return [
        list(reversed(right_arc)) + [right_inner[0]],
        [left_inner[0], left_center_outer_edge],
    ]


def fabric_slice_strip_cut_polylines_cm(p: Params) -> list[list[tuple[float, float]]]:
    """
    Strip cut polylines for fabric_slices. With slice merging enabled, strip edges stop at the merge
    boundary in a +--+ pattern around each even/odd pair.
    """
    r_merge = slice_merge_boundary_radius_cm(p)
    if r_merge is None:
        tab_ranges = _slice_edge_tab_outer_radius_ranges_cm(p)
        return [
            pl
            for i in range(p.sector_count)
            for seg in strip_long_edge_cut_segments(i, p)
            for pl in _split_segment_by_radius_ranges(seg[0], seg[1], tab_ranges)
        ]

    r_slot_inner = max(1e-9, r_merge - p.strip_width / 2.0)
    r_slot_outer = r_merge + p.strip_width / 2.0
    r_slot_outer_tab_end = r_slot_outer + outer_arc_tab_width_cm(p)
    tab_ranges = _slice_edge_tab_outer_radius_ranges_cm(p)
    out: list[list[tuple[float, float]]] = []
    for i in range(p.sector_count):
        for edge_i in range(2):
            use_outer = edge_i == 0 or (i % 2 == 1 and edge_i == 1)
            boundary_radius = r_slot_outer if use_outer else r_slot_inner
            line_start_radius = r_slot_outer_tab_end if use_outer else boundary_radius
            for pl in _merged_slice_strip_edge_polylines_cm(
                p, i, edge_i, boundary_radius, line_start_radius
            ):
                split_pls = (
                    _split_segment_by_radius_ranges(pl[0], pl[1], tab_ranges)
                    if len(pl) == 2
                    else [pl]
                )
                for split_pl in split_pls:
                    if len(split_pl) >= 2:
                        out.append(split_pl)
        if i % 2 == 0:
            cap = _merged_slice_plus_cap_polyline_cm(p, i, r_slot_outer)
            if len(cap) >= 2:
                out.append(cap)
        else:
            cap = _merged_slice_minus_cap_polyline_cm(p, i, r_slot_inner)
            if len(cap) >= 2:
                out.append(cap)
            for arc in _merged_slice_minus_inset_arcs_cm(p, i, r_slot_inner, r_slot_outer):
                if len(arc) >= 2:
                    out.append(arc)
    return out


def strip_long_edges_path_d(i: int, p: Params) -> str:
    parts: list[str] = []
    for (x0, y0), (x1, y1) in strip_long_edge_cut_segments(i, p):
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


def ring_circle_cut_polylines_two_gaps_cm(
    radius: float, gap_0_cm: float, gap_180_cm: float, nseg_per_arc: int = 40
) -> list[list[tuple[float, float]]]:
    """
    Un-cut (tab) arc lengths at +x (0°) and -x (180°) in cm, possibly different.
    If both zero, one nearly closed cut circle (same as single gap=0). If equal, defers to symmetric.
    """
    g0 = max(0.0, float(gap_0_cm))
    g1 = max(0.0, float(gap_180_cm))
    if radius <= 0:
        return []
    if abs(g0 - g1) < 1e-12:
        return ring_circle_cut_polylines_cm(radius, g0, nseg_per_arc)
    if g0 < 1e-12 and g1 < 1e-12:
        return ring_circle_cut_polylines_cm(radius, 0.0, nseg_per_arc)

    max_each = math.pi * radius * (1.0 - 1e-9)
    g0 = min(g0, max_each)
    g1 = min(g1, max_each)
    max_sum = 2.0 * math.pi * radius * (1.0 - 1e-6)
    if g0 + g1 >= max_sum and g0 + g1 > 0:
        s = (max_sum * 0.999) / (g0 + g1)
        g0, g1 = g0 * s, g1 * s

    dt0 = g0 / radius
    dt1 = g1 / radius

    def sample_arc(a0: float, a1: float) -> list[tuple[float, float]]:
        n = max(2, nseg_per_arc)
        out: list[tuple[float, float]] = []
        for i in range(n + 1):
            t = i / n
            ang = a0 + t * (a1 - a0)
            out.append((radius * math.cos(ang), radius * math.sin(ang)))
        return out

    arc_lo = sample_arc(0.5 * dt0, math.pi - 0.5 * dt1)
    arc_hi = sample_arc(math.pi + 0.5 * dt1, 2.0 * math.pi - 0.5 * dt0)
    return [arc_lo, arc_hi]


def ring_circle_cut_polylines_asymmetric_gaps_cm(
    radius: float,
    gap_0_low_cm: float,
    gap_0_high_cm: float,
    gap_180_low_cm: float,
    gap_180_high_cm: float,
    nseg_per_arc: int = 40,
) -> list[list[tuple[float, float]]]:
    """
    Cut arcs for a circle with independent no-cut lengths on each side of the 0° and 180° gap centers.
    low/high refer to decreasing/increasing angle from the gap center.
    """
    if radius <= 0:
        return []
    g0_lo = max(0.0, float(gap_0_low_cm))
    g0_hi = max(0.0, float(gap_0_high_cm))
    g1_lo = max(0.0, float(gap_180_low_cm))
    g1_hi = max(0.0, float(gap_180_high_cm))
    if g0_lo + g0_hi + g1_lo + g1_hi < 1e-12:
        return ring_circle_cut_polylines_cm(radius, 0.0, nseg_per_arc)

    max_side = math.pi * radius * (1.0 - 1e-9)
    g0_lo = min(g0_lo, max_side)
    g0_hi = min(g0_hi, max_side)
    g1_lo = min(g1_lo, max_side)
    g1_hi = min(g1_hi, max_side)
    max_sum = 2.0 * math.pi * radius * (1.0 - 1e-6)
    total = g0_lo + g0_hi + g1_lo + g1_hi
    if total >= max_sum and total > 0.0:
        s = (max_sum * 0.999) / total
        g0_lo, g0_hi, g1_lo, g1_hi = g0_lo * s, g0_hi * s, g1_lo * s, g1_hi * s

    a0_lo = -g0_lo / radius
    a0_hi = g0_hi / radius
    a1_lo = math.pi - g1_lo / radius
    a1_hi = math.pi + g1_hi / radius
    a2 = 2.0 * math.pi + a0_lo

    def sample_arc(a0: float, a1: float) -> list[tuple[float, float]]:
        n = max(2, nseg_per_arc)
        out: list[tuple[float, float]] = []
        for i in range(n + 1):
            t = i / n
            ang = a0 + t * (a1 - a0)
            out.append((radius * math.cos(ang), radius * math.sin(ang)))
        return out

    return [sample_arc(a0_hi, a1_lo), sample_arc(a1_hi, a2)]


def ring_circle_cut_path_d_two_gaps_cm(radius: float, gap_0_cm: float, gap_180_cm: float) -> str:
    """SVG d= for cut with possibly different no-cut arc lengths at 0° and 180°."""
    parts: list[str] = []
    for ch in ring_circle_cut_polylines_two_gaps_cm(radius, gap_0_cm, gap_180_cm):
        d = path_d_from_points(ch)
        if d:
            parts.append(d)
    return " ".join(parts)


def fabric_ring_tab_gaps_at_0_180_cm(p: Params, ring_index: int) -> tuple[float, float]:
    """
    Un-cut arc lengths (cm) at 0° and 180° for the **outer** ring circle only (used with ring_tab_on_outer).
    Inner ring boundary uses symmetric outer_arc_tab only. Board slot: inner ring index 0° then 180° per
    ring; the side aligned with the board slot uses 0.8 × slot long edge; the opposite uses
    outer_arc_tab_width_cm. If board slots are off, both use outer_arc_tab.
    """
    g_o = outer_arc_tab_width_cm(p)
    if p.board_slot_size_cm <= 0.0:
        return (g_o, g_o)
    w_tan = float(p.board_slot_size_cm) * BOARD_SLOT_TANGENT_SCALE
    g_h = RING_TAB_HOLE_ALIGN_SCALE * w_tan
    if ring_index % 2 == 0:
        return (g_h, g_o)
    return (g_o, g_h)


def _circle_gap_endpoints_cm(
    radius: float, phi: float, gap_arc_len_cm: float
) -> tuple[tuple[float, float], tuple[float, float]]:
    """Return the low-angle and high-angle endpoints of a gap centered at phi."""
    d_half = max(0.0, float(gap_arc_len_cm)) / (2.0 * radius)
    a_lo = phi - d_half
    a_hi = phi + d_half
    return (
        (radius * math.cos(a_lo), radius * math.sin(a_lo)),
        (radius * math.cos(a_hi), radius * math.sin(a_hi)),
    )


def _use_simplified_inter_ring_tail(
    p: Params, r_out: float, ring_index: int, w_rad: float
) -> tuple[bool, float]:
    """Whether ring i's outer lead should bridge directly to ring i+1's inner gap."""
    if not (p.ring_tab_on_outer and p.ring_tab_on_inner):
        return (False, 0.0)
    radii = ring_center_radii(p)
    if ring_index < 0 or ring_index >= len(radii) - 1:
        return (False, 0.0)
    r_b_in = radii[ring_index + 1] - p.ring_width / 2.0
    if r_b_in <= 0.0:
        return (False, 0.0)
    annular_gap = r_b_in - r_out
    return (2.0 * w_rad > annular_gap, r_b_in)


def ring_outer_circle_cut_polylines_cm(
    p: Params, r_out: float, ring_index: int, nseg_per_arc: int = 40
) -> list[list[tuple[float, float]]]:
    """Outer ring cut, including the 2 mm a_lo extension when simplified inter-ring tail is used."""
    g0, g180 = fabric_ring_tab_gaps_at_0_180_cm(p, ring_index)
    if p.board_slot_size_cm <= 0.0:
        return ring_circle_cut_polylines_two_gaps_cm(r_out, g0, g180, nseg_per_arc)
    _w_tan, w_rad, _rxc = board_slot_tangent_radial_rx_cm(p)
    use_simplified, _r_b_in = _use_simplified_inter_ring_tail(p, r_out, ring_index, w_rad)
    if not use_simplified:
        return ring_circle_cut_polylines_two_gaps_cm(r_out, g0, g180, nseg_per_arc)

    g0_lo = g0 * 0.5
    g0_hi = g0 * 0.5
    g180_lo = g180 * 0.5
    g180_hi = g180 * 0.5
    if ring_index % 2 == 0:
        g0_lo += SIMPLIFIED_TAIL_A_LO_EXTRA_TAB_CM
    else:
        g180_lo += SIMPLIFIED_TAIL_A_LO_EXTRA_TAB_CM
    return ring_circle_cut_polylines_asymmetric_gaps_cm(
        r_out, g0_lo, g0_hi, g180_lo, g180_hi, nseg_per_arc
    )


def ring_outer_circle_cut_path_d_cm(p: Params, r_out: float, ring_index: int) -> str:
    """SVG d= for an outer ring circle, matching preview cut geometry."""
    parts: list[str] = []
    for ch in ring_outer_circle_cut_polylines_cm(p, r_out, ring_index):
        d = path_d_from_points(ch)
        if d:
            parts.append(d)
    return " ".join(parts)


def _simplified_inter_ring_tail_subpaths_cm(
    p: Params,
    r_a_out: float,
    r_b_in: float,
    ring_index: int,
    outer_gap_cm: float,
) -> list[list[tuple[float, float]]]:
    """
    Directly bridge ring A's outer gap to ring B's inner gap when the normal tail would overlap.
    Skip the 90° arc, but keep a continuous closing line at the original tail-end angle.
    """
    if r_a_out <= 0.0 or r_b_in <= 0.0:
        return []
    phi = 0.0 if (ring_index % 2 == 0) else math.pi
    d_half = max(0.0, float(outer_gap_cm)) / (2.0 * r_a_out)
    a0 = phi + d_half
    a_end = a0 - 0.5 * math.pi

    _a_lo, a_hi = _circle_gap_endpoints_cm(r_a_out, phi, outer_gap_cm)
    b_lo, _b_hi = _circle_gap_endpoints_cm(r_b_in, phi, outer_arc_tab_width_cm(p))
    connector = [a_hi, b_lo]

    close_a = (r_a_out * math.cos(a_end), r_a_out * math.sin(a_end))
    close_b = (r_b_in * math.cos(a_end), r_b_in * math.sin(a_end))
    return [connector, [close_a, close_b]]


def _ring_outer_hole_lead_tail_return_subpaths_cm(
    p2: tuple[float, float],
    q: tuple[float, float],
    w_line: float,
    tail_tab_cm: float,
) -> list[list[tuple[float, float]]]:
    """
    Radial tail P2 → Q (inward); uncut tab length tail_tab_cm on the tail only (outer_arc tab), not on the ring.
    Returns 0–2 open polylines (two if tab splits the segment).
    """
    if w_line < 1e-12:
        return []
    g = max(0.0, float(tail_tab_cm))
    if g < 1e-12:
        return [[p2, q]]
    if g >= w_line - 1e-9:
        return []
    s1 = (w_line - g) * 0.5
    ux = (q[0] - p2[0]) / w_line
    uy = (q[1] - p2[1]) / w_line
    a1 = (p2[0] + s1 * ux, p2[1] + s1 * uy)
    a2 = (p2[0] + (s1 + g) * ux, p2[1] + (s1 + g) * uy)
    return [[p2, a1], [a2, q]]


def ring_outer_hole_lead_subpaths_cm(
    p: Params, r_out: float, ring_index: int, n_quarter_arc: int = 32
) -> list[list[tuple[float, float]]]:
    """
    Open polylines: (1) tab end on r_out → W_rad out → 90° CW on r=r_out+W_rad; (2–3) optional return
    P2→r_out with gap = outer_arc_tab_width_cm on the tail (two segments if tab > 0 and < w_rad).
    If that lead would overlap the next annular gap, bridge directly from this ring's outer gap to the next
    ring's inner gap instead.
    """
    if p.board_slot_size_cm <= 0.0 or not p.ring_tab_on_outer:
        return []
    _w, w_rad, _rxc = board_slot_tangent_radial_rx_cm(p)
    if w_rad < 1e-12 or r_out < 1e-12:
        return []
    g0, g180 = fabric_ring_tab_gaps_at_0_180_cm(p, ring_index)
    g_h = g0 if (ring_index % 2 == 0) else g180
    if g_h < 1e-12:
        return []
    use_simplified, r_b_in = _use_simplified_inter_ring_tail(p, r_out, ring_index, w_rad)
    if use_simplified:
        return _simplified_inter_ring_tail_subpaths_cm(p, r_out, r_b_in, ring_index, g_h)
    phi = 0.0 if (ring_index % 2 == 0) else math.pi
    d_half = g_h / (2.0 * r_out)
    a0 = phi + d_half
    c0, s0 = math.cos(a0), math.sin(a0)
    r_big = r_out + w_rad
    main: list[tuple[float, float]] = [
        (r_out * c0, r_out * s0),
        (r_big * c0, r_big * s0),
    ]
    nq = max(2, n_quarter_arc)
    for i in range(1, nq + 1):
        t = i / nq
        a = a0 - 0.5 * math.pi * t
        main.append((r_big * math.cos(a), r_big * math.sin(a)))
    p2 = main[-1]
    a_end = a0 - 0.5 * math.pi
    q = (r_out * math.cos(a_end), r_out * math.sin(a_end))
    w_line = math.hypot(q[0] - p2[0], q[1] - p2[1])
    tail_tab = outer_arc_tab_width_cm(p)
    tail_parts = _ring_outer_hole_lead_tail_return_subpaths_cm(p2, q, w_line, tail_tab)
    out: list[list[tuple[float, float]]] = [main]
    out.extend(tail_parts)
    return out


def ring_outer_hole_lead_path_d(p: Params, r_out: float, ring_index: int, n_quarter_arc: int = 32) -> str:
    """
    Extra cut: hole tab on r_out → radial W_rad → 90° CW on r=r_out+W_rad, then return to r_out with optional
    middle gap on the tail = outer_arc_tab (not on the main ring circle).
    """
    subs = ring_outer_hole_lead_subpaths_cm(p, r_out, ring_index, n_quarter_arc=n_quarter_arc)
    if not subs:
        return ""
    parts: list[str] = []
    for ch in subs:
        d = path_d_from_points(ch)
        if d:
            parts.append(d)
    return " ".join(parts)


def ring_outer_hole_lead_points_cm(
    p: Params, r_out: float, ring_index: int, n_quarter_arc: int = 32
) -> list[list[tuple[float, float]]]:
    """Subpaths in cm for preview (main + optional return with tab gap)."""
    return ring_outer_hole_lead_subpaths_cm(p, r_out, ring_index, n_quarter_arc=n_quarter_arc)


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
    """Bounding radius for ring cut lines only, including hole lead to r = r_out + W_rad (outermost ring)."""
    centers = ring_center_radii(p)
    r_base = max(centers) + p.ring_width / 2.0
    if p.board_slot_size_cm > 0.0 and p.ring_tab_on_outer:
        w_r = board_slot_tangent_radial_rx_cm(p)[1]
        if w_r > 0.0:
            return r_base + w_r
    return r_base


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
    """Outermost board cutout (rounded slot) from origin (cm). 0 if board slots off."""
    if p.board_slot_size_cm <= 0:
        return 0.0
    return board_slot_max_clearance_radius_cm(p)


def fiducial_centers_cm(p: Params) -> list[tuple[float, float]]:
    """
    Four fiducial centers at (±0.5×electrode_outer_diameter, ±0.5×electrode_outer_diameter)
    — corners of the electrode span square in cm, origin at mat center.
    """
    s = 0.5 * p.electrode_outer_diameter
    return [(-s, -s), (-s, s), (s, s), (s, -s)]


def content_radius_fiducials_cm(p: Params) -> float:
    """Radius from origin to outer edge of the farthest 1 mm fiducial circle."""
    if p.electrode_outer_diameter < 1e-12:
        return FIDUCIAL_RADIUS_CM
    s = 0.5 * p.electrode_outer_diameter
    return math.hypot(s, s) + FIDUCIAL_RADIUS_CM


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
