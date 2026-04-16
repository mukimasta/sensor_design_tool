#!/usr/bin/env python3
"""
Fabric pattern generator — entry point.

Implementation lives in the `fabric_pattern` package.
"""

from __future__ import annotations

import sys
from pathlib import Path

_root = Path(__file__).resolve().parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

from fabric_pattern.gui_app import main

if __name__ == "__main__":
    main()
