"""In-memory CMS environmental sound beds — group → loop file + volume from selected event."""
from __future__ import annotations

from typing import Any, Dict

_groups: Dict[str, Dict[str, Any]] = {}


def clear_cms_environmental_sounds() -> None:
    global _groups
    _groups = {}


def set_cms_environmental_sounds(groups: Dict[str, Dict[str, Any]]) -> None:
    """Publish CMS ``kind: environmentalSound`` group overrides for the current event."""
    global _groups
    _groups = dict(groups)


def get_cms_environmental_sound_groups() -> Dict[str, Dict[str, Any]]:
    """Return group id → ``{ file, volume }`` when an event supplies environmental rows."""
    return dict(_groups)
