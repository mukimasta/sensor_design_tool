"""Persist Params to disk (JSON next to the repo app root, not inside the package)."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, cast

from .params import DEFAULT, FIELD_SPEC, OUTER_ARC_TAB_LEVEL_MAX, Params, parse_value, raw_value_for_param

# Same location as before the package split: sensor_design/.multilayer_pattern_gui_state.json
STATE_PATH = Path(__file__).resolve().parent.parent / ".multilayer_pattern_gui_state.json"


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
        return Params(**kwargs)
    except (OSError, ValueError, TypeError):
        return DEFAULT


def save_params(p: Params) -> None:
    """Persist params to disk; ignore I/O failures to keep UX smooth."""
    try:
        STATE_PATH.write_text(json.dumps(asdict(p), indent=2), encoding="utf-8")
    except OSError:
        pass
