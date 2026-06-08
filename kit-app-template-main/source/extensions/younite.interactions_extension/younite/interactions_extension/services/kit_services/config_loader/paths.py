"""Resolve Kit ``source/data`` paths for engine + CMS interaction config."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


def find_data_dir(start: Optional[Path] = None) -> Optional[Path]:
    """Return ``kit-app-template-main/source/data`` if discoverable."""
    try:
        probe = (start or Path(__file__).resolve())
        for _ in range(16):
            if probe.name.lower() == "source" and (probe / "data").is_dir():
                return probe / "data"
            if probe.name.lower() == "kit-app-template-main" and (probe / "source" / "data").is_dir():
                return probe / "source" / "data"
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
        legacy = data / "interactions.json"
        if legacy.is_file():
            return str(legacy)
    return ""


def resolve_manifest_path(settings=None, content_pack_id: str = "horseshow") -> str:
    """CMS manifest for a content pack (empty path if missing / disabled)."""
    try:
        if settings:
            p = str(settings.get("/exts/younite.interactions_extension/content_manifest") or "").strip()
            if p:
                return p if os.path.isfile(p) else ""
    except Exception:
        pass

    pack = str(content_pack_id or "horseshow").strip() or "horseshow"
    data = find_data_dir()
    if not data:
        return ""
    manifest = data / "content" / "manifests" / f"{pack}.json"
    return str(manifest) if manifest.is_file() else ""


def resolve_interactions_json_for_tools(data_dir: Optional[Path] = None) -> str:
    """Path for tools that read iconGroup patterns (USD Edit marker mode)."""
    data = data_dir or find_data_dir()
    if not data:
        return ""
    engine = data / "interactions" / "engine.json"
    if engine.is_file():
        return str(engine)
    legacy = data / "interactions.json"
    return str(legacy) if legacy.is_file() else ""
