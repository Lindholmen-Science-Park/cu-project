from __future__ import annotations

import omni.ext


def _resolve_prim_position(prim_path: str):
    """Resolve a USD prim path to its world-space (x, y, z) position."""
    try:
        import omni.usd
        from pxr import Usd, UsdGeom

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return None
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return None
        cache = UsdGeom.XformCache(Usd.TimeCode.Default())
        m = cache.GetLocalToWorldTransform(prim)
        if hasattr(m, "ExtractTranslation"):
            t = m.ExtractTranslation()
            return (float(t[0]), float(t[1]), float(t[2]))
        return (float(m[3][0]), float(m[3][1]), float(m[3][2]))
    except Exception:
        return None


def _resolve_prim_bounds(prim_path: str):
    """Resolve a USD prim to its world-space AABB: ((minX,minY,minZ),(maxX,maxY,maxZ))."""
    try:
        import omni.usd
        from pxr import Usd, UsdGeom

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return None, None
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return None, None
        imageable = UsdGeom.Imageable(prim)
        bbox = imageable.ComputeWorldBound(Usd.TimeCode.Default(), "default", "render")
        rng = bbox.GetRange()
        if rng.IsEmpty():
            return None, None
        mn = rng.GetMin()
        mx = rng.GetMax()
        bounds = (
            (float(mn[0]), float(mn[1]), float(mn[2])),
            (float(mx[0]), float(mx[1]), float(mx[2])),
        )
        center = (
            (bounds[0][0] + bounds[1][0]) / 2.0,
            (bounds[0][1] + bounds[1][1]) / 2.0,
            (bounds[0][2] + bounds[1][2]) / 2.0,
        )
        return center, bounds
    except Exception:
        return None, None


def _resolve_prim_top(prim_path: str):
    """Get the world-space top of a prim's Collider child cube.

    Convention: interactive prims have a child ``Cube "Collider"`` whose
    local-space top (0, 1, 0) maps to the display anchor above the object.
    """
    try:
        import omni.usd
        from pxr import Usd, UsdGeom, Gf

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return None
        collider = stage.GetPrimAtPath(f"{prim_path}/Collider")
        if not collider or not collider.IsValid():
            return None
        cache = UsdGeom.XformCache(Usd.TimeCode.Default())
        l2w = cache.GetLocalToWorldTransform(collider)
        top = l2w.Transform(Gf.Vec3d(0, 1, 0))
        return (float(top[0]), float(top[1]), float(top[2]))
    except Exception:
        return None


_active_rotations: dict = {}

def _start_rotation_toward(prim_path: str, target_pos, duration: float = 0.6):
    """Queue a smooth Y-axis rotation of a prim toward a target world position."""
    try:
        import math, time
        import omni.usd
        from pxr import Usd, UsdGeom, Gf

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return
        orient_attr = prim.GetAttribute("xformOp:orient")
        if not orient_attr or not orient_attr.IsValid():
            return

        cache = UsdGeom.XformCache(Usd.TimeCode.Default())
        l2w = cache.GetLocalToWorldTransform(prim)
        prim_pos = l2w.ExtractTranslation()

        cur = orient_attr.Get()
        start_angle = 2.0 * math.atan2(float(cur.GetImaginary()[1]), float(cur.GetReal()))

        dx = float(target_pos[0]) - float(prim_pos[0])
        dz = float(target_pos[2]) - float(prim_pos[2])
        end_angle = math.atan2(dx, dz)

        diff = end_angle - start_angle
        while diff > math.pi:
            diff -= 2.0 * math.pi
        while diff < -math.pi:
            diff += 2.0 * math.pi

        _active_rotations[prim_path] = {
            "start_angle": start_angle,
            "diff": diff,
            "start_time": time.time(),
            "duration": duration,
        }
    except Exception:
        pass


def _tick_rotations():
    """Advance all queued smooth rotations. Called once per update frame."""
    if not _active_rotations:
        return
    try:
        import math, time
        import omni.usd
        from pxr import Gf

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return

        now = time.time()
        done = []
        for prim_path, r in _active_rotations.items():
            t = min((now - r["start_time"]) / r["duration"], 1.0)
            t_ease = t * t * (3.0 - 2.0 * t)
            angle = r["start_angle"] + r["diff"] * t_ease
            half = angle / 2.0
            quat = Gf.Quatf(math.cos(half), 0, math.sin(half), 0)

            prim = stage.GetPrimAtPath(prim_path)
            if prim and prim.IsValid():
                orient_attr = prim.GetAttribute("xformOp:orient")
                if orient_attr and orient_attr.IsValid():
                    orient_attr.Set(quat)
            if t >= 1.0:
                done.append(prim_path)

        for p in done:
            _active_rotations.pop(p, None)
    except Exception:
        pass


def _resolve_prim_path_from_config(pos_cfg: dict) -> str:
    """Resolve a prim path from position config, supporting both primPath and primName."""
    prim_path = str(pos_cfg.get("primPath") or "").strip()
    if not prim_path:
        prim_name = str(pos_cfg.get("primName") or "").strip()
        if prim_name:
            prim_path = f"/World/{prim_name}"
    return prim_path


class InteractionsExtension(omni.ext.IExt):
    """
    Unified spatial interactions extension.

    - Proximity / volume triggers: per-frame check, dispatch ``interactionPointTriggered``
    - Projectable overlays: throttled projection to screen coordinates
    - Clickables: consume ``younite.pick.response``, route to ActionHandlerService
    - Kit is the single source of truth; web receives definitions via ``interactionPointsSync``
    """

    UPDATE_EVENT = "uiInteractionBoxesUpdate"
    WEB_ACTION_EVENT = "interactionTriggered"
    NAV_REQUEST_EVENT = "younite.navigation.requestPoint"
    POINT_TRIGGERED_EVENT = "interactionPointTriggered"
    POINTS_SYNC_EVENT = "interactionPointsSync"
    NPC_NEAREST_EVENT = "npcNearestUpdate"
    ICON_NEAREST_EVENT = "iconNearestUpdate"

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._update_sub = None
        self._stage_sub = None

        self._enabled_range = True
        self._min_interval_ms = 100
        self._last_sent_ms = 0

        self._settings = None
        try:
            import carb.settings as carb_settings

            self._settings = carb_settings.get_settings()
            self._enabled_range = bool(
                self._settings.get("/exts/younite.interactions_extension/range_overlays_enabled")
            )
            self._min_interval_ms = int(self._settings.get("/exts/younite.interactions_extension/update_interval_ms") or 100)
        except Exception:
            pass

        from .projection_service import ProjectionService
        from .action_handler_service import ActionHandlerService
        from .spatial_trigger_service import SpatialTriggerService
        from .approach_service import ApproachService
        from younite.messaging_core_extension.message_utils import register_outbound_events

        self._projection = ProjectionService()

        def _dispatch(name: str, payload: dict) -> None:
            try:
                import carb.eventdispatcher

                carb.eventdispatcher.get_eventdispatcher().dispatch_event(
                    name, payload if isinstance(payload, dict) else {}
                )
            except Exception:
                pass

        self._action_handler = ActionHandlerService(dispatch_event=_dispatch, emit_web_event=_dispatch)

        # Config state
        self._cfg_mtime = 0
        self._cfg_last_check_ms = 0
        self._cfg_warned_missing = False
        self._raw_cfg = None
        self._last_scene_key = ""

        # Classified interaction points (populated on config load)
        self._all_points: list = []             # raw v2 dicts for sync
        self._projectable_points: list = []     # any behaviors[].type == projectable
        self._click_points_by_path: dict = {}   # trigger.type == click, keyed by primPath
        self._last_items_count: int = 0         # track items sent to avoid spamming empty updates

        # NPC registry for nearest-NPC proximity system
        self._npc_registry: dict = {}           # id -> {prim_path, radius_meters, npc_config}
        self._last_nearest_npc_id: str = ""     # track changes to avoid redundant sends

        # Icon registry for nearest-icon proximity system
        self._icon_registry: dict = {}          # id -> {prim_path, radius_meters, icon_config}
        self._last_nearest_icon_id: str = ""    # track changes to avoid redundant sends

        # Auto-move suppression: skip proximity/nearest/projectables while navigating
        self._auto_move_active: bool = False

        try:
            register_outbound_events([
                self.UPDATE_EVENT,
                self.WEB_ACTION_EVENT,
                self.POINTS_SYNC_EVENT,
                self.POINT_TRIGGERED_EVENT,
                self.NPC_NEAREST_EVENT,
                self.ICON_NEAREST_EVENT,
            ])
        except Exception:
            pass

        # Player location from player core
        from younite.usd_viewer_player_core_extension import extension as _player_core_mod
        _instance = getattr(_player_core_mod, "_instance", None)
        self._player_location_service = _instance.get_player_location_service() if _instance else None

        # Spatial trigger service
        self._spatial_service = SpatialTriggerService(
            get_player_position=self._get_player_world_pos,
        )

        def _on_trigger_entered(trigger):
            try:
                from younite.messaging_core_extension.message_utils import dispatch_to_events2

                dispatch_to_events2(self.POINT_TRIGGERED_EVENT, {
                    "pointId": trigger.trigger_id,
                    "triggerType": trigger.trigger_type,
                    "behaviors": trigger.behaviors,
                })
                print(f"[interactions] Triggered: {trigger.trigger_id} (type={trigger.trigger_type}, behaviors={len(trigger.behaviors)})")
            except Exception as e:
                print(f"[interactions] trigger dispatch failed: {e}")

        self._spatial_service.on_enter(_on_trigger_entered)

        def _safe_mpu():
            try:
                import omni.usd
                stage = omni.usd.get_context().get_stage()
                return self._get_stage_meters_per_unit(stage) if stage else 0.01
            except Exception:
                return 0.01

        self._approach_service = ApproachService(
            get_player_pos=self._get_player_world_pos,
            get_meters_per_unit=_safe_mpu,
        )

        from .interaction_marker_service import InteractionMarkerService
        self._marker_service = InteractionMarkerService()

        self._subscribe_events()
        self._start_update_loop()
        self._subscribe_stage_events()

        try:
            print(f"[interactions] started (intervalMs={self._min_interval_ms})")
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Config loading
    # ------------------------------------------------------------------

    def _get_config_path(self) -> str:
        try:
            if self._settings:
                p = str(self._settings.get("/exts/younite.interactions_extension/data_file") or "").strip()
                if p:
                    return p
        except Exception:
            pass

        try:
            from pathlib import Path

            here = Path(__file__).resolve()
            probe = here
            for _ in range(12):
                if probe.name.lower() == "source" and (probe / "data" / "interactions.json").exists():
                    return str(probe / "data" / "interactions.json")
                if probe.name.lower() == "kit-app-template-main" and (probe / "source" / "data" / "interactions.json").exists():
                    return str(probe / "source" / "data" / "interactions.json")
                if probe.parent == probe:
                    break
                probe = probe.parent
        except Exception:
            pass
        return ""

    @staticmethod
    def _scene_candidates_from_stage(stage) -> set:
        out = set()
        try:
            if not stage:
                return out
            root = stage.GetRootLayer()
            ident = str(getattr(root, "identifier", "") or "").strip()
            if ident:
                out.add(ident)
                try:
                    import os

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

    def _maybe_reload_config(self, *, now_ms: int, stage=None) -> None:
        try:
            last_check = int(getattr(self, "_cfg_last_check_ms", 0) or 0)
            if (now_ms - last_check) < 1000:
                return
            self._cfg_last_check_ms = int(now_ms)
        except Exception:
            self._cfg_last_check_ms = int(now_ms)

        path = self._get_config_path()
        if not path:
            return

        candidates = self._scene_candidates_from_stage(stage)
        scene_key = "|".join(sorted(candidates))

        try:
            import os

            mtime = int(os.path.getmtime(path))
            same_file = int(getattr(self, "_cfg_mtime", 0) or 0) == mtime
            if same_file and scene_key == str(getattr(self, "_last_scene_key", "") or ""):
                return
            self._cfg_mtime = mtime
        except Exception:
            if not self._cfg_warned_missing:
                self._cfg_warned_missing = True
                print(f"[interactions] config missing/unreadable: {path}")
            return

        raw = None
        if not same_file or self._raw_cfg is None:
            try:
                import json

                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f) or {}
                self._raw_cfg = raw
            except Exception:
                return
        else:
            raw = self._raw_cfg or {}

        version = int(raw.get("version", 1) or 1)
        if version >= 2:
            self._load_v2(raw, candidates)
        else:
            self._load_v1(raw, candidates)

        self._last_scene_key = scene_key

    # ------------------------------------------------------------------
    # V2 config loading
    # ------------------------------------------------------------------

    @staticmethod
    def _expand_npc_entry(pt: dict) -> list:
        """Auto-expand a single NPC entry into pointer + click synthetic points."""
        npc_cfg = pt.get("npcConfig")
        if not isinstance(npc_cfg, dict):
            return [pt]

        _id = str(pt.get("id") or "").strip()
        pos_cfg = pt.get("position") or {}
        scene = pt.get("scene")
        trigger_cfg = pt.get("trigger") or {}
        approach_cfg = pt.get("approach")

        pointer_pt = {
            "id": f"{_id}__pointer",
            "label": npc_cfg.get("avatarName", _id),
            "interactionType": "npc",
            "category": "interactive",
            "scene": scene,
            "position": dict(pos_cfg),
            "trigger": dict(trigger_cfg),
            "_npc_pointer": True,
            "behaviors": [
                {"type": "projectable", "ui": {"style": "interactivePointer"}},
            ],
        }

        click_pt = {
            "id": f"{_id}__chat",
            "label": f"{npc_cfg.get('avatarName', _id)} Chat",
            "interactionType": "npc",
            "category": "interactive",
            "scene": scene,
            "position": {k: v for k, v in pos_cfg.items() if k != "positionOffset"},
            "trigger": {"type": "click", "activation": "always"},
            "behaviors": [
                {
                    "type": "action",
                    "actions": {
                        "onClick": [
                            {
                                "target": "web",
                                "action": "avatarChat.open",
                                "payload": dict(npc_cfg),
                            }
                        ]
                    },
                }
            ],
        }
        if approach_cfg:
            click_pt["approach"] = dict(approach_cfg)

        return [pt, pointer_pt, click_pt]

    @staticmethod
    def _expand_icon_entry(pt: dict) -> list:
        """Auto-expand an icon entry into pointer + click synthetic points."""
        icon_cfg = pt.get("iconConfig")
        if not isinstance(icon_cfg, dict):
            return [pt]

        _id = str(pt.get("id") or "").strip()
        pos_cfg = pt.get("position") or {}
        scene = pt.get("scene")
        trigger_cfg = pt.get("trigger") or {}

        pointer_pt = {
            "id": f"{_id}__pointer",
            "label": icon_cfg.get("iconName", _id),
            "interactionType": "icon",
            "category": "interactive",
            "scene": scene,
            "position": dict(pos_cfg),
            "trigger": dict(trigger_cfg),
            "_icon_pointer": True,
            "behaviors": [
                {"type": "projectable", "ui": {"style": "interactivePointer"}},
            ],
        }

        action_name = "spatialSound.open" if icon_cfg.get("mediaType") == "spatialSound" else "videobook.open"

        click_payload = dict(icon_cfg)
        prim_path = _resolve_prim_path_from_config(pos_cfg)
        if prim_path:
            click_payload["primPath"] = prim_path

        click_pt = {
            "id": f"{_id}__click",
            "label": f"{icon_cfg.get('iconName', _id)} Click",
            "interactionType": "icon",
            "category": "interactive",
            "scene": scene,
            "position": {k: v for k, v in pos_cfg.items() if k != "positionOffset"},
            "trigger": {"type": "click", "activation": "always"},
            "behaviors": [
                {
                    "type": "action",
                    "actions": {
                        "onClick": [
                            {
                                "target": "web",
                                "action": action_name,
                                "payload": click_payload,
                            }
                        ]
                    },
                }
            ],
        }

        return [pt, pointer_pt, click_pt]

    # ------------------------------------------------------------------
    # iconGroup expansion (template fans out across matching Xforms)
    # ------------------------------------------------------------------

    def _expand_icon_group_entry(self, pt: dict) -> list:
        """Fan out an iconGroup template across every matching Xform under /World.

        Discovers prims by glob (``primNamePattern``), binds each to a media file
        in ``soundsDir`` by leading number prefix in the prim name, attaches the
        shared icon payload + Collider via session-layer override, and synthesises
        a normal icon entry per match (passed through ``_expand_icon_entry`` to
        emit pointer + click).
        """
        icon_cfg = pt.get("iconConfig") or {}
        pattern = str(pt.get("primNamePattern") or "").strip()
        if not pattern or not isinstance(icon_cfg, dict):
            return []

        matches = self._find_xforms_by_glob(pattern)
        if not matches:
            if self._stage_has_world_children():
                print(f"[interactions] iconGroup '{pt.get('id')}': no Xforms match pattern '{pattern}'")
            return []

        media_dir = icon_cfg.get("soundsDir") or icon_cfg.get("videosDir") or ""
        media_index = self._index_files_by_prefix(media_dir) if media_dir else {}

        media_field = "soundUrl" if icon_cfg.get("mediaType") == "spatialSound" else "videoUrl"
        i18n_pattern = str(icon_cfg.get("i18nKeyPattern") or "interactions.{id}")
        icon_asset = icon_cfg.get("iconAsset")

        shared_icon = {
            k: v for k, v in icon_cfg.items()
            if k not in ("soundsDir", "videosDir", "iconAsset", "i18nKeyPattern")
        }

        expanded = []
        for prim_path, leaf_name in matches:
            prefix = self._extract_number_prefix(leaf_name)
            if prefix is None:
                print(f"[interactions] iconGroup: cannot extract number prefix from '{leaf_name}', skipping")
                continue
            media_filename = media_index.get(prefix)
            if not media_filename:
                print(
                    f"[interactions] iconGroup: no media file with prefix '{prefix}' in '{media_dir}' for {leaf_name}"
                )
                continue

            if icon_asset:
                self._attach_icon_payload(prim_path, str(icon_asset))

            synth_id = f"icon_{leaf_name}"
            i18n_base = i18n_pattern.format(id=synth_id)
            pos_offset = (pt.get("position") or {}).get("positionOffset")

            synth_entry = {
                "id": synth_id,
                "interactionType": "icon",
                "scene": pt.get("scene"),
                "position": {
                    "type": "xform",
                    "primName": leaf_name,
                    "positionOffset": pos_offset,
                },
                "trigger": dict(pt.get("trigger") or {}),
                "iconConfig": {
                    **shared_icon,
                    media_field: media_filename,
                    "greeting": f"{i18n_base}.greeting",
                    "title": f"{i18n_base}.title",
                    "subtitle": f"{i18n_base}.subtitle",
                    "soundTitle": f"{i18n_base}.soundTitle",
                },
            }
            expanded.extend(self._expand_icon_entry(synth_entry))

        return expanded

    @staticmethod
    def _stage_has_world_children() -> bool:
        """True if the stage is populated enough that /World has children.

        Used to suppress 'no Xforms match' warnings during the early
        pre-open load pass that happens before sublayers are composed.
        """
        try:
            import omni.usd
            stage = omni.usd.get_context().get_stage()
            if stage is None:
                return False
            world = stage.GetPrimAtPath("/World")
            if not world or not world.IsValid():
                return False
            return any(True for _ in world.GetAllChildren())
        except Exception:
            return False

    @staticmethod
    def _find_xforms_by_glob(pattern: str) -> list:
        """Recursively find prims under /World whose leaf name matches a glob."""
        import fnmatch

        try:
            import omni.usd
            stage = omni.usd.get_context().get_stage()
        except Exception:
            stage = None
        if stage is None:
            return []

        results = []
        try:
            world = stage.GetPrimAtPath("/World")
            if not world or not world.IsValid():
                return []
            for prim in world.GetAllChildren():
                results.extend(InteractionsExtension._collect_glob_matches(prim, pattern, fnmatch))
        except Exception:
            return []
        return results

    @staticmethod
    def _collect_glob_matches(prim, pattern: str, fnmatch_mod) -> list:
        out = []
        try:
            name = prim.GetName()
            if fnmatch_mod.fnmatch(name, pattern):
                out.append((str(prim.GetPath()), name))
            for child in prim.GetAllChildren():
                out.extend(InteractionsExtension._collect_glob_matches(child, pattern, fnmatch_mod))
        except Exception:
            pass
        return out

    def _data_root(self):
        """Return Path(source/data) derived from the resolved interactions.json path."""
        try:
            from pathlib import Path

            cfg = self._get_config_path()
            if cfg:
                return Path(cfg).resolve().parent
        except Exception:
            pass
        return None

    def _index_files_by_prefix(self, rel_dir: str) -> dict:
        """List files in <data_root>/<rel_dir>, return {numeric_prefix: filename}."""
        import os
        import re

        out: dict = {}
        root = self._data_root()
        if not root or not rel_dir:
            return out
        try:
            abs_dir = (root / rel_dir).resolve()
            if not abs_dir.is_dir():
                print(f"[interactions] iconGroup: media dir not found: {abs_dir}")
                return out
            for name in os.listdir(str(abs_dir)):
                m = re.match(r"^(\d+)_", name)
                if not m:
                    continue
                prefix = m.group(1)
                if prefix not in out:
                    out[prefix] = name
        except Exception:
            pass
        return out

    @staticmethod
    def _extract_number_prefix(leaf_name: str):
        """Extract trailing numeric token from a prim leaf name (preserving leading zeros)."""
        import re

        m = re.search(r"_(\d+)$", leaf_name)
        if not m:
            m = re.search(r"(\d+)$", leaf_name)
        return m.group(1) if m else None

    def _attach_icon_payload(self, prim_path: str, asset_rel_path: str) -> None:
        """Attach a payload reference + invisible Collider child via session-layer override.

        Structural create uses raw Sdf so the parent primSpec is guaranteed
        on the session layer before the child Cube is defined (avoids
        _DefinePrim failures). Attribute / schema authoring then runs through
        UsdGeom + UsdPhysics under an EditContext so the values land in the
        composed stage correctly. Idempotent on hot-reload.
        """
        try:
            import omni.usd
            from pxr import Sdf, Usd, UsdGeom, UsdPhysics, Gf

            stage = omni.usd.get_context().get_stage()
            if stage is None:
                return
            prim = stage.GetPrimAtPath(prim_path)
            if not prim or not prim.IsValid():
                return

            root = self._data_root()
            if not root:
                return
            abs_asset = (root / asset_rel_path).resolve()
            asset_str = str(abs_asset).replace("\\", "/")

            session_layer = stage.GetSessionLayer()

            parent_spec = Sdf.CreatePrimInLayer(session_layer, Sdf.Path(prim_path))
            if parent_spec is None:
                print(f"[interactions] iconGroup: cannot create primSpec on session layer for {prim_path}")
                return

            existing_assets = {str(item.assetPath) for item in
                               list(parent_spec.payloadList.prependedItems) +
                               list(parent_spec.payloadList.appendedItems)}
            if asset_str not in existing_assets:
                parent_spec.payloadList.prependedItems.append(Sdf.Payload(asset_str))

            collider_path = Sdf.Path(prim_path).AppendChild("Collider")
            if session_layer.GetPrimAtPath(collider_path) is None:
                Sdf.PrimSpec(parent_spec, "Collider", Sdf.SpecifierDef, "Cube")

                with Usd.EditContext(stage, session_layer):
                    cube_prim = stage.GetPrimAtPath(collider_path)
                    if cube_prim and cube_prim.IsValid():
                        cube = UsdGeom.Cube(cube_prim)
                        cube.AddTranslateOp().Set(Gf.Vec3d(0.0, 30.0, 0.0))
                        cube.AddScaleOp().Set(Gf.Vec3f(20.0, 30.0, 20.0))
                        cube.CreateVisibilityAttr().Set(UsdGeom.Tokens.invisible)
                        try:
                            collision = UsdPhysics.CollisionAPI.Apply(cube_prim)
                            collision.CreateCollisionEnabledAttr().Set(True)
                        except Exception:
                            pass
                        try:
                            from pxr import PhysxSchema
                            PhysxSchema.PhysxCollisionAPI.Apply(cube_prim)
                        except Exception:
                            pass
        except Exception as ex:
            print(f"[interactions] iconGroup: _attach_icon_payload failed for {prim_path}: {ex}")

    def _load_v2(self, raw: dict, scene_candidates: set) -> None:
        def _scene_match(entry: dict) -> bool:
            s = entry.get("scene", None)
            if s is None or (isinstance(s, str) and s.strip() == ""):
                return True
            if isinstance(s, list):
                return any(str(v) in scene_candidates for v in s)
            return str(s) in scene_candidates

        all_points = []
        projectable = []
        click_by_path = {}
        npc_registry = {}
        icon_registry = {}

        self._spatial_service.clear_all()

        try:
            import omni.usd
            stage = omni.usd.get_context().get_stage()
        except Exception:
            stage = None

        meters_per_unit = self._get_stage_meters_per_unit(stage) if stage else 0.01
        self._spatial_service.meters_per_unit = meters_per_unit

        raw_points = list(raw.get("interactionPoints") or [])
        expanded_points = []
        for pt in raw_points:
            if not isinstance(pt, dict):
                continue
            if isinstance(pt.get("npcConfig"), dict):
                expanded_points.extend(self._expand_npc_entry(pt))
            elif str(pt.get("interactionType") or "") == "iconGroup":
                expanded_points.extend(self._expand_icon_group_entry(pt))
            elif isinstance(pt.get("iconConfig"), dict):
                expanded_points.extend(self._expand_icon_entry(pt))
            else:
                expanded_points.append(pt)

        for pt in expanded_points:
            if not isinstance(pt, dict):
                continue
            if pt.get("_comment"):
                pass
            if not _scene_match(pt):
                continue
            _id = str(pt.get("id") or "").strip()
            if not _id:
                continue

            all_points.append(pt)

            pos_cfg = pt.get("position") or {}
            trigger_cfg = pt.get("trigger") or {}
            behaviors_cfg = pt.get("behaviors") or []
            if not isinstance(behaviors_cfg, list):
                behaviors_cfg = [behaviors_cfg] if behaviors_cfg else []

            pos_type = str(pos_cfg.get("type") or "xform")
            trigger_type = str(trigger_cfg.get("type") or "proximity")
            behavior_types = {str(b.get("type") or "") for b in behaviors_cfg if isinstance(b, dict)}

            # Resolve world position
            world_pos = None
            bounds = None

            if pos_type == "xform":
                prim_path = _resolve_prim_path_from_config(pos_cfg)
                if prim_path:
                    world_pos = _resolve_prim_position(prim_path)
            elif pos_type == "coordinates":
                coords = pos_cfg.get("coordinates")
                if isinstance(coords, (list, tuple)) and len(coords) >= 3:
                    world_pos = (float(coords[0]), float(coords[1]), float(coords[2]))
            elif pos_type == "volume":
                prim_path = str(pos_cfg.get("primPath") or "")
                if prim_path:
                    world_pos, bounds = _resolve_prim_bounds(prim_path)
            elif pos_type == "geoCoords":
                print(f"[interactions] geoCoords position not yet supported, skipping: {_id}")
                continue

            if world_pos is None:
                continue

            offset = pos_cfg.get("positionOffset")
            if isinstance(offset, (list, tuple)) and len(offset) >= 3:
                world_pos = (
                    world_pos[0] + float(offset[0]),
                    world_pos[1] + float(offset[1]),
                    world_pos[2] + float(offset[2]),
                )

            # Register NPC entries for nearest-NPC proximity tracking
            npc_cfg = pt.get("npcConfig")
            if isinstance(npc_cfg, dict):
                npc_prim_path = _resolve_prim_path_from_config(pos_cfg)
                radius_m = trigger_cfg.get("radiusMeters")
                npc_registry[_id] = {
                    "prim_path": npc_prim_path,
                    "radius_meters": float(radius_m) if radius_m is not None else None,
                    "npc_config": dict(npc_cfg),
                }

            # Register icon entries for nearest-icon proximity tracking
            icon_cfg = pt.get("iconConfig")
            if isinstance(icon_cfg, dict):
                icon_prim_path = _resolve_prim_path_from_config(pos_cfg)
                radius_m = trigger_cfg.get("radiusMeters")
                icon_cfg_with_path = dict(icon_cfg)
                if icon_prim_path:
                    icon_cfg_with_path["primPath"] = icon_prim_path
                icon_registry[_id] = {
                    "prim_path": icon_prim_path,
                    "radius_meters": float(radius_m) if radius_m is not None else None,
                    "icon_config": icon_cfg_with_path,
                }

            # Classify by trigger type
            if trigger_type == "click":
                click_path = _resolve_prim_path_from_config(pos_cfg)
                if click_path:
                    click_by_path[click_path] = pt
            elif trigger_type in ("proximity", "volume"):
                activation = str(trigger_cfg.get("activation") or "always")
                one_shot = bool(trigger_cfg.get("oneShot", False))
                xz_only = bool(trigger_cfg.get("xzOnly", False))
                radius = float(trigger_cfg.get("radius", 150.0) or 150.0)
                radius_meters = trigger_cfg.get("radiusMeters")
                if radius_meters is not None:
                    radius_meters = float(radius_meters)
                else:
                    radius_meters = None

                is_active = activation == "always"

                self._spatial_service.add_trigger(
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
                    active=is_active,
                )

            if "projectable" in behavior_types:
                it = str(pt.get("interactionType") or "")
                if it not in ("npc", "icon"):
                    projectable.append(pt)

        self._all_points = all_points
        self._projectable_points = projectable
        self._click_points_by_path = click_by_path
        self._npc_registry = npc_registry
        self._last_nearest_npc_id = ""
        self._icon_registry = icon_registry
        self._last_nearest_icon_id = ""

        npc_paths = []
        icon_paths = []
        for pt in all_points:
            it = str(pt.get("interactionType") or "")
            pos_cfg = pt.get("position") or {}
            pp = _resolve_prim_path_from_config(pos_cfg)
            if not pp:
                continue
            if it == "npc" and pp not in npc_paths:
                npc_paths.append(pp)
            elif it == "icon" and isinstance(pt.get("iconConfig"), dict) and pp not in icon_paths:
                icon_paths.append(pp)
        if npc_paths:
            try:
                self._marker_service.create_markers(npc_paths, mode="npc")
            except Exception as e:
                print(f"[interactions] NPC marker error: {e}")
        if icon_paths:
            try:
                self._marker_service.create_markers(icon_paths, mode="icon")
            except Exception as e:
                print(f"[interactions] Icon marker error: {e}")

        try:
            print(
                f"[interactions] v2 loaded: {len(all_points)} points "
                f"(projectable={len(projectable)}, clickable={len(click_by_path)}, "
                f"spatial={len(self._spatial_service._triggers)}, npc={len(npc_registry)}, "
                f"icon={len(icon_registry)})"
            )
        except Exception:
            pass

        self._sync_to_web()

    # ------------------------------------------------------------------
    # V1 fallback (legacy interactions + clickables format)
    # ------------------------------------------------------------------

    def _load_v1(self, raw: dict, scene_candidates: set) -> None:
        def _scene_match(entry: dict) -> bool:
            s = entry.get("scene", None)
            if s is None or (isinstance(s, str) and s.strip() == ""):
                return True
            if isinstance(s, list):
                return any(str(v) in scene_candidates for v in s)
            return str(s) in scene_candidates

        projectable = []
        click_by_path = {}
        all_points = []

        for it in list(raw.get("interactions") or []):
            if not isinstance(it, dict) or not _scene_match(it):
                continue
            _id = str(it.get("id") or "").strip()
            if not _id:
                continue
            v2 = {
                "id": _id,
                "label": it.get("ui", {}).get("title", _id) if isinstance(it.get("ui"), dict) else _id,
                "scene": it.get("scene"),
                "position": {},
                "trigger": {
                    "type": "proximity",
                    "radiusMeters": it.get("rangeMeters"),
                    "activation": "always",
                },
                "behaviors": [
                    {
                        "type": "projectable",
                        "ui": it.get("ui") if isinstance(it.get("ui"), dict) else {},
                    },
                ],
            }
            wc = it.get("usdWorldCoordinates")
            if isinstance(wc, (list, tuple)) and len(wc) >= 3:
                v2["position"] = {"type": "coordinates", "coordinates": list(wc)}
            elif it.get("realWorldCoordinates"):
                rc = it["realWorldCoordinates"]
                v2["position"] = {
                    "type": "geoCoords",
                    "latitude": rc.get("latitude"),
                    "longitude": rc.get("longitude"),
                }
            else:
                v2["position"] = {"type": "xform", "primPath": f"/World/{_id}"}

            projectable.append(v2)
            all_points.append(v2)

        for c in list(raw.get("clickables") or []):
            if not isinstance(c, dict) or not _scene_match(c):
                continue
            prim_path = str(c.get("primPath") or "").strip()
            if not prim_path:
                continue
            v2 = {
                "id": c.get("id", prim_path),
                "scene": c.get("scene"),
                "position": {"type": "xform", "primPath": prim_path},
                "trigger": {"type": "click", "activation": "always"},
                "behaviors": [
                    {
                        "type": "action",
                        "actions": c.get("actions") or {},
                    },
                ],
            }
            click_by_path[prim_path] = v2
            all_points.append(v2)

        self._all_points = all_points
        self._projectable_points = projectable
        self._click_points_by_path = click_by_path

        try:
            print(f"[interactions] v1 loaded: projectable={len(projectable)}, clickable={len(click_by_path)}")
        except Exception:
            pass

        self._sync_to_web()

    # ------------------------------------------------------------------
    # Sync definitions to web
    # ------------------------------------------------------------------

    def _sync_to_web(self) -> None:
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2(self.POINTS_SYNC_EVENT, {
                "points": self._all_points,
            })
            print(f"[interactions] synced {len(self._all_points)} points to web")
        except Exception as e:
            print(f"[interactions] sync failed: {e}")

    # ------------------------------------------------------------------
    # Event subscriptions
    # ------------------------------------------------------------------

    def _subscribe_events(self) -> None:
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler, order=0):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.interactions_extension/{name}",
                        event_name=name,
                        on_event=handler,
                        order=order,
                    )
                )

            # ---- Picking / click routing ----

            def _on_pick_response(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                intent = str(payload.get("intent") or "")
                if intent != "pointClick":
                    return

                try:
                    if self._approach_service:
                        self._approach_service.cancel()
                except Exception:
                    pass

                try:
                    import omni.usd
                    stage = omni.usd.get_context().get_stage()
                except Exception:
                    stage = None
                try:
                    self._maybe_reload_config(now_ms=int(self._now_ms()), stage=stage)
                except Exception:
                    pass

                hit = payload.get("hit") or {}
                if not isinstance(hit, dict):
                    hit = {}
                prim_path = str(
                    hit.get("primPath") or hit.get("collider") or hit.get("colliderPrimPath") or hit.get("bodyPrimPath") or ""
                ).strip()
                by_path = getattr(self, "_click_points_by_path", {}) or {}

                clickable = None
                if prim_path:
                    probe = prim_path
                    while probe:
                        if probe in by_path:
                            clickable = by_path.get(probe)
                            break
                        if probe == "/":
                            break
                        if "/" not in probe.strip("/"):
                            probe = "/"
                        else:
                            probe = probe.rsplit("/", 1)[0] or "/"

                world = None
                try:
                    w = hit.get("world") if isinstance(hit, dict) else None
                    if isinstance(w, dict):
                        world = (float(w.get("x")), float(w.get("y")), float(w.get("z")))
                except Exception:
                    world = None

                if clickable:
                    interactable_id = str(clickable.get("id") or probe or prim_path or "clickable")
                    actions = []
                    try:
                        for b in (clickable.get("behaviors") or []):
                            if isinstance(b, dict) and b.get("type") == "action":
                                actions.extend(list(((b.get("actions") or {}).get("onClick") or [])))
                    except Exception:
                        actions = []

                    is_npc = str(clickable.get("interactionType") or "") == "npc"

                    if is_npc:
                        try:
                            self._marker_service.hide()
                        except Exception:
                            pass
                    else:
                        try:
                            self._marker_service.show()
                        except Exception:
                            pass
                    click_prim = _resolve_prim_path_from_config(clickable.get("position") or {})
                    player_pos = self._get_player_world_pos()

                    if is_npc and click_prim and player_pos:
                        _start_rotation_toward(click_prim, player_pos)

                    approach_cfg = clickable.get("approach")
                    if isinstance(approach_cfg, dict) and click_prim:
                        distance_m = float(approach_cfg.get("distanceMeters", 3.0) or 3.0)
                        target_world = _resolve_prim_position(click_prim)
                        if target_world and self._approach_service:
                            _iid = interactable_id
                            _acts = list(actions)
                            _prim = click_prim if is_npc else None

                            def _on_arrival(iid=_iid, acts=_acts, npc_prim=_prim):
                                if npc_prim:
                                    pp = self._get_player_world_pos()
                                    if pp:
                                        _start_rotation_toward(npc_prim, pp)
                                self._action_handler.execute_onclick(
                                    interactable_id=iid, actions=acts,
                                )

                            if self._approach_service.request(
                                target_pos=target_world,
                                distance_meters=distance_m,
                                on_arrival=_on_arrival,
                            ):
                                return

                    self._action_handler.execute_onclick(interactable_id=interactable_id, actions=actions)
                    return

                try:
                    self._marker_service.show()
                except Exception:
                    pass

                allow_nav = bool(payload.get("allowNavigation", False))
                if world is not None and allow_nav:
                    try:
                        import carb.eventdispatcher as _ed

                        _ed.get_eventdispatcher().dispatch_event(
                            self.NAV_REQUEST_EVENT,
                            {"world": {"x": world[0], "y": world[1], "z": world[2]}},
                        )
                    except Exception:
                        pass

            def _on_interaction_boxes_toggle(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                self._enabled_range = bool(payload.get("enabled", False))

            _observe("younite.pick.response", _on_pick_response)
            _observe("uiInteractionBoxesToggle", _on_interaction_boxes_toggle)

            def _on_markers_hide(_evt):
                try:
                    self._marker_service.hide()
                except Exception:
                    pass

            def _on_markers_show(_evt):
                try:
                    self._marker_service.show()
                except Exception:
                    pass

            _observe("npcMarkers.hide", _on_markers_hide)
            _observe("npcMarkers.show", _on_markers_show)

            # ---- Activate / deactivate on-demand triggers ----

            def _on_activate(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                point_id = str(payload.get("pointId") or payload.get("id") or "")
                if not point_id or not self._spatial_service:
                    return
                if self._spatial_service.activate(point_id):
                    print(f"[interactions] Activated: {point_id}")
                else:
                    print(f"[interactions] Activate failed (not found): {point_id}")

            def _on_deactivate(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                point_id = str(payload.get("pointId") or payload.get("id") or "")
                if not point_id or not self._spatial_service:
                    return
                if self._spatial_service.deactivate(point_id):
                    print(f"[interactions] Deactivated: {point_id}")

            _observe("interactionPointActivate", _on_activate)
            _observe("interactionPointDeactivate", _on_deactivate)

            # ---- Auto-move suppression ----

            def _on_navigation_state(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                if "autoMove" not in payload:
                    return
                entering = bool(payload.get("autoMove"))
                if entering and not self._auto_move_active:
                    self._auto_move_active = True
                    self._clear_interaction_state()
                elif not entering and self._auto_move_active:
                    self._auto_move_active = False

            def _on_auto_move_status(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                if not bool(payload.get("active", False)) and self._auto_move_active:
                    self._auto_move_active = False

            _observe("navigationStateSet", _on_navigation_state)
            _observe("autoMoveStatus", _on_auto_move_status)

            # ---- Navmesh waypoint refinement ----

            def _on_waypoints(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                route_id = str(payload.get("routeId") or payload.get("route_id") or "")
                if not route_id or not self._spatial_service:
                    return
                if not bool(payload.get("success", True)):
                    return

                points = payload.get("points") or []
                if not points:
                    return

                last = points[-1]
                if not isinstance(last, (list, tuple)) or len(last) < 3:
                    return

                new_pos = (float(last[0]), float(last[1]), float(last[2]))
                if self._spatial_service.update_position(route_id, new_pos):
                    print(
                        f"[interactions] {route_id} refined to navmesh endpoint "
                        f"({new_pos[0]:.1f}, {new_pos[1]:.1f}, {new_pos[2]:.1f})"
                    )

            _observe("navmeshRouteWaypoints", _on_waypoints, order=10)

        except Exception as e:
            print(f"[interactions] subscribe failed: {e}")

    # ------------------------------------------------------------------
    # Stage events
    # ------------------------------------------------------------------

    def _subscribe_stage_events(self) -> None:
        try:
            import carb.eventdispatcher

            def _on_stage_event(e):
                try:
                    from omni.usd import StageEventType

                    if int(getattr(e, "type", 0)) == int(StageEventType.OPENED):
                        if self._spatial_service:
                            self._spatial_service.clear_all()
                        self._all_points = []
                        self._projectable_points = []
                        self._click_points_by_path = {}
                        self._npc_registry = {}
                        self._last_nearest_npc_id = ""
                        self._icon_registry = {}
                        self._last_nearest_icon_id = ""
                        self._last_items_count = 0
                        self._cfg_mtime = 0
                        self._cfg_last_check_ms = 0
                        self._last_scene_key = ""
                        print("[interactions] Stage opened - all state cleared, config will reload")
                except Exception:
                    pass

            ed = carb.eventdispatcher.get_eventdispatcher()
            self._stage_sub = ed.observe_event(
                observer_name="younite.interactions_extension/stage_events",
                event_name="omni.usd@stage_event",
                on_event=_on_stage_event,
                order=0,
            )
        except Exception:
            self._stage_sub = None

    # ------------------------------------------------------------------
    # Update loop
    # ------------------------------------------------------------------

    def _start_update_loop(self) -> None:
        try:
            import carb.eventdispatcher
            import omni.kit.app

            ed = carb.eventdispatcher.get_eventdispatcher()
            self._update_sub = ed.observe_event(
                observer_name="younite.interactions_extension/update",
                event_name=omni.kit.app.GLOBAL_EVENT_UPDATE,
                on_event=self._on_update,
                order=0,
            )
        except Exception as e:
            self._update_sub = None
            print(f"[interactions] update loop start failed: {e}")

    @staticmethod
    def _now_ms() -> int:
        try:
            import time

            return int(time.time() * 1000)
        except Exception:
            return 0

    @staticmethod
    def _get_stage_meters_per_unit(stage) -> float:
        try:
            mpu = stage.GetMetadata("metersPerUnit")
            mpu = float(mpu) if mpu is not None else 0.01
            return mpu if mpu > 0 else 0.01
        except Exception:
            return 0.01

    def _get_player_world_pos(self):
        pls = getattr(self, "_player_location_service", None)
        return pls.get_player_world_position() if pls else None

    def _update_nearest_npc(self) -> None:
        registry = getattr(self, "_npc_registry", None)
        if not registry:
            if getattr(self, "_last_nearest_npc_id", ""):
                self._last_nearest_npc_id = ""
                try:
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    dispatch_to_events2(self.NPC_NEAREST_EVENT, {"nearest": None})
                except Exception:
                    pass
            return

        player_pos = self._get_player_world_pos()
        if player_pos is None:
            return

        try:
            import omni.usd
            stage = omni.usd.get_context().get_stage()
        except Exception:
            return
        if not stage:
            return

        meters_per_unit = self._get_stage_meters_per_unit(stage)
        nearest_id = ""
        nearest_dist = float("inf")
        nearest_cfg = None

        for npc_id, entry in registry.items():
            prim_path = entry.get("prim_path")
            if not prim_path:
                continue
            npc_world = _resolve_prim_position(prim_path)
            if npc_world is None:
                continue
            dx = float(npc_world[0]) - float(player_pos[0])
            dy = float(npc_world[1]) - float(player_pos[1])
            dz = float(npc_world[2]) - float(player_pos[2])
            dist_units = (dx * dx + dy * dy + dz * dz) ** 0.5
            dist_m = dist_units * meters_per_unit

            radius_m = entry.get("radius_meters")
            if radius_m is not None and dist_m > float(radius_m):
                continue

            if dist_m < nearest_dist:
                nearest_dist = dist_m
                nearest_id = npc_id
                nearest_cfg = entry.get("npc_config")

        if nearest_id == getattr(self, "_last_nearest_npc_id", ""):
            return

        self._last_nearest_npc_id = nearest_id

        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2
            if nearest_id and nearest_cfg:
                dispatch_to_events2(self.NPC_NEAREST_EVENT, {
                    "nearest": {
                        "id": nearest_id,
                        "npcConfig": dict(nearest_cfg),
                        "distanceMeters": round(nearest_dist, 2),
                    },
                })
            else:
                dispatch_to_events2(self.NPC_NEAREST_EVENT, {"nearest": None})
        except Exception:
            pass

    def _update_nearest_icon(self) -> None:
        registry = getattr(self, "_icon_registry", None)
        if not registry:
            if getattr(self, "_last_nearest_icon_id", ""):
                self._last_nearest_icon_id = ""
                try:
                    from younite.messaging_core_extension.message_utils import dispatch_to_events2
                    dispatch_to_events2(self.ICON_NEAREST_EVENT, {"nearest": None})
                except Exception:
                    pass
            return

        player_pos = self._get_player_world_pos()
        if player_pos is None:
            return

        try:
            import omni.usd
            stage = omni.usd.get_context().get_stage()
        except Exception:
            return
        if not stage:
            return

        meters_per_unit = self._get_stage_meters_per_unit(stage)
        nearest_id = ""
        nearest_dist = float("inf")
        nearest_cfg = None

        for icon_id, entry in registry.items():
            prim_path = entry.get("prim_path")
            if not prim_path:
                continue
            icon_world = _resolve_prim_position(prim_path)
            if icon_world is None:
                continue
            dx = float(icon_world[0]) - float(player_pos[0])
            dy = float(icon_world[1]) - float(player_pos[1])
            dz = float(icon_world[2]) - float(player_pos[2])
            dist_units = (dx * dx + dy * dy + dz * dz) ** 0.5
            dist_m = dist_units * meters_per_unit

            radius_m = entry.get("radius_meters")
            if radius_m is not None and dist_m > float(radius_m):
                continue

            if dist_m < nearest_dist:
                nearest_dist = dist_m
                nearest_id = icon_id
                nearest_cfg = entry.get("icon_config")

        if nearest_id == getattr(self, "_last_nearest_icon_id", ""):
            return

        self._last_nearest_icon_id = nearest_id

        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2
            if nearest_id and nearest_cfg:
                dispatch_to_events2(self.ICON_NEAREST_EVENT, {
                    "nearest": {
                        "id": nearest_id,
                        "iconConfig": dict(nearest_cfg),
                        "distanceMeters": round(nearest_dist, 2),
                    },
                })
            else:
                dispatch_to_events2(self.ICON_NEAREST_EVENT, {"nearest": None})
        except Exception:
            pass

    def _clear_interaction_state(self) -> None:
        """Clear nearest NPC/icon and projectable overlays when auto-move starts."""
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            if self._last_nearest_npc_id:
                self._last_nearest_npc_id = ""
                dispatch_to_events2(self.NPC_NEAREST_EVENT, {"nearest": None})
            if self._last_nearest_icon_id:
                self._last_nearest_icon_id = ""
                dispatch_to_events2(self.ICON_NEAREST_EVENT, {"nearest": None})

            import carb.eventdispatcher
            carb.eventdispatcher.get_eventdispatcher().dispatch_event(
                self.UPDATE_EVENT,
                {"timestampMs": self._now_ms(), "viewport": None, "items": []},
            )
            self._last_items_count = 0
        except Exception:
            pass

    def _on_update(self, _e=None):
        _tick_rotations()

        try:
            if self._marker_service:
                self._marker_service.update()
        except Exception:
            pass

        try:
            if self._approach_service:
                self._approach_service.update()
        except Exception:
            pass

        # Suppress all interaction processing while auto-move is active
        if getattr(self, "_auto_move_active", False):
            return

        # Spatial triggers: every frame, no throttle
        try:
            svc = getattr(self, "_spatial_service", None)
            if svc:
                svc.update()
        except Exception:
            pass

        # Nearest-NPC proximity: dispatches only on change
        try:
            self._update_nearest_npc()
        except Exception:
            pass

        # Nearest-icon proximity: dispatches only on change
        try:
            self._update_nearest_icon()
        except Exception:
            pass

        # Projectable overlays: throttled; skip when no web client is connected
        # to avoid flooding the NVST data channel with failed sends.
        if not getattr(self, "_enabled_range", True):
            return
        try:
            import carb.settings
            if not carb.settings.get_settings().get("/younite/client/connected"):
                return
        except Exception:
            pass

        now_ms = int(self._now_ms())
        try:
            import omni.usd
            import omni.kit.viewport.utility as vp_util
            import carb.eventdispatcher as ed

            usd_context = omni.usd.get_context()
            stage = usd_context.get_stage() if usd_context else None
            viewport = vp_util.get_active_viewport()
            viewport_api = viewport.viewport_api if viewport and hasattr(viewport, "viewport_api") else viewport

            self._maybe_reload_config(now_ms=now_ms, stage=stage)

            points = list(getattr(self, "_projectable_points", []) or [])
            if not points:
                return
            if not stage or not viewport_api:
                return

            if (now_ms - int(self._last_sent_ms)) < int(self._min_interval_ms):
                return
            self._last_sent_ms = now_ms

            meters_per_unit = self._get_stage_meters_per_unit(stage)
            player_pos = self._get_player_world_pos()

            items = []
            for pt in points:
                try:
                    _id = str(pt.get("id") or "").strip()
                    if not _id:
                        continue

                    pos_cfg = pt.get("position") or {}
                    pos_type = str(pos_cfg.get("type") or "xform")

                    world = None
                    prim_path = None
                    if pos_type == "xform":
                        prim_path = _resolve_prim_path_from_config(pos_cfg)
                        if prim_path:
                            world = self._projection.get_anchor_world(stage, prim_path)
                    elif pos_type == "coordinates":
                        coords = pos_cfg.get("coordinates")
                        if isinstance(coords, (list, tuple)) and len(coords) >= 3:
                            world = (float(coords[0]), float(coords[1]), float(coords[2]))
                            prim_path = f"/VirtualInteractions/{_id}"
                    if world is None:
                        continue

                    offset = pos_cfg.get("positionOffset")
                    if isinstance(offset, (list, tuple)) and len(offset) >= 3:
                        world = (
                            world[0] + float(offset[0]),
                            world[1] + float(offset[1]),
                            world[2] + float(offset[2]),
                        )

                    # Range gating (uses prim root position)
                    trigger_cfg = pt.get("trigger") or {}
                    r_meters = trigger_cfg.get("radiusMeters")
                    r_units = trigger_cfg.get("radius")
                    if r_meters is not None and player_pos is not None:
                        dx = float(world[0]) - float(player_pos[0])
                        dy = float(world[1]) - float(player_pos[1])
                        dz = float(world[2]) - float(player_pos[2])
                        dist_units = (dx * dx + dy * dy + dz * dz) ** 0.5
                        dist_m = float(dist_units) * float(meters_per_unit)
                        if dist_m > float(r_meters):
                            continue
                    elif r_units is not None and player_pos is not None:
                        dx = float(world[0]) - float(player_pos[0])
                        dy = float(world[1]) - float(player_pos[1])
                        dz = float(world[2]) - float(player_pos[2])
                        dist_units = (dx * dx + dy * dy + dz * dz) ** 0.5
                        if dist_units > float(r_units):
                            continue

                    # After range gating, adjust anchor to top-of-prim for speechBubble display
                    ui_style = ""
                    for b in (pt.get("behaviors") or []):
                        if isinstance(b, dict) and b.get("type") == "projectable":
                            ui_style = str((b.get("ui") or {}).get("style") or "")
                            break
                    if ui_style == "speechBubble" and prim_path:
                        top = _resolve_prim_top(prim_path)
                        if top is not None:
                            world = top

                    is_npc_pointer = bool(pt.get("_npc_pointer"))
                    if is_npc_pointer and prim_path:
                        top = _resolve_prim_top(prim_path)
                        if top is not None:
                            world = top
                        collider_visible = self._projection.is_collider_visible(
                            prim_path=prim_path, viewport_api=viewport_api, usd_context=usd_context,
                        )
                        if not collider_visible:
                            continue
                        screen, _in_view = self._projection.world_to_screen(
                            world=world, viewport_api=viewport_api, usd_context=usd_context
                        )
                        if screen is None:
                            continue
                    else:
                        screen, in_view = self._projection.world_to_screen(
                            world=world, viewport_api=viewport_api, usd_context=usd_context
                        )
                        if not in_view or screen is None:
                            continue

                    ui = {}
                    for b in (pt.get("behaviors") or []):
                        if isinstance(b, dict) and b.get("type") == "projectable" and isinstance(b.get("ui"), dict):
                            ui = b["ui"]
                            break

                    items.append({
                        "id": _id,
                        "path": prim_path or f"/VirtualInteractions/{_id}",
                        "world": {"x": float(world[0]), "y": float(world[1]), "z": float(world[2])},
                        "screen": {"x": int(screen[0]), "y": int(screen[1])},
                        "inView": True,
                        "ui": dict(ui or {}),
                    })
                except Exception:
                    continue

            # Inject player location marker when FP position is stored
            # (web side filters visibility based on currentCamera)
            try:
                import carb
                _s = carb.settings.get_settings()
                _fp_valid = _s.get("/younite/player/lastFpPosValid")
                if _fp_valid:
                    _fpx = float(_s.get("/younite/player/lastFpPosX") or 0)
                    _fpy = float(_s.get("/younite/player/lastFpPosY") or 0)
                    _fpz = float(_s.get("/younite/player/lastFpPosZ") or 0)
                    _fp_world = (_fpx, _fpy, _fpz)
                    _fp_screen, _fp_in_view = self._projection.world_to_screen(
                        world=_fp_world, viewport_api=viewport_api, usd_context=usd_context
                    )
                    if _fp_screen is not None and _fp_in_view:
                        items.insert(0, {
                            "id": "player_location_marker",
                            "path": "/VirtualInteractions/player_location_marker",
                            "world": {"x": _fpx, "y": _fpy, "z": _fpz},
                            "screen": {"x": int(_fp_screen[0]), "y": int(_fp_screen[1])},
                            "inView": True,
                            "ui": {"style": "userLocation", "title": ""},
                        })
            except Exception:
                pass

            prev_count = int(getattr(self, "_last_items_count", 0) or 0)
            if not items and prev_count == 0:
                return
            self._last_items_count = len(items)

            res = self._projection._get_viewport_resolution(viewport_api)
            payload = {
                "timestampMs": now_ms,
                "viewport": {"width": int(res[0]), "height": int(res[1])} if res else None,
                "items": items,
            }

            ed.get_eventdispatcher().dispatch_event(self.UPDATE_EVENT, payload)
        except Exception:
            return

    # ------------------------------------------------------------------
    # Shutdown
    # ------------------------------------------------------------------

    def on_shutdown(self):
        self._stage_sub = None
        self._subs.clear()
        self._update_sub = None

        try:
            if getattr(self, "_marker_service", None):
                self._marker_service.destroy()
        except Exception:
            pass
        self._marker_service = None

        try:
            if getattr(self, "_approach_service", None):
                self._approach_service.shutdown()
        except Exception:
            pass
        self._approach_service = None

        try:
            if getattr(self, "_spatial_service", None):
                self._spatial_service.clear_all()
        except Exception:
            pass
        self._spatial_service = None

        self._projection = None
        self._action_handler = None
        self._player_location_service = None
        self._settings = None
