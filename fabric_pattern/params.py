"""Parameter model, field metadata, validation, and parsing from string inputs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

# Legacy JSON keys (non-diameter renames only).
_PARAM_LEGACY_KEYS: dict[str, str] = {
    "ring_count": "n_rings",
    "ring_width": "w_rings",
    "sector_count": "n_beat_steps",
    "strip_width": "w_strips",
}


@dataclass(frozen=True)
class Params:
    """All linear dimensions in cm. Ring / electrode extents use diameter; geometry uses radius via properties."""

    ring_count: int = 4
    ring_center_diameter_min: float = 8.0
    ring_center_diameter_max: float = 30.0
    ring_width: float = 2.0
    sector_count: int = 16
    electrode_outer_diameter: float = 40.0
    strip_width: float = 0.5
    # Shared outer size for fabric square side and board diameter.
    fabric_square_side_cm: float = 41.0
    outer_arc_tab_level: int = 0  # 0–4: per-end tab on sector outer arc = level × (d/200) cm
    strip_inner_tab_level: int = 0  # 0–4: strip long-edge inner (hub) tab = level × (d/200) cm linear; independent
    slice_merge_ring_index: int = -1  # -1=off; m merges slice pairs inside gap between ring m and m+1
    ring_tab_on_outer: bool = False  # ring cut: gaps on outer circle at 0° & 180° (uses outer_arc tab length)
    ring_tab_on_inner: bool = False  # same on inner circle
    velostat_slice_centerlines: bool = False  # velostat cut: slice boundary centerlines without strip gap
    board_outer_diameter: float = 41.0  # synced from fabric_square_side_cm; kept for geometry/storage compatibility
    # Board cutouts: one rounded-rect per ring, center on ring outer circle, 0°/180° alternation, long edge tangential; 0=off
    board_slot_size_cm: float = 0.1  # cm; scales W_tan and W_rad with fixed aspect ratio

    @property
    def ring_center_radius_min(self) -> float:
        return self.ring_center_diameter_min / 2.0

    @property
    def ring_center_radius_max(self) -> float:
        return self.ring_center_diameter_max / 2.0

    @property
    def electrode_outer_radius(self) -> float:
        return self.electrode_outer_diameter / 2.0

    @property
    def board_outer_radius(self) -> float:
        return self.board_outer_diameter / 2.0


# Outer-arc tab: levels 0–4; each step adds (1/200) × electrode_outer_diameter to the per-end trim.
OUTER_ARC_TAB_LEVEL_MAX = 4
OUTER_ARC_TAB_DIAMETER_DIVISOR = 200


def outer_arc_tab_width_cm(p: Params) -> float:
    """Per-end tab size (cm): arc length on sector outer edge (no cut in SVG path for that length)."""
    lv = max(0, min(OUTER_ARC_TAB_LEVEL_MAX, int(p.outer_arc_tab_level)))
    d = float(p.electrode_outer_diameter)
    return lv * (d / float(OUTER_ARC_TAB_DIAMETER_DIVISOR))


# Same level scale and d/200 formula as outer_arc_tab; used only for strip long-edge inner trim.
def strip_inner_tab_width_cm(p: Params) -> float:
    """Linear (cm) along each strip long edge from the hub: uncut at the inner (tip) end."""
    lv = max(0, min(OUTER_ARC_TAB_LEVEL_MAX, int(p.strip_inner_tab_level)))
    d = float(p.electrode_outer_diameter)
    return lv * (d / float(OUTER_ARC_TAB_DIAMETER_DIVISOR))


DEFAULT = Params()

FIELD_ROWS: tuple[tuple[str, str, str], ...] = (
    ("ring_count", "ring_count", "int"),
    ("ring_center_diameter_min", "ring_center_diameter_min [cm]", "float"),
    ("ring_center_diameter_max", "ring_center_diameter_max [cm]", "float"),
    ("ring_width", "ring_width [cm]", "float"),
    ("sector_count", "sector_count", "int"),
    ("electrode_outer_diameter", "electrode_outer_diameter [cm]", "float"),
    (
        "fabric_square_side_cm",
        "fabric_square_side_cm / board_outer_diameter [cm, outer size]",
        "float",
    ),
    ("strip_width", "strip_width [cm]", "float"),
    (
        "outer_arc_tab_level",
        "outer_arc_tab_level [0–4, per end: level × d/200 on sector outer arc (cm arc length)]",
        "int",
    ),
    (
        "strip_inner_tab_level",
        "strip_inner_tab_level [0–4, hub long edge: level × d/200 linear (cm), independent of outer arc tab]",
        "int",
    ),
    (
        "slice_merge_ring_index",
        "slice_merge_ring_index [-1 off; m merges pairs inside gap between ring m and m+1]",
        "int",
    ),
    ("ring_tab_on_outer", "ring_tab_on_outer [cut gaps on ring outer circle at 0° & 180°]", "bool"),
    ("ring_tab_on_inner", "ring_tab_on_inner [cut gaps on ring inner circle at 0° & 180°]", "bool"),
    (
        "velostat_slice_centerlines",
        "velostat_slice_centerlines [draw slice boundary centerlines on velostat, no strip gap]",
        "bool",
    ),
    (
        "board_slot_size_cm",
        "board_slot_size_cm [cm, 0=off; tangential+radial slot per ring, ring outer, 0°/180° alt; 1 size scales W]",
        "float",
    ),
)


def _field_labels() -> tuple[tuple[str, str, str], ...]:
    rows: list[tuple[str, str, str]] = []
    for key, label, kind in FIELD_ROWS:
        val = getattr(DEFAULT, key)
        if kind == "int":
            d = str(int(val))
        elif kind == "bool":
            d = "true" if val else "false"
        else:
            d = str(int(val)) if val == int(val) else str(val)
        rows.append((key, f"{label} (default {d})", kind))
    return tuple(rows)


FIELD_SPEC = _field_labels()


def parse_value(raw: str, kind: str) -> int | float | bool:
    raw = raw.strip()
    if raw == "":
        raise ValueError("empty")
    if kind == "int":
        return int(raw, 10)
    if kind == "bool":
        lo = raw.lower()
        if lo in ("1", "true", "yes", "on"):
            return True
        if lo in ("0", "false", "no", "off"):
            return False
        raise ValueError("expected true/false")
    return float(raw)


def params_from_strings(values: dict[str, str]) -> Params:
    kwargs: dict[str, int | float | bool] = {}
    for key, _label, kind in FIELD_SPEC:
        kwargs[key] = parse_value(values[key], kind)
    kwargs["board_outer_diameter"] = kwargs["fabric_square_side_cm"]
    return Params(**cast(Any, kwargs))


def validate(p: Params) -> str | None:
    if p.ring_count < 1:
        return "ring_count must be at least 1."
    if p.sector_count < 1:
        return "sector_count must be at least 1."
    if p.ring_width <= 0:
        return "ring_width must be positive."
    if p.board_slot_size_cm < 0:
        return "board_slot_size_cm must be >= 0."
    if p.strip_width <= 0:
        return "strip_width must be positive."
    if p.ring_center_diameter_max < p.ring_center_diameter_min:
        return "ring_center_diameter_max must be >= ring_center_diameter_min."
    if p.electrode_outer_diameter <= 0:
        return "electrode_outer_diameter must be positive."
    if p.fabric_square_side_cm <= 0:
        return "fabric_square_side_cm must be positive."
    if p.fabric_square_side_cm < p.electrode_outer_diameter - 1e-9:
        return "fabric_square_side_cm must be >= electrode_outer_diameter (square contains electrode circle)."
    if p.board_outer_diameter <= 0:
        return "board_outer_diameter must be positive."
    if p.ring_center_diameter_min <= p.ring_width:
        return "Need ring_center_diameter_min > ring_width (inner ring outline inside the mat)."
    if p.outer_arc_tab_level < 0 or p.outer_arc_tab_level > OUTER_ARC_TAB_LEVEL_MAX:
        return f"outer_arc_tab_level must be 0–{OUTER_ARC_TAB_LEVEL_MAX}."
    if p.strip_inner_tab_level < 0 or p.strip_inner_tab_level > OUTER_ARC_TAB_LEVEL_MAX:
        return f"strip_inner_tab_level must be 0–{OUTER_ARC_TAB_LEVEL_MAX}."
    if p.slice_merge_ring_index < -1:
        return "slice_merge_ring_index must be -1 or a ring index."
    if p.slice_merge_ring_index >= p.ring_count - 1:
        return "slice_merge_ring_index must be < ring_count - 1, or -1 to disable."
    if p.slice_merge_ring_index >= 0 and p.sector_count % 2 != 0:
        return "slice_merge_ring_index requires an even sector_count."
    if p.board_slot_size_cm > 0:
        from .geometry import board_slot_max_clearance_radius_cm

        if board_slot_max_clearance_radius_cm(p) > p.board_outer_radius + 1e-7:
            return "board_outer_diameter too small: a board slot (rounded rect) extends past board radius."
    return None


def raw_value_for_param(key: str, raw: dict) -> object | None:
    """Resolve a param from saved JSON, including legacy radius-based keys."""
    if key in raw:
        return raw[key]
    legacy = _PARAM_LEGACY_KEYS.get(key)
    if legacy and legacy in raw:
        return raw[legacy]

    if key == "ring_center_diameter_min":
        if "ring_center_radius_min" in raw:
            return float(raw["ring_center_radius_min"]) * 2.0
        if "radius_smallest_ring" in raw:
            return float(raw["radius_smallest_ring"]) * 2.0
    if key == "ring_center_diameter_max":
        if "ring_center_radius_max" in raw:
            return float(raw["ring_center_radius_max"]) * 2.0
        if "radius_largest_ring" in raw:
            return float(raw["radius_largest_ring"]) * 2.0
    if key == "fabric_square_side_cm":
        if "slice_square_side_extra_cm" in raw:
            ex = float(raw["slice_square_side_extra_cm"])
            if "electrode_outer_diameter" in raw:
                return float(raw["electrode_outer_diameter"]) + ex
            if "electrode_outer_radius" in raw:
                return float(raw["electrode_outer_radius"]) * 2.0 + ex
        return None
    if key == "electrode_outer_diameter":
        if "electrode_outer_radius" in raw:
            return float(raw["electrode_outer_radius"]) * 2.0
        if "radius_largest_ring" in raw and "extra_length_electrode" in raw:
            return 2.0 * (float(raw["radius_largest_ring"]) + float(raw["extra_length_electrode"]))
    if key == "board_slot_size_cm":
        if "board_slot_size_cm" in raw:
            return raw["board_slot_size_cm"]
        if "board_drill_hole_diameter" in raw:
            return raw["board_drill_hole_diameter"]
        if "ring_drill_hole_diameter" in raw:
            return raw["ring_drill_hole_diameter"]
    return None
