"""Parameter model, field metadata, validation, and parsing from string inputs."""

from __future__ import annotations

from dataclasses import dataclass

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

    @property
    def ring_center_radius_min(self) -> float:
        return self.ring_center_diameter_min / 2.0

    @property
    def ring_center_radius_max(self) -> float:
        return self.ring_center_diameter_max / 2.0

    @property
    def electrode_outer_radius(self) -> float:
        return self.electrode_outer_diameter / 2.0


DEFAULT = Params()

FIELD_ROWS: tuple[tuple[str, str, str], ...] = (
    ("ring_count", "ring_count", "int"),
    ("ring_center_diameter_min", "ring_center_diameter_min [cm]", "float"),
    ("ring_center_diameter_max", "ring_center_diameter_max [cm]", "float"),
    ("ring_width", "ring_width [cm]", "float"),
    ("sector_count", "sector_count", "int"),
    ("electrode_outer_diameter", "electrode_outer_diameter [cm]", "float"),
    ("strip_width", "strip_width [cm]", "float"),
)


def _field_labels() -> tuple[tuple[str, str, str], ...]:
    rows: list[tuple[str, str, str]] = []
    for key, label, kind in FIELD_ROWS:
        val = getattr(DEFAULT, key)
        if kind == "int":
            d = str(int(val))
        else:
            d = str(int(val)) if val == int(val) else str(val)
        rows.append((key, f"{label} (default {d})", kind))
    return tuple(rows)


FIELD_SPEC = _field_labels()


def parse_value(raw: str, kind: str) -> int | float:
    raw = raw.strip()
    if raw == "":
        raise ValueError("empty")
    if kind == "int":
        return int(raw, 10)
    return float(raw)


def params_from_strings(values: dict[str, str]) -> Params:
    kwargs: dict = {}
    for key, _label, kind in FIELD_SPEC:
        kwargs[key] = parse_value(values[key], kind)
    return Params(**kwargs)


def validate(p: Params) -> str | None:
    if p.ring_count < 1:
        return "ring_count must be at least 1."
    if p.sector_count < 1:
        return "sector_count must be at least 1."
    if p.ring_width <= 0:
        return "ring_width must be positive."
    if p.strip_width <= 0:
        return "strip_width must be positive."
    if p.ring_center_diameter_max < p.ring_center_diameter_min:
        return "ring_center_diameter_max must be >= ring_center_diameter_min."
    if p.electrode_outer_diameter <= 0:
        return "electrode_outer_diameter must be positive."
    if p.ring_center_diameter_min <= p.ring_width:
        return "Need ring_center_diameter_min > ring_width (inner ring outline inside the mat)."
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
    if key == "electrode_outer_diameter":
        if "electrode_outer_radius" in raw:
            return float(raw["electrode_outer_radius"]) * 2.0
        if "radius_largest_ring" in raw and "extra_length_electrode" in raw:
            return 2.0 * (float(raw["radius_largest_ring"]) + float(raw["extra_length_electrode"]))
    return None
