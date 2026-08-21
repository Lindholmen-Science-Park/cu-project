"""Session-layer CMS rich-media mount — uses shared ``session_cms_placement`` tree."""
from __future__ import annotations

from typing import Optional, Tuple

from .session_cms_placement import (
    DEFAULT_COLLIDER_SCALE,
    DEFAULT_COLLIDER_TRANSLATE,
    apply_placement_visual_offset,
    clear_all_cms_session_placements,
    ensure_cms_placement_xform,
    mount_cms_session_asset,
    position_offset_tuple,
    prune_cms_placements,
)

ICON_COLLIDER_SCALE = DEFAULT_COLLIDER_SCALE
ICON_COLLIDER_TRANSLATE = DEFAULT_COLLIDER_TRANSLATE


def apply_icon_visual_offset(
    prim_path: str,
    offset: Tuple[float, float, float],
) -> None:
    """Backward-compatible alias for CMS placement visual offset."""
    apply_placement_visual_offset(prim_path, offset)


def mount_cms_rich_media(
    prim_path: str,
    asset_rel_path: str,
    *,
    data_root,
    model_translate: Optional[Tuple[float, float, float]] = None,
    replace_collider: bool = False,
) -> bool:
    """Mount CMS rich media via the shared session placement + pick-collider pipeline."""
    return mount_cms_session_asset(
        prim_path,
        asset_rel_path,
        data_root=data_root,
        model_translate=model_translate,
        replace_collider=replace_collider,
        purpose_label="cmsIcon",
        show_source="interactions_cmsIcon",
    )


def sync_cms_rich_media_mounts(raw_points, *, data_root, replace_colliders: bool = False) -> None:
    """Ensure pose + payload + pick collider for every active CMS rich-media row."""
    from .... import usd_helpers

    mounted = 0
    failed = 0
    for pt in raw_points or []:
        if not isinstance(pt, dict) or str(pt.get("_source") or "") != "cms":
            continue
        icon_cfg = pt.get("iconConfig")
        if not isinstance(icon_cfg, dict):
            continue
        media_type = str(icon_cfg.get("mediaType") or "")
        if media_type == "coinPoi":
            continue

        pos_cfg = pt.get("position") or {}
        prim_path = usd_helpers.resolve_prim_path_from_config(pos_cfg)
        if not prim_path:
            failed += 1
            continue

        model_translate = position_offset_tuple(pos_cfg)
        if pos_cfg.get("_cmsDynamicPlacement"):
            coords = pos_cfg.get("coordinates")
            if not isinstance(coords, (list, tuple)) or len(coords) < 3:
                failed += 1
                continue
            rot = pos_cfg.get("rotationEulerDeg")
            rot_tuple = None
            if isinstance(rot, (list, tuple)) and len(rot) >= 3:
                rot_tuple = (float(rot[0]), float(rot[1]), float(rot[2]))
            if not ensure_cms_placement_xform(
                prim_path,
                (float(coords[0]), float(coords[1]), float(coords[2])),
                rotation_euler_deg=rot_tuple,
                offset=model_translate,
            ):
                print(f"[interactions] cms mount: placement xform failed for {prim_path}")
                failed += 1
                continue
            model_translate = None

        asset_rel = str(icon_cfg.get("iconAsset") or "").strip()
        if not asset_rel and media_type == "videobook":
            asset_rel = "interaction_icons/ipad.usd"
        if not asset_rel:
            failed += 1
            continue

        if mount_cms_rich_media(
            prim_path,
            asset_rel,
            data_root=data_root,
            model_translate=model_translate,
            replace_collider=replace_colliders,
        ):
            mounted += 1
        else:
            failed += 1
            print(
                f"[interactions] cms mount failed: {prim_path} "
                f"(mediaType={media_type})"
            )

    if mounted or failed:
        print(f"[interactions] cms rich-media mount: ok={mounted} failed={failed}")


def sync_cms_session_mounts(raw_points, *, data_root, replace_colliders: bool = False) -> None:
    """Mount all CMS session-layer 3D assets (rich media today; more kinds later)."""
    sync_cms_rich_media_mounts(
        raw_points,
        data_root=data_root,
        replace_colliders=replace_colliders,
    )


def attach_icon_payload(
    prim_path: str,
    asset_rel_path: str,
    *,
    data_root,
    model_translate: Optional[Tuple[float, float, float]] = None,
) -> bool:
    """Attach icon payload + pick collider on a CMS placement Xform."""
    return mount_cms_rich_media(
        prim_path,
        asset_rel_path,
        data_root=data_root,
        model_translate=model_translate,
    )
