"""Resolve interaction media from repo folders (iconGroup convention) for CMS hybrid rollout."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional, Set

from .constants import ENV_FALLBACKS, _CAPTION_EXTS, _MEDIA_EXTS

# Treat obvious placeholders as "no CMS URL yet" so engine / legacy folders still apply.
_PLACEHOLDER_URL_MARKERS = (
    "cdn.example",
    "example.com/",
    "example.org/",
    "example.net/",
)


def is_placeholder_media_url(url: str) -> bool:
    raw = str(url or "").strip().lower()
    if not raw:
        return False
    return any(marker in raw for marker in _PLACEHOLDER_URL_MARKERS)


def extract_number_prefix(leaf_name: str) -> Optional[str]:
    m = re.search(r"_(\d+)$", leaf_name)
    if not m:
        m = re.search(r"(\d+)$", leaf_name)
    return m.group(1) if m else None


def _lookup_index_prefix(index: dict, prefix: str) -> Optional[str]:
    """Resolve ``NN_*`` media basename from numeric prefix key.

    CMS row ids may end in ``_01`` while nucleus files use ``1_*`` (no zero pad).
    """
    if not prefix:
        return None
    hit = index.get(prefix)
    if hit:
        return hit
    try:
        normalized = str(int(prefix))
    except ValueError:
        return None
    if normalized != prefix:
        return index.get(normalized)
    return None


def index_files_by_prefix(
    data_root: Optional[Path],
    rel_dir: str,
    *,
    extensions: Optional[Set[str]] = None,
) -> dict:
    out: dict = {}
    if not data_root or not rel_dir:
        return out
    ext_filter = extensions if extensions is not None else _MEDIA_EXTS
    try:
        abs_dir = (data_root / rel_dir).resolve()
        if not abs_dir.is_dir():
            return out
        for name in os.listdir(str(abs_dir)):
            m = re.match(r"^(\d+)_", name)
            if not m:
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext_filter and ext not in ext_filter:
                continue
            prefix = m.group(1)
            if prefix not in out:
                out[prefix] = name
    except Exception:
        pass
    return out


def _expand_env(raw: str) -> str:
    if not raw or "$" not in raw:
        return raw
    expanded = os.path.expandvars(raw)
    if "$" in expanded:

        def _resolve(match):
            name = match.group(1) or match.group(2)
            return ENV_FALLBACKS.get(name, "")

        expanded = re.sub(
            r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)",
            _resolve,
            expanded,
        )
    return expanded


def _spatial_sounds_dir() -> str:
    raw = os.environ.get("NUCLEUS_SPATIAL_SOUNDS_FOLDER") or ""
    if not raw.strip():
        return ENV_FALLBACKS.get("NUCLEUS_SPATIAL_SOUNDS_FOLDER", "nucleus/sounds/spatial/")
    return _expand_env(raw)


def _videos_dir() -> str:
    return "nucleus/videos/"


def resolve_sound_for_anchor(anchor_id: str, *, data_root: Optional[Path]) -> Optional[str]:
    prefix = extract_number_prefix(str(anchor_id or "").strip())
    if not prefix:
        return None
    index = index_files_by_prefix(data_root, _spatial_sounds_dir())
    return _lookup_index_prefix(index, prefix)


def resolve_captions_for_anchor(anchor_id: str, *, data_root: Optional[Path]) -> Optional[str]:
    prefix = extract_number_prefix(str(anchor_id or "").strip())
    if not prefix:
        return None
    index = index_files_by_prefix(
        data_root,
        _spatial_sounds_dir(),
        extensions=_CAPTION_EXTS,
    )
    return _lookup_index_prefix(index, prefix)


def resolve_video_for_anchor(anchor_id: str, *, data_root: Optional[Path]) -> Optional[str]:
    prefix = extract_number_prefix(str(anchor_id or "").strip())
    if not prefix:
        return None
    index = index_files_by_prefix(data_root, _videos_dir())
    return _lookup_index_prefix(index, prefix)


def resolve_captions_for_video_anchor(anchor_id: str, *, data_root: Optional[Path]) -> Optional[str]:
    """Sidecar ``NN_*.vtt`` in ``nucleus/videos/`` (same prefix as ``video_360_NN``)."""
    prefix = extract_number_prefix(str(anchor_id or "").strip())
    if not prefix:
        return None
    index = index_files_by_prefix(
        data_root,
        _videos_dir(),
        extensions=_CAPTION_EXTS,
    )
    return _lookup_index_prefix(index, prefix)


def _prefix_from_media_basename(filename: str) -> Optional[str]:
    base = os.path.basename(str(filename or "").strip())
    m = re.match(r"^(\d+)_", base)
    return m.group(1) if m else None


def resolve_captions_for_video_basename(
    video_filename: str,
    *,
    data_root: Optional[Path],
) -> Optional[str]:
    """Sidecar VTT for a videobook / flat video file (e.g. ``security_4.mp4`` → ``04_*.vtt``)."""
    prefix = _prefix_from_media_basename(video_filename)
    if not prefix:
        return None
    index = index_files_by_prefix(
        data_root,
        _videos_dir(),
        extensions=_CAPTION_EXTS,
    )
    return index.get(prefix)


def anchor_id_from_placement(placement: dict) -> str:
    if not isinstance(placement, dict):
        return ""
    mode = str(placement.get("mode") or "anchor").strip().lower()
    if mode == "anchor":
        return str(placement.get("anchorId") or placement.get("primName") or "").strip()
    return ""


def claimed_anchor_ids(cms_points: list) -> Set[str]:
    """Anchors owned by active CMS rows (engine iconGroup scan skips these)."""
    claimed: Set[str] = set()
    for pt in cms_points or []:
        if not isinstance(pt, dict) or str(pt.get("_source") or "") != "cms":
            continue
        icon_cfg = pt.get("iconConfig")
        if not isinstance(icon_cfg, dict):
            continue
        mt = str(icon_cfg.get("mediaType") or "")
        pos = pt.get("position") or {}
        anchor = str(pos.get("primName") or "").strip()
        if not anchor:
            continue
        if mt == "spatialSound" and icon_cfg.get("soundUrl"):
            claimed.add(anchor)
        elif mt == "video360" and icon_cfg.get("videoUrl"):
            claimed.add(anchor)
        elif mt == "coinPoi":
            claimed.add(anchor)
        elif mt == "videobook" and icon_cfg.get("videoUrl"):
            claimed.add(anchor)
    return claimed
