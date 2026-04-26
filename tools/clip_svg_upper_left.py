"""Clip an SVG to the upper-left quadrant of its viewBox (min-x, min-y corner).

Strokes are intersected with a rectangle; circles become path outlines — no mask/clipPath.
Reuses geometry helpers from splice_fabric_slices_diagonal.
"""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from shapely.geometry import Polygon

_tools = Path(__file__).resolve().parent
if str(_tools) not in sys.path:
    sys.path.insert(0, str(_tools))

import splice_fabric_slices_diagonal as s  # noqa: E402


def _half_css_len(l: str) -> str:
    m = re.match(
        r"^\s*([+-]?(?:\d*\.?\d+)(?:[eE][+-]?\d+)?)(.*)\s*$",
        l.strip(),
    )
    if not m:
        return l
    v = float(m.group(1)) / 2.0
    u = m.group(2)
    s_out = f"{v:.8f}".rstrip("0").rstrip(".")
    if s_out in ("-0",):
        s_out = "0"
    return s_out + u


def upper_left_quadrant(min_x: float, min_y: float, w: float, h: float) -> Polygon:
    return Polygon(
        [
            (min_x, min_y),
            (min_x + w / 2, min_y),
            (min_x + w / 2, min_y + h / 2),
            (min_x, min_y + h / 2),
        ]
    )


def clip_svg_to_upper_left(
    path_in: Path,
    path_out: Path,
    *,
    root_group_id: str,
    title: str | None = None,
) -> None:
    tree = ET.parse(path_in)
    root = tree.getroot()
    mx, my, w, h = s.parse_viewbox(root)
    ul = upper_left_quadrant(mx, my, w, h)
    g = s.toplevel_g(root, root_group_id)
    if g is None:
        raise SystemExit(f"Missing top-level g#{root_group_id} in {path_in}")
    g2 = s.process_tree(g, ul)
    if g2 is None or (s._tag(g2) == "g" and len(g2) == 0):
        raise SystemExit(f"Nothing left after clip in g#{root_group_id}")

    out = ET.Element(s.qname("svg"))
    out.set("viewBox", f"{mx} {my} {w/2.0} {h/2.0}")
    wa = root.get("width")
    ha = root.get("height")
    if wa:
        out.set("width", _half_css_len(wa))
    if ha:
        out.set("height", _half_css_len(ha))
    ti = ET.SubElement(out, s.qname("title"))
    ti.text = title or f"{root_group_id} — upper-left quadrant (path-trimmed)"
    out.append(g2)

    tree_out = ET.ElementTree(out)
    path_out.parent.mkdir(parents=True, exist_ok=True)
    ET.register_namespace("", s.SVG_NS)
    tree_out.write(str(path_out), encoding="utf-8", xml_declaration=True)
    raw = path_out.read_text(encoding="utf-8")
    raw = re.sub(
        r'(xmlns="http://www.w3.org/2000/svg")\s+\1',
        r"\1",
        raw,
    )
    raw = raw.replace(
        "<?xml version='1.0' encoding='utf-8'?>",
        '<?xml version="1.0" encoding="UTF-8"?>',
    )
    path_out.write_text(raw, encoding="utf-8")


def main() -> int:
    here = Path(__file__).resolve().parent.parent
    argv = sys.argv[1:]
    if len(argv) < 1:
        print(
            "Usage: clip_svg_upper_left.py <in.svg> [out.svg] [--id GROUP_ID]\n"
            "Default: files/fabric_rings.svg, out=in path, id=fabric_rings"
        )
        return 1
    p_in = Path(argv[0]).resolve()
    gid = "fabric_rings"
    p_out: Path | None = None
    i = 1
    while i < len(argv):
        if argv[i] == "--id" and i + 1 < len(argv):
            gid = argv[i + 1]
            i += 2
        elif p_out is None and not argv[i].startswith("--"):
            p_out = Path(argv[i]).resolve()
            i += 1
        else:
            print("Unknown arg:", argv[i])
            return 1
    if p_out is None:
        p_out = p_in
    if not p_in.is_file():
        print("Not a file:", p_in)
        return 1
    clip_svg_to_upper_left(
        p_in,
        p_out,
        root_group_id=gid,
        title=f"{gid} — upper-left quadrant only (cm), path-trimmed",
    )
    print("Wrote", p_out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
