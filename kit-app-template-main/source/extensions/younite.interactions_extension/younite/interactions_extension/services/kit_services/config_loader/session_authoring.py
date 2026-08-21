"""Session-layer USD authoring — public facade for config loader and marker service."""
from __future__ import annotations

from .session_coin_authoring import attach_coin_payload
from .session_icon_authoring import (
    apply_icon_visual_offset,
    attach_icon_payload,
    clear_all_cms_session_placements,
    ensure_cms_placement_xform,
    position_offset_tuple,
    prune_cms_placements,
    sync_cms_rich_media_mounts,
)
from .session_npc_authoring import attach_npc_payload
from .session_spawn_authoring import (
    create_or_update_npc_spawn_point,
    create_or_update_tutorial_spawn_point,
)

__all__ = [
    "apply_icon_visual_offset",
    "attach_coin_payload",
    "attach_icon_payload",
    "attach_npc_payload",
    "clear_all_cms_session_placements",
    "create_or_update_npc_spawn_point",
    "create_or_update_tutorial_spawn_point",
    "ensure_cms_placement_xform",
    "position_offset_tuple",
    "prune_cms_placements",
    "sync_cms_rich_media_mounts",
]
