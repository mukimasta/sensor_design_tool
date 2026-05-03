"""Persist Params to disk (JSON next to the repo app root, not inside the package)."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, cast

from .params import DEFAULT, FIELD_SPEC, OUTER_ARC_TAB_LEVEL_MAX, Params, parse_value, raw_value_for_param

# Same location as before the package split: sensor_design/.multilayer_pattern_gui_state.json
STATE_PATH = Path(__file__).resolve().parent.parent / ".multilayer_pattern_gui_state.json"

# Named presets: sensor_design/config/<name>.json
CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"


def params_from_saved_dict(raw: dict[str, Any]) -> Params:
    """Build Params from a JSON object (same keys as asdict(Params)); supports legacy keys via raw_value_for_param."""
    kwargs = asdict(DEFAULT)
    for key, _label, kind in FIELD_SPEC:
        val = raw_value_for_param(key, raw)
        if val is None:
            continue
        v = cast(Any, val)
        if kind == "int":
            kwargs[key] = int(v)
        elif kind == "bool":
            if isinstance(v, bool):
                kwargs[key] = v
            elif isinstance(v, (int, float)):
                kwargs[key] = bool(int(v))
            else:
                kwargs[key] = parse_value(str(v).strip(), "bool")
        else:
            kwargs[key] = float(v)
    kwargs["outer_arc_tab_level"] = max(
        0, min(OUTER_ARC_TAB_LEVEL_MAX, int(kwargs["outer_arc_tab_level"]))
    )
    kwargs["strip_inner_tab_level"] = max(
        0, min(OUTER_ARC_TAB_LEVEL_MAX, int(kwargs["strip_inner_tab_level"]))
    )
    kwargs["board_outer_diameter"] = kwargs["fabric_square_side_cm"]
    return Params(**kwargs)


def load_params() -> Params:
    """
    Load persisted params from disk; fall back to defaults on any error.
    Accepts legacy JSON keys (e.g. n_rings, extra_length_electrode).
    """
    try:
        if not STATE_PATH.exists():
            return DEFAULT
        raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return DEFAULT
        return params_from_saved_dict(raw)
    except (OSError, ValueError, TypeError):
        return DEFAULT


def save_params(p: Params) -> None:
    """Persist params to disk; ignore I/O failures to keep UX smooth."""
    try:
        STATE_PATH.write_text(json.dumps(asdict(p), indent=2), encoding="utf-8")
    except OSError:
        pass


def _sanitize_config_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise ValueError("empty name")
    if name.lower().endswith(".json"):
        name = name[:-5].strip()
    name = name.replace("/", "_").replace("\\", "_")
    if not name or name in (".", ".."):
        raise ValueError("invalid name")
    return name[:200]


def ensure_config_dir() -> Path:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    return CONFIG_DIR


def list_named_configs() -> list[str]:
    """Sorted preset names (filename stems under config/, without .json)."""
    ensure_config_dir()
    return sorted(p.stem for p in CONFIG_DIR.glob("*.json"))


def save_named_config(name: str, p: Params) -> Path:
    """Write Params to config/<sanitized name>.json. Returns path written."""
    stem = _sanitize_config_name(name)
    ensure_config_dir()
    path = CONFIG_DIR / f"{stem}.json"
    path.write_text(json.dumps(asdict(p), indent=2), encoding="utf-8")
    return path


def load_named_config(name: str) -> Params:
    """Load Params from config/<sanitized name>.json."""
    stem = _sanitize_config_name(name)
    path = CONFIG_DIR / f"{stem}.json"
    if not path.is_file():
        raise FileNotFoundError(str(path))
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("invalid config")
    return params_from_saved_dict(raw)
