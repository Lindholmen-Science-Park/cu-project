"""Session-layer USD authoring — public facade for config loader and marker service."""
from __future__ import annotations

from .session_coin_authoring import attach_coin_payload
from .session_cms_placement import (
    apply_placement_visual_offset,
    clear_all_cms_session_placements,
    ensure_cms_placement_xform,
    mount_cms_session_asset,
    position_offset_tuple,
    prune_cms_placements,
    repair_cm_icon_payload_scales,
)
from .session_icon_authoring import (
    attach_icon_payload,
    mount_cms_rich_media,
    sync_cms_rich_media_mounts,
    sync_cms_session_mounts,
)
from .session_npc_authoring import attach_npc_payload
from .session_spawn_authoring import (
    create_or_update_npc_spawn_point,
    create_or_update_tutorial_spawn_point,
)

# Backward-compatible aliases
apply_icon_visual_offset = apply_placement_visual_offset

__all__ = [
    "apply_icon_visual_offset",
    "apply_placement_visual_offset",
    "attach_coin_payload",
    "attach_icon_payload",
    "attach_npc_payload",
    "clear_all_cms_session_placements",
    "create_or_update_npc_spawn_point",
    "create_or_update_tutorial_spawn_point",
    "ensure_cms_placement_xform",
    "mount_cms_rich_media",
    "mount_cms_session_asset",
    "position_offset_tuple",
    "prune_cms_placements",
    "repair_cm_icon_payload_scales",
    "sync_cms_rich_media_mounts",
    "sync_cms_session_mounts",
]
