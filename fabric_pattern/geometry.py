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


def outer_sector_arc_path_d(r_outer: float, center_deg: float, span_deg: float) -> str:
    """Open path: outer circular arc only (no radial segments from origin)."""
    outer, _ = annular_sector_polygons_cm(0.0, r_outer, center_deg, span_deg)
    if not outer:
        return ""
    parts = [f"M {outer[0][0]:.6g} {outer[0][1]:.6g}"]
    for x, y in outer[1:]:
        parts.append(f"L {x:.6g} {y:.6g}")
    return " ".join(parts)


def content_radius_cm(p: Params) -> float:
    """Max radius from origin that any cut geometry reaches (cm)."""
    centers = ring_center_radii(p)
    ring_env = max(centers) + p.ring_width / 2.0
    elec_r = p.electrode_outer_radius
    strip_r = math.hypot(elec_r, p.strip_width / 2.0)
    return max(ring_env, elec_r, strip_r)


def content_radius_rings_only_cm(p: Params) -> float:
    """Bounding radius for ring cut lines only."""
    centers = ring_center_radii(p)
    return max(centers) + p.ring_width / 2.0


def content_radius_slices_only_cm(p: Params) -> float:
    """Bounding radius for sector + strip cut lines."""
    elec_r = p.electrode_outer_radius
    strip_r = math.hypot(elec_r, p.strip_width / 2.0)
    return max(elec_r, strip_r)


def view_box_half_extent_for_radius(content_radius: float) -> float:
    return content_radius + SVG_MARGIN_CM
