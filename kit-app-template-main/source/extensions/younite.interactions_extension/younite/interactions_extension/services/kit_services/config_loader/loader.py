"""Stateful :class:`ConfigLoader` — file discovery, mtime, parse, iconGroup fan-out.

Intentional USD side-effects: session-layer payload/collider attach and NPC
spawn Xforms (see :mod:`.session_authoring`).
"""
from __future__ import annotations

import os
from typing import Any, List, Optional, Set

from .... import usd_helpers
from . import coins_loader
from . import expansion as exp
from . import session_authoring as sess
from .tutorial_spawn_config import parse_nav_tour_cfg
from . import cms_normalize
from . import merge as config_merge
from .paths import find_data_dir, resolve_engine_config_path
from .types import LoadedConfig, SpatialTriggerSpec


class ConfigLoader:
    """Stateful loader that tracks file mtime + scene changes."""

    SETTINGS_KEY = "/exts/younite.interactions_extension/data_file"

    def __init__(self, settings=None):
        self._settings = settings

        self._cfg_mtime: int = 0
        self._cfg_last_check_ms: int = 0
        self._cfg_warned_missing: bool = False
        self._raw_cfg: Optional[dict] = None
        self._last_scene_key: str = ""
        self._last_applied_theme: str = ""
        self._cms_manifest_revision: int = -1
        self._cms_reload_fresh: bool = False
        self._parse_in_progress: bool = False
        # True after a nonempty apply — lets scene.loaded skip remounting CMS for nothing.
        self._applied_nonempty: bool = False

    def reset(self) -> None:
        """Clear caches so the next :meth:`maybe_reload` definitely reloads."""
        self._cfg_mtime = 0
        self._cfg_last_check_ms = 0
        self._last_scene_key = ""
        self._parse_in_progress = False
        self._applied_nonempty = False
        try:
            from younite.cms_extension.cms_api.runtime_manifest import get_manifest_revision

            self._cms_manifest_revision = int(get_manifest_revision())
        except Exception:
            self._cms_manifest_revision = -1

    def get_config_path(self) -> str:
        """Resolve the engine config file path (``interactions/engine.json``)."""
        return resolve_engine_config_path(self._settings)

    def maybe_reload(
        self,
        *,
        now_ms: int,
        stage,
        media_content_theme: str = "horseshow",
        force: bool = False,
    ) -> Optional[LoadedConfig]:
        """Return a :class:`LoadedConfig` if a reload happened, else ``None``."""
        theme = str(media_content_theme or "horseshow").strip() or "horseshow"
        theme_changed = theme != str(self._last_applied_theme or "")

        from younite.cms_extension.cms_api.runtime_manifest import get_active_manifest, get_manifest_revision

        cms_revision = int(get_manifest_revision())
        cms_revision_changed = int(self._cms_manifest_revision or -1) != cms_revision

        if self._parse_in_progress:
            return None

        if not force:
            min_interval_ms = 250 if cms_revision_changed else 1000
            try:
                if (now_ms - int(self._cfg_last_check_ms or 0)) < min_interval_ms:
                    return None
            except Exception:
                pass
            if not theme_changed and not cms_revision_changed:
                return None
            if stage is not None and not self._stage_ready_for_config_reload(stage):
                return None
        try:
            self._cfg_last_check_ms = int(now_ms)
        except Exception:
            self._cfg_last_check_ms = int(now_ms)

        engine_path = self.get_config_path()
        if not engine_path:
            return None

        candidates = self._scene_candidates_from_stage(stage)
        scene_key = "|".join(sorted(candidates))

        try:
            engine_mtime = int(os.path.getmtime(engine_path))
        except Exception:
            if not self._cfg_warned_missing:
                self._cfg_warned_missing = True
                print(f"[interactions] engine config missing/unreadable: {engine_path}")
            return None

        same_engine = int(self._cfg_mtime or 0) == engine_mtime
        same_manifest = int(self._cms_manifest_revision or -1) == int(cms_revision)
        # force=True is for recovering from an early *empty* load. Once we have a
        # nonempty apply with the same engine+CMS revision, remounting CmsPlacements
        # again (scene.loaded + retry) only burns load time and leaves session junk.
        if (
            same_engine
            and same_manifest
            and scene_key == str(self._last_scene_key or "")
            and not theme_changed
            and not cms_revision_changed
            and (not force or self._applied_nonempty)
        ):
            if force and self._applied_nonempty:
                print(
                    "[interactions] config reload skipped — same CMS/engine already applied"
                )
            sess.repair_cm_icon_payload_scales()
            return None

        engine_raw = config_merge.load_json_file(engine_path)

        manifest_raw = get_active_manifest()

        data_root = find_data_dir()
        cms_points = cms_normalize.normalize_manifest_placements(
            manifest_raw,
            data_root=data_root,
            content_pack_id=theme,
        )
        raw = config_merge.merge_interaction_config(engine_raw, cms_points)
        self._raw_cfg = raw
        if cms_points:
            try:
                print(
                    f"[interactions] cms: merged {len(cms_points)} placement(s)"
                )
            except Exception:
                pass

        try:
            self._parse_in_progress = True
            self._cms_reload_fresh = cms_revision_changed
            result = self._parse(raw, candidates, stage, theme)
        except Exception as exc:
            print(f"[interactions] config parse failed: {exc}")
            raise
        finally:
            self._parse_in_progress = False

        if not force and len(result.all_points) == 0:
            engine_entries = len(raw.get("interactionPoints") or [])
            if engine_entries > 0:
                try:
                    print(
                        "[interactions] config reload deferred — 0 points resolved "
                        "(stage not ready for engine.json)"
                    )
                except Exception:
                    pass
                return None

        self._cfg_mtime = engine_mtime
        self._cms_manifest_revision = cms_revision
        self._last_scene_key = scene_key
        self._last_applied_theme = theme
        self._applied_nonempty = len(result.all_points) > 0
        return result

    @staticmethod
    def _scene_candidates_from_stage(stage) -> Set[str]:
        out: Set[str] = set()
        try:
            if not stage:
                return out
            root = stage.GetRootLayer()
            ident = str(getattr(root, "identifier", "") or "").strip()
            if ident:
                out.add(ident)
                try:
                    base = os.path.basename(ident)
                    if base:
                        out.add(base)
                        if "." in base:
                            out.add(base.rsplit(".", 1)[0])
                except Exception:
                    pass
        except Exception:
            pass
        return out

    @staticmethod
    def _stage_ready_for_interactions(stage) -> bool:
        """Skip premature reload while sublayers are still composing on the stage."""
        if not stage:
            return False
        try:
            world = stage.GetPrimAtPath("/World")
            if not world or not world.IsValid():
                return False
            for child in world.GetChildren():
                name = child.GetName()
                if name in ("Saga", "Oliv") or name.startswith(
                    ("coin_", "sound_location_", "npc_")
                ):
                    return True
            return False
        except Exception:
            return False

    def _stage_ready_for_config_reload(self, stage) -> bool:
        """World anchors exist and the root scene identity is known (scene filter works)."""
        if not self._stage_ready_for_interactions(stage):
            return False
        return bool(self._scene_candidates_from_stage(stage))

    @staticmethod
    def _scene_match(entry: dict, scene_candidates: set) -> bool:
        s = entry.get("scene", None)
        if s is None or (isinstance(s, str) and s.strip() == ""):
            return True
        if isinstance(s, list):
            return any(str(v) in scene_candidates for v in s)
        return str(s) in scene_candidates

    @staticmethod
    def _icon_group_matches_content_theme(pt: dict, media_content_theme: str) -> bool:
        tc = pt.get("contentThemes")
        if tc is None:
            return True
        if isinstance(tc, str):
            allowed = {tc.strip()} if str(tc).strip() else set()
        else:
            allowed = {str(x).strip() for x in tc if x is not None and str(x).strip()}
        if not allowed:
            return True
        return str(media_content_theme or "").strip() in allowed

    def _parse(
        self, raw: dict, scene_candidates: set, stage, media_content_theme: str = "horseshow",
    ) -> LoadedConfig:
        meters_per_unit = usd_helpers.get_stage_meters_per_unit(stage) if stage else 1.0
        result = LoadedConfig(meters_per_unit=meters_per_unit)
        nav_tour_cfg = parse_nav_tour_cfg(raw)

        raw_points = list(raw.get("interactionPoints") or [])
        active_cms_paths = self._active_cms_dynamic_paths(raw_points)
        if getattr(self, "_cms_reload_fresh", False):
            sess.clear_all_cms_session_placements()
        else:
            sess.prune_cms_placements(active_cms_paths)
        sess.sync_cms_session_mounts(
            raw_points,
            data_root=self._data_root(),
            replace_colliders=bool(getattr(self, "_cms_reload_fresh", False)),
        )
        # Nav POI xforms (toilets, quiet areas, exits, …) must be authored *after*
        # clear/remount — event change clears the whole ``CmsPlacements`` tree.
        self._ensure_cms_dynamic_xforms(raw_points)
        sess.repair_cm_icon_payload_scales()
        expanded_points: List[Any] = []
        for pt in raw_points:
            if not isinstance(pt, dict):
                continue
            if isinstance(pt.get("npcConfig"), dict):
                expanded_points.extend(exp.expand_npc_entry(pt))
            elif str(pt.get("interactionType") or "") == "iconGroup":
                expanded_points.extend(
                    self._expand_icon_group_entry(pt, media_content_theme)
                )
            elif isinstance(pt.get("iconConfig"), dict):
                icon_cfg_attach = pt.get("iconConfig") or {}
                if str(pt.get("_source") or "") == "cms":
                    pos_cfg_attach = pt.get("position") or {}
                    prim_attach = usd_helpers.resolve_prim_path_from_config(
                        pos_cfg_attach
                    )
                    if prim_attach:
                        media_type = str(icon_cfg_attach.get("mediaType") or "")
                        if media_type == "coinPoi":
                            coin_type = str(icon_cfg_attach.get("coinType") or "").strip()
                            if coin_type:
                                coins_loader.attach_registry_coin_at_prim(
                                    prim_attach,
                                    coin_type,
                                    data_root=self._data_root(),
                                )
                expanded_points.extend(exp.expand_icon_entry(pt))
            else:
                expanded_points.append(pt)

        for pt in expanded_points:
            if not isinstance(pt, dict):
                continue
            if not self._scene_match(pt, scene_candidates):
                continue
            _id = str(pt.get("id") or "").strip()
            if not _id:
                continue

            pos_cfg = pt.get("position") or {}
            npc_cfg_attach = pt.get("npcConfig")
            if isinstance(npc_cfg_attach, dict):
                asset_rel = str(npc_cfg_attach.get("avatarAsset") or "").strip()
                if asset_rel:
                    prim_attach = usd_helpers.resolve_prim_path_from_config(pos_cfg)
                    if prim_attach:
                        sess.attach_npc_payload(
                            prim_attach,
                            npc_cfg_attach,
                            data_root=self._data_root(),
                            interaction_id=_id,
                            nav_tour_cfg=nav_tour_cfg,
                        )

            result.all_points.append(pt)

            trigger_cfg = pt.get("trigger") or {}
            behaviors_cfg = pt.get("behaviors") or []
            if not isinstance(behaviors_cfg, list):
                behaviors_cfg = [behaviors_cfg] if behaviors_cfg else []

            pos_type = str(pos_cfg.get("type") or "xform")
            trigger_type = str(trigger_cfg.get("type") or "proximity")
            behavior_types = {str(b.get("type") or "") for b in behaviors_cfg if isinstance(b, dict)}

            world_pos = None
            bounds = None

            if pos_type == "xform":
                prim_path = usd_helpers.resolve_prim_path_from_config(pos_cfg)
                if prim_path:
                    world_pos = usd_helpers.resolve_prim_position(prim_path)
                if world_pos is None and pos_cfg.get("_cmsDynamicPlacement"):
                    coords = pos_cfg.get("coordinates")
                    if isinstance(coords, (list, tuple)) and len(coords) >= 3:
                        world_pos = (
                            float(coords[0]),
                            float(coords[1]),
                            float(coords[2]),
                        )
            elif pos_type == "coordinates":
                coords = pos_cfg.get("coordinates")
                if isinstance(coords, (list, tuple)) and len(coords) >= 3:
                    world_pos = (float(coords[0]), float(coords[1]), float(coords[2]))
            elif pos_type == "volume":
                prim_path = str(pos_cfg.get("primPath") or "")
                if prim_path:
                    world_pos, bounds = usd_helpers.resolve_prim_bounds(prim_path)
            elif pos_type == "geoCoords":
                print(f"[interactions] geoCoords position not yet supported, skipping: {_id}")
                continue

            if world_pos is None:
                continue

            offset = pos_cfg.get("positionOffset")
            if isinstance(offset, (list, tuple)) and len(offset) >= 3:
                ox, oy, oz = float(offset[0]), float(offset[1]), float(offset[2])
                world_pos = (
                    world_pos[0] + ox,
                    world_pos[1] + oy,
                    world_pos[2] + oz,
                )

            npc_cfg = pt.get("npcConfig")
            if isinstance(npc_cfg, dict):
                npc_prim_path = usd_helpers.resolve_prim_path_from_config(pos_cfg)
                radius_m = trigger_cfg.get("radiusMeters")
                web_npc = exp.npc_config_for_web(npc_cfg)
                if npc_prim_path and not web_npc.get("primPath"):
                    web_npc["primPath"] = npc_prim_path
                result.npc_registry[_id] = {
                    "prim_path": npc_prim_path,
                    "radius_meters": float(radius_m) if radius_m is not None else None,
                    "npc_config": web_npc,
                }

            icon_cfg = pt.get("iconConfig")
            if isinstance(icon_cfg, dict):
                icon_prim_path = usd_helpers.resolve_prim_path_from_config(pos_cfg)
                radius_m = trigger_cfg.get("radiusMeters")
                max_vert_m = trigger_cfg.get("maxVerticalMeters")
                icon_cfg_with_path = dict(icon_cfg)
                if icon_prim_path:
                    icon_cfg_with_path["primPath"] = icon_prim_path
                icon_reg_entry = {
                    "prim_path": icon_prim_path,
                    "radius_meters": float(radius_m) if radius_m is not None else None,
                    "icon_config": icon_cfg_with_path,
                }
                if max_vert_m is not None:
                    icon_reg_entry["max_vertical_meters"] = float(max_vert_m)
                result.icon_registry[_id] = icon_reg_entry

            if trigger_type == "click":
                click_path = usd_helpers.resolve_prim_path_from_config(pos_cfg)
                if click_path:
                    result.click_points_by_path[click_path] = pt
                    if pos_cfg.get("_cmsDynamicPlacement"):
                        from .cms_normalize import (
                            CMS_PLACEMENTS_ROOT,
                            cms_pick_anchor_path,
                            cms_pick_collider_path_for_placement,
                        )

                        if click_path.startswith(CMS_PLACEMENTS_ROOT):
                            pick_anchor = cms_pick_anchor_path(click_path)
                            if pick_anchor:
                                result.click_points_by_path[pick_anchor] = pt
                                collider = cms_pick_collider_path_for_placement(click_path)
                                if collider:
                                    result.click_points_by_path[collider] = pt
            elif trigger_type in ("proximity", "volume"):
                activation = str(trigger_cfg.get("activation") or "always")
                one_shot = bool(trigger_cfg.get("oneShot", False))
                xz_only = bool(trigger_cfg.get("xzOnly", False))
                radius = float(trigger_cfg.get("radius", 1.50) or 1.50)
                radius_meters = trigger_cfg.get("radiusMeters")
                radius_meters = float(radius_meters) if radius_meters is not None else None

                result.spatial_triggers.append(SpatialTriggerSpec(
                    trigger_id=_id,
                    position=world_pos,
                    trigger_type=trigger_type,
                    radius=radius,
                    radius_meters=radius_meters,
                    xz_only=xz_only,
                    one_shot=one_shot,
                    activation=activation,
                    behaviors=list(behaviors_cfg),
                    bounds=bounds,
                    active=(activation == "always"),
                ))

            if "projectable" in behavior_types:
                it = str(pt.get("interactionType") or "")
                if it not in ("npc", "icon"):
                    result.projectable_points.append(pt)

        for pt in result.all_points:
            it = str(pt.get("interactionType") or "")
            pos_cfg = pt.get("position") or {}
            pp = usd_helpers.resolve_prim_path_from_config(pos_cfg)
            if not pp:
                continue
            if it == "npc" and pp not in result.npc_marker_paths:
                result.npc_marker_paths.append(pp)
            elif it == "icon" and isinstance(pt.get("iconConfig"), dict) and pp not in result.icon_marker_paths:
                # POI coins (mediaType: coinPoi) opt out of the standard
                # icon marker treatment (no top/bottom pyramids, no
                # per-frame Y self-rotation that would override the
                # authored arrow direction). Optional per-coin spin: when
                # ``iconConfig.spinEnabled`` is true (default), register with
                # ``InteractionMarkerService`` mode ``"coin"`` to drive the
                # ``xformOp:rotate{X|Y|Z}:spin`` op authored by
                # ``session_authoring.attach_coin_payload``.
                icon_cfg = pt.get("iconConfig") or {}
                if icon_cfg.get("mediaType") == "coinPoi":
                    spin_axis = str(icon_cfg.get("spinAxis") or "z").lower().strip()
                    if spin_axis not in ("x", "y", "z"):
                        spin_axis = "z"
                    if icon_cfg.get("spinEnabled", True) and (pp, spin_axis) not in result.coin_marker_paths:
                        result.coin_marker_paths.append((pp, spin_axis))
                    continue
                result.icon_marker_paths.append(pp)

        try:
            print(
                f"[interactions] loaded: {len(result.all_points)} points "
                f"(projectable={len(result.projectable_points)}, "
                f"clickable={len(result.click_points_by_path)}, "
                f"spatial={len(result.spatial_triggers)}, "
                f"npc={len(result.npc_registry)}, "
                f"icon={len(result.icon_registry)})"
            )
        except Exception:
            pass

        result.cms_reload_fresh = bool(getattr(self, "_cms_reload_fresh", False))
        return result

    def _ensure_cms_dynamic_xforms(self, raw_points: List[Any]) -> None:
        """Author all CMS transform Xforms before any payload attach (session-layer order)."""
        from younite.cms_extension.elevator_registry import get_cms_nav_xform_specs as get_elevator_nav_specs
        from younite.cms_extension.emergency_exit_registry import get_cms_nav_xform_specs as get_exit_nav_specs
        from younite.cms_extension.kiosk_registry import get_cms_nav_xform_specs as get_kiosk_nav_specs
        from younite.cms_extension.quiet_area_registry import get_cms_nav_xform_specs as get_quiet_nav_specs
        from younite.cms_extension.ticket_office_registry import get_cms_nav_xform_specs as get_ticket_office_nav_specs
        from younite.cms_extension.toilet_registry import get_cms_nav_xform_specs as get_toilet_nav_specs

        for pos_cfg in (
            list(get_toilet_nav_specs())
            + list(get_quiet_nav_specs())
            + list(get_exit_nav_specs())
            + list(get_kiosk_nav_specs())
            + list(get_ticket_office_nav_specs())
            + list(get_elevator_nav_specs())
        ):
            if isinstance(pos_cfg, dict) and pos_cfg.get("_cmsDynamicPlacement"):
                self._cms_dynamic_xform_ready(pos_cfg)
        for pt in raw_points:
            if not isinstance(pt, dict) or str(pt.get("_source") or "") != "cms":
                continue
            if not isinstance(pt.get("iconConfig"), dict) and not isinstance(pt.get("npcConfig"), dict):
                continue
            pos_cfg = pt.get("position") or {}
            if not pos_cfg.get("_cmsDynamicPlacement"):
                continue
            self._cms_dynamic_xform_ready(pos_cfg)

    @staticmethod
    def _active_cms_dynamic_paths(raw_points: List[Any]) -> Set[str]:
        from younite.cms_extension.elevator_registry import get_cms_nav_xform_specs as get_elevator_nav_specs
        from younite.cms_extension.emergency_exit_registry import get_cms_nav_xform_specs as get_exit_nav_specs
        from younite.cms_extension.kiosk_registry import get_cms_nav_xform_specs as get_kiosk_nav_specs
        from younite.cms_extension.quiet_area_registry import get_cms_nav_xform_specs as get_quiet_nav_specs
        from younite.cms_extension.ticket_office_registry import get_cms_nav_xform_specs as get_ticket_office_nav_specs
        from younite.cms_extension.toilet_registry import get_cms_nav_xform_specs as get_toilet_nav_specs

        paths: Set[str] = set()
        for pos_cfg in (
            list(get_toilet_nav_specs())
            + list(get_quiet_nav_specs())
            + list(get_exit_nav_specs())
            + list(get_kiosk_nav_specs())
            + list(get_ticket_office_nav_specs())
            + list(get_elevator_nav_specs())
        ):
            if not isinstance(pos_cfg, dict) or not pos_cfg.get("_cmsDynamicPlacement"):
                continue
            prim_path = usd_helpers.resolve_prim_path_from_config(pos_cfg)
            if prim_path:
                paths.add(str(prim_path))
        for pt in raw_points:
            if not isinstance(pt, dict) or str(pt.get("_source") or "") != "cms":
                continue
            pos_cfg = pt.get("position") or {}
            if not pos_cfg.get("_cmsDynamicPlacement"):
                continue
            prim_path = usd_helpers.resolve_prim_path_from_config(pos_cfg)
            if prim_path:
                paths.add(str(prim_path))
        return paths

    @staticmethod
    def _cms_dynamic_xform_ready(pos_cfg: dict) -> bool:
        prim_path = usd_helpers.resolve_prim_path_from_config(pos_cfg)
        coords = pos_cfg.get("coordinates")
        if not prim_path or not isinstance(coords, (list, tuple)) or len(coords) < 3:
            return False
        rot = pos_cfg.get("rotationEulerDeg")
        rot_tuple = None
        if isinstance(rot, (list, tuple)) and len(rot) >= 3:
            rot_tuple = (float(rot[0]), float(rot[1]), float(rot[2]))
        offset = sess.position_offset_tuple(pos_cfg)
        return sess.ensure_cms_placement_xform(
            prim_path,
            (float(coords[0]), float(coords[1]), float(coords[2])),
            rotation_euler_deg=rot_tuple,
            offset=offset,
        )

    def _expand_icon_group_entry(self, pt: dict, media_content_theme: str = "horseshow") -> list:
        if not self._icon_group_matches_content_theme(pt, media_content_theme):
            return []

        icon_cfg = pt.get("iconConfig") or {}
        if str(icon_cfg.get("kind") or "").strip() == "coin":
            return coins_loader.expand_coin_group_entry(pt, data_root=self._data_root())

        entry_id = str(pt.get("id") or "").strip() or "?"
        print(
            f"[interactions] iconGroup '{entry_id}': unsupported template "
            f"(engine.json uses iconGroup for coin_pois only)"
        )
        return []

    def _data_root(self):
        return find_data_dir()
