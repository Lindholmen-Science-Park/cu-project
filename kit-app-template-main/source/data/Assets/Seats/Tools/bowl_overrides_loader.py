"""Load bowl_connectivity_overrides without importing the full Kit extension."""

from __future__ import annotations

import importlib.util
import os
import sys
from types import ModuleType
from typing import Optional

_CACHED: Optional[ModuleType] = None


def overrides_module() -> ModuleType:
    global _CACHED
    if _CACHED is not None:
        return _CACHED
    here = os.path.dirname(os.path.abspath(__file__))
    pkg_root = os.path.normpath(
        os.path.join(here, "..", "..", "..", "..", "extensions", "younite.navmesh_route_extension")
    )
    mod_path = os.path.join(
        pkg_root, "younite", "navmesh_route_extension", "bowl_connectivity_overrides.py"
    )
    if not os.path.isfile(mod_path):
        raise FileNotFoundError(mod_path)
    spec = importlib.util.spec_from_file_location("bowl_connectivity_overrides", mod_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {mod_path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    _CACHED = mod
    return mod
