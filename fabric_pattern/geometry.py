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


def strip_polygon_vertices(i: int, p: Params) -> list[tuple[float, float]]:
    theta = math.radians(beat_center_degrees(i, p))
    half_len = p.electrode_outer_radius
    half_w = p.strip_width / 2.0
    c, s = math.cos(theta), math.sin(theta)
    corners_local = [
        (-half_len, -half_w),
        (half_len, -half_w),
        (half_len, half_w),
        (-half_len, half_w),
    ]
    out: list[tuple[float, float]] = []
    for x, y in corners_local:
        out.append((x * c - y * s, x * s + y * c))
    return out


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


def annular_sector_path_d(r_inner: float, r_outer: float, center_deg: float, span_deg: float) -> str:
    """Closed path along wedge boundary (cut line for one sector)."""
    outer, inner = annular_sector_polygons_cm(r_inner, r_outer, center_deg, span_deg)
    if not inner:
        parts = [f"M 0 0", f"L {outer[0][0]:.6g} {outer[0][1]:.6g}"]
    else:
        parts = [f"M {outer[0][0]:.6g} {outer[0][1]:.6g}"]
    for x, y in outer[1:]:
        parts.append(f"L {x:.6g} {y:.6g}")
    if not inner:
        parts.append("L 0 0")
    else:
        for x, y in inner:
            parts.append(f"L {x:.6g} {y:.6g}")
    parts.append("Z")
    return " ".join(parts)


def closed_polygon_path_d(vertices: list[tuple[float, float]]) -> str:
    if not vertices:
        return ""
    parts = [f"M {vertices[0][0]:.6g} {vertices[0][1]:.6g}"]
    for x, y in vertices[1:]:
        parts.append(f"L {x:.6g} {y:.6g}")
    parts.append("Z")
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
