"""In-memory CMS event manifest — sole source for rich-media ``data[]`` rows at runtime."""
from __future__ import annotations

from typing import Any, Dict

_active_manifest: Dict[str, Any] = {"data": []}
_revision: int = 0
_reload_pending: bool = False


def enable_api_manifest_mode(*, empty: bool = True) -> None:
    """Reset runtime manifest to empty (engine-only until a CMS event is selected)."""
    global _active_manifest, _revision
    _active_manifest = {"data": []}
    _revision += 1


def set_active_manifest(manifest: Dict[str, Any]) -> None:
    """Publish adapted ``{ data: [...] }`` for the selected CMS event."""
    global _active_manifest, _revision
    _active_manifest = manifest if isinstance(manifest, dict) else {"data": []}
    _revision += 1


def get_active_manifest() -> Dict[str, Any]:
    """Return the in-memory CMS manifest (empty ``data`` when no event is selected)."""
    return _active_manifest


def get_manifest_revision() -> int:
    return int(_revision)


def request_config_reload_on_main() -> None:
    """Ask interactions extension to reload on the next Kit update (main thread)."""
    global _reload_pending
    _reload_pending = True


def peek_config_reload_pending() -> bool:
    """Return whether a main-thread reload was requested (does not clear)."""
    return bool(_reload_pending)


def clear_config_reload_pending() -> None:
    """Clear a pending main-thread reload after it was applied successfully."""
    global _reload_pending
    _reload_pending = False


def consume_config_reload_pending() -> bool:
    """Return True once when a main-thread reload was requested."""
    if not peek_config_reload_pending():
        return False
    clear_config_reload_pending()
    return True
