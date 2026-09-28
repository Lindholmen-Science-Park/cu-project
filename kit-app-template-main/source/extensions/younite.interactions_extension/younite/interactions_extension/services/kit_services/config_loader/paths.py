"""Resolve Kit ``source/data`` paths for engine interaction config."""
from __future__ import annotations

from pathlib import Path
from typing import Optional


def find_data_dir(start: Optional[Path] = None) -> Optional[Path]:
    """Return ``source/data`` if discoverable (dev tree or packaged ``app/`` layout)."""
    try:
        probe = (start or Path(__file__).resolve())
        for _ in range(16):
            if probe.is_file():
                probe = probe.parent
            # Packaged worker: /opt/goteverse/app/source/data (exts live under app/exts/)
            if (probe / "source" / "data").is_dir():
                return (probe / "source" / "data").resolve()
            # Dev / ancestor named source
            if probe.name.lower() == "source" and (probe / "data").is_dir():
                return (probe / "data").resolve()
            if probe.name.lower() == "kit-app-template-main" and (probe / "source" / "data").is_dir():
                return (probe / "source" / "data").resolve()
            if probe.parent == probe:
                break
            probe = probe.parent
    except Exception:
        pass
    return None


def resolve_engine_config_path(settings=None) -> str:
    """Canonical engine interaction config (templates + system entries)."""
    try:
        if settings:
            p = str(settings.get("/exts/younite.interactions_extension/data_file") or "").strip()
            if p:
                return p
    except Exception:
        pass

    data = find_data_dir()
    if data:
        engine = data / "interactions" / "engine.json"
        if engine.is_file():
            return str(engine)
    return ""


def resolve_interactions_json_for_tools(data_dir: Optional[Path] = None) -> str:
    """Path for tools that read iconGroup patterns (USD Edit marker mode)."""
    data = data_dir or find_data_dir()
    if not data:
        return ""
    engine = data / "interactions" / "engine.json"
    return str(engine) if engine.is_file() else ""
