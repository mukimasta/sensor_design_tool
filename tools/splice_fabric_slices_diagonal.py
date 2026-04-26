"""Combine 16 + 32 SVGs along the top-left↔bottom-right diagonal of the viewBox.

Each top-level block (e.g. fabric_slices, board, fiducials) is split:
  - upper-right triangle → content from the *16* file;
  - lower-left triangle → content from the *32* file.

Geometry is intersected with Shapely and rewritten as new path `d` — no clipPath.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from shapely import box as shp_box
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import linemerge
from svg.path import Close, Line, Move, parse_path

SVG_NS = "http://www.w3.org/2000/svg"


def qname(tag: str) -> str:
    return f"{{{SVG_NS}}}{tag}"


def _tag(el: ET.Element) -> str:
    return el.tag.split("}", 1)[-1] if "}" in el.tag else el.tag


def _fmt(f: float) -> str:
    s = f"{f:.8f}".rstrip("0").rstrip(".")
    if s in ("-0",):
        s = "0"
    return s


def _linestring_to_d(ls: LineString) -> str:
    coords = list(ls.coords)
    if len(coords) < 2:
        return ""
    p0 = coords[0]
    parts: list[str] = [f"M {_fmt(p0[0])} {_fmt(p0[1])}"]
    for p in coords[1:]:
        parts.append(f"L {_fmt(p[0])} {_fmt(p[1])}")
    return " ".join(parts)


def _linearring_to_d(ring: LineString) -> str:
    """LinearRing / closed line to d with Z."""
    coords = list(ring.coords)
    if len(coords) < 2:
        return ""
    if coords[0] == coords[-1]:
        coords = coords[:-1]
    if len(coords) < 2:
        return ""
    p0 = coords[0]
    parts: list[str] = [f"M {_fmt(p0[0])} {_fmt(p0[1])}"]
    for p in coords[1:]:
        parts.append(f"L {_fmt(p[0])} {_fmt(p[1])}")
    parts.append("Z")
    return " ".join(parts)


def _iter_linestrings(geom: BaseGeometry) -> list[LineString]:
    if geom is None or geom.is_empty:
        return []
    t = geom.geom_type
    if t == "LineString":
        return [geom]  # type: ignore[return-value]
    if t == "MultiLineString":
        return list(geom.geoms)  # type: ignore[union-attr]
    if t == "GeometryCollection":
        out: list[LineString] = []
        for g in geom.geoms:  # type: ignore[union-attr]
            out.extend(_iter_linestrings(g))
        return out
    if t == "Point":
        return []
    if t in ("MultiPoint", "MultiPolygon", "Polygon"):
        return []
    return []


def _merge_co_linear(lines: list[LineString], tol: float = 1e-9) -> list[LineString]:
    if not lines or len(lines) == 1:
        return lines
    merged = linemerge([ls for ls in lines if not ls.is_empty and ls.length >= tol])
    if merged.is_empty:
        return []
    if merged.geom_type == "LineString":
        return [merged]  # type: ignore[return-value]
    if merged.geom_type == "MultiLineString":
        return list(merged.geoms)  # type: ignore[union-attr]
    return _iter_linestrings(merged)


def path_d_to_linestrings(d: str) -> list[LineString]:
    polylines: list[LineString] = []
    current: list[tuple[float, float]] = []
    p = parse_path(d)
    for seg in p:
        if isinstance(seg, Move):
            if len(current) > 1:
                polylines.append(LineString(current))
            z = seg.end
            current = [(z.real, z.imag)]
        elif isinstance(seg, Line):
            if not current:
                current = [(seg.start.real, seg.start.imag)]
            current.append((seg.end.real, seg.end.imag))
        elif isinstance(seg, Close):
            if len(current) >= 2:
                if current[0] != current[-1]:
                    current.append(current[0])
                polylines.append(LineString(current))
            current = []
        else:
            raise ValueError(
                f"Only M/L/Z path commands are supported, got {type(seg).__name__} in: {d[:80]!r}…"
            )
    if len(current) > 1:
        polylines.append(LineString(current))
    return polylines


def clip_path_d(d: str, clip: Polygon) -> str | None:
    parts: list[str] = []
    for ls in path_d_to_linestrings(d):
        g = ls.intersection(clip)
        line_parts = _iter_linestrings(g)
        line_parts = [ls for ls in line_parts if ls.length >= 1e-9 and len(ls.coords) >= 2]
        for seg in line_parts:
            c = list(seg.coords)
            if len(c) >= 3 and c[0] == c[-1]:
                s = _linearring_to_d(seg)
            else:
                s = _linestring_to_d(seg)
            if s:
                parts.append(s)
    if not parts:
        return None
    return " ".join(parts)


def clip_circle_to_d(el: ET.Element, clip: Polygon) -> str | None:
    cx = float(el.get("cx", "0"))
    cy = float(el.get("cy", "0"))
    r = float(el.get("r", "0"))
    if r <= 0:
        return None
    disc: BaseGeometry = Point(cx, cy).buffer(r, resolution=64)
    inter: BaseGeometry = disc.intersection(clip)
    if inter.is_empty:
        return None
    parts: list[str] = []
    if inter.geom_type == "Polygon":
        t = _linearring_to_d(inter.exterior)  # type: ignore[union-attr]
        if t:
            parts.append(t)
    elif inter.geom_type == "MultiPolygon":
        for poly in inter.geoms:  # type: ignore[union-attr]
            if not poly.is_empty and poly.exterior is not None:
                t2 = _linearring_to_d(poly.exterior)  # type: ignore[union-attr]
                if t2:
                    parts.append(t2)
    else:
        for ls in _iter_linestrings(inter):
            t3 = _linestring_to_d(ls)
            if t3:
                parts.append(t3)
    if not parts:
        return None
    return " ".join(parts)


def clip_rect_stroke(r: ET.Element, clip: Polygon) -> str | None:
    x = float(r.get("x", "0"))
    y = float(r.get("y", "0"))
    w = float(r.get("width", "0"))
    h = float(r.get("height", "0"))
    b = shp_box(x, y, x + w, y + h).boundary
    g = b.intersection(clip)
    out: list[str] = []
    for seg in _merge_co_linear(_iter_linestrings(g)):
        t = _linestring_to_d(seg)
        if t:
            out.append(t)
    if not out:
        return None
    return " ".join(out)


def process_tree(el: ET.Element, clip: Polygon) -> ET.Element | None:
    t = _tag(el)
    if t == "g":
        gnew = ET.Element(el.tag, el.attrib)
        for c in el:
            ch = process_tree(c, clip)
            if ch is None:
                continue
            if _tag(ch) == "g" and len(ch) == 0:
                continue
            gnew.append(ch)
        if _tag(gnew) == "g" and len(gnew) == 0:
            return None
        return gnew
    if t == "path":
        d = el.get("d", "")
        if not d:
            return None
        d2 = clip_path_d(d, clip)
        if d2 is None:
            return None
        p = ET.Element(qname("path"), {**el.attrib, "d": d2})
        return p
    if t == "rect":
        d2 = clip_rect_stroke(el, clip)
        if d2 is None:
            return None
        p = ET.Element(
            qname("path"),
            {k: v for k, v in el.items() if k in ("id",) or k.startswith("class")},
        )
        p.set("d", d2)
        p.set("fill", "none")
        return p
    if t == "circle":
        d2 = clip_circle_to_d(el, clip)
        if d2 is None:
            return None
        p = ET.Element(qname("path"), {k: v for k, v in el.items() if k not in ("cx", "cy", "r")})
        p.set("d", d2)
        if p.get("fill") is None:
            p.set("fill", "none")
        return p
    return None


def parse_viewbox(svg: ET.Element) -> tuple[float, float, float, float]:
    v = svg.get("viewBox", "")
    a, b, c, d_ = (float(x) for x in re.split(r"[\s,]+", v.strip())[:4])
    return a, b, c, d_


def triangles_from_viewbox(
    min_x: float, min_y: float, w: float, h: float
) -> tuple[Polygon, Polygon]:
    """TR = upper-right (screen) triangle; LL = lower-left, split by diagonal (min, min)–(max, max)."""
    max_x = min_x + w
    max_y = min_y + h
    tr = Polygon(
        [
            (min_x, min_y),
            (max_x, min_y),
            (max_x, max_y),
        ]
    )
    ll = Polygon(
        [
            (min_x, min_y),
            (min_x, max_y),
            (max_x, max_y),
        ]
    )
    return tr, ll


def toplevel_g(svg: ET.Element, eid: str) -> ET.Element | None:
    for c in svg:
        if _tag(c) == "g" and c.get("id") == eid:
            return c
    return None


def prefix_descendant_ids(root: ET.Element, pfx: str) -> None:
    for e in root.iter():
        if e is root:
            continue
        if e.get("id"):
            e.set("id", f"{pfx}_{e.get('id')}")


def write_combined_svg(
    path_16: Path,
    path_32: Path,
    out: Path,
    title: str,
    blocks: list[tuple[str, str, str]],
) -> None:
    """Each row: (top-level g id, id_prefix_16, id_prefix_32) for descendant ids."""
    t16 = ET.parse(path_16)
    t32 = ET.parse(path_32)
    r16, r32 = t16.getroot(), t32.getroot()
    v16, v32 = parse_viewbox(r16), parse_viewbox(r32)
    if v16 != v32:
        raise SystemExit(f"viewBox mismatch: 16 {v16} vs 32 {v32}")
    mx, my, w, h = v16
    tr, ll = triangles_from_viewbox(mx, my, w, h)

    root = ET.Element(qname("svg"))
    text_16 = path_16.read_text(encoding="utf-8")
    w_attr = re.search(r'width="([^"]+)"', text_16)
    h_attr = re.search(r'height="([^"]+)"', text_16)
    w_s = w_attr.group(1) if w_attr else f"{w}cm"
    h_s = h_attr.group(1) if h_attr else f"{h}cm"
    root.set("viewBox", f"{mx} {my} {w} {h}")
    root.set("width", w_s)
    root.set("height", h_s)
    ti = ET.SubElement(root, qname("title"))
    ti.text = title

    for eid, pfx16, pfx32 in blocks:
        el16, el32 = toplevel_g(r16, eid), toplevel_g(r32, eid)
        if el16 is None or el32 is None:
            raise SystemExit(f"Missing top-level g#{eid} in one of the inputs")
        g16 = process_tree(el16, tr)
        g32 = process_tree(el32, ll)
        if g16 is not None and _tag(g16) == "g":
            prefix_descendant_ids(g16, pfx16)
            g16.set("id", f"{eid}_16_top_right")
            root.append(g16)
        if g32 is not None and _tag(g32) == "g":
            prefix_descendant_ids(g32, pfx32)
            g32.set("id", f"{eid}_32_lower_left")
            root.append(g32)

    ET.register_namespace("", SVG_NS)
    tree = ET.ElementTree(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    tree.write(str(out), encoding="utf-8", xml_declaration=True)
    raw = out.read_text(encoding="utf-8")
    raw = re.sub(
        r'(xmlns="http://www.w3.org/2000/svg")\s+\1',
        r"\1",
        raw,
    )
    raw = raw.replace(
        "<?xml version='1.0' encoding='utf-8'?>",
        '<?xml version="1.0" encoding="UTF-8"?>',
    )
    out.write_text(raw, encoding="utf-8")


def main() -> None:
    here = Path(__file__).resolve().parent.parent
    f16 = here / "files" / "fabric_slices16.svg"
    f32 = here / "files" / "fabric_slices32.svg"
    out_f = here / "files" / "fabric_slices_16tr_32ll_diagonal.svg"
    b16 = here / "files" / "board16.svg"
    b32 = here / "files" / "board32.svg"
    out_b = here / "files" / "board_16tr_32ll_diagonal.svg"

    if not f16.is_file() or not f32.is_file():
        raise SystemExit("Expected files/fabric_slices16.svg and fabric_slices32.svg")
    write_combined_svg(
        f16,
        f32,
        out_f,
        title="fabric_slices — 16 (upper-triangle) + 32 (lower-triangle) diagonal join (cm), path-trimmed",
        blocks=[("fabric_slices", "fs16", "fs32")],
    )
    print("Wrote", out_f)

    if not b16.is_file() or not b32.is_file():
        raise SystemExit("Expected files/board16.svg and board32.svg")
    write_combined_svg(
        b16,
        b32,
        out_b,
        title="board — 16 TR + 32 LL: slots, fabric_slices, fiducials (cm), path-trimmed",
        blocks=[
            ("board", "b16", "b32"),
            ("fabric_slices", "bfs16", "bfs32"),
            ("fiducials", "bfi16", "bfi32"),
        ],
    )
    print("Wrote", out_b)


if __name__ == "__main__":
    main()
