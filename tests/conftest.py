"""Load the integration package without executing its Home Assistant __init__."""

from __future__ import annotations

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

if "custom_components" not in sys.modules:
    pkg = types.ModuleType("custom_components")
    pkg.__path__ = [str(ROOT / "custom_components")]
    sys.modules["custom_components"] = pkg

if "custom_components.auk" not in sys.modules:
    auk = types.ModuleType("custom_components.auk")
    auk.__path__ = [str(ROOT / "custom_components" / "auk")]
    sys.modules["custom_components.auk"] = auk
