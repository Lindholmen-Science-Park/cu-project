from __future__ import annotations

import omni.ext


class UiInteractionBoxesExtension(omni.ext.IExt):
    """
    Publishes screen-space coordinates for `iBox_*` prim anchors to the web UI.

    Contract:
    - Incoming toggle: `uiInteractionBoxesToggle` payload { enabled: bool }
    - Outgoing updates: `uiInteractionBoxesUpdate` payload:
        {
          "timestampMs": number,
          "viewport": { "width": number, "height": number } | null,
          "items": [
              {
                "id": "iBox_123",
                "path": "/World/.../iBox_123",
                "world": { "x": number, "y": number, "z": number },
                "screen": { "x": number, "y": number } | null,
                "inView": bool
              }, ...
          ]
        }
    """

    TOGGLE_EVENT = "uiInteractionBoxesToggle"
    UPDATE_EVENT = "uiInteractionBoxesUpdate"

    def _get_data_file_path(self) -> str:
        # Optional override from settings; else default: JSON next to this module
        try:
            if self._settings:
                p = str(self._settings.get("/exts/younite.ui_interaction_boxes_extension/data_file") or "").strip()
                if p:
                    return p
        except Exception:
            pass
        try:
            from pathlib import Path
            return str(Path(__file__).resolve().with_name("interaction_boxes_mock.json"))
        except Exception:
            return ""

    def _get_data_file_path_existing(self) -> str:
        """
        Return an existing JSON file path if any. Prefer settings override, then module-local file.
        When running from _build, also consider source tree copy (younite/.../interaction_boxes_mock.json).
        """
        candidates = []
        try:
            from pathlib import Path
            p0 = Path(self._get_data_file_path()).expanduser()
            if p0:
                candidates.append(p0)
            candidates.append(Path(__file__).resolve().with_name("interaction_boxes_mock.json"))
            # Dev fallback: when running from _build, source copy is next to the module
            here = Path(__file__).resolve()
            parts = list(here.parts)
            for i, part in enumerate(parts):
                if part.lower() == "_build" and i > 0:
                    kit_root = Path(*parts[:i])
                    candidates.append(
                        kit_root
                        / "source"
                        / "extensions"
                        / "younite.ui_interaction_boxes_extension"
                        / "younite"
                        / "ui_interaction_boxes_extension"
                        / "interaction_boxes_mock.json"
                    )
                    break
        except Exception:
            pass

        # Pick newest existing candidate by mtime
        newest_path = None
        newest_mtime = None
        try:
            for p in candidates:
                try:
                    if not p or not p.exists():
                        continue
                    mt = p.stat().st_mtime
                    if newest_mtime is None or mt > newest_mtime:
                        newest_mtime = mt
                        newest_path = p
                except Exception:
                    continue
        except Exception:
            newest_path = None

        if newest_path is not None:
            return str(newest_path)

        # Last resort: return computed default (may not exist)
        try:
            return str(self._get_data_file_path() or "")
        except Exception:
            return ""

    def _maybe_reload_data(self, now_ms: int) -> None:
        # Cheap periodic reload (dev-friendly). No reload when disabled.
        try:
            if not getattr(self, "_enabled", True):
                return
        except Exception:
            pass

        try:
            last_check = int(getattr(self, "_data_last_check_ms", 0) or 0)
            if (now_ms - last_check) < 1000:
                return
            self._data_last_check_ms = int(now_ms)
        except Exception:
            self._data_last_check_ms = int(now_ms)

        path = self._get_data_file_path_existing()
        if not path:
            return
        try:
            import os

            mtime = int(os.path.getmtime(path))
            if int(getattr(self, "_data_mtime", 0) or 0) == mtime:
                return
            self._data_mtime = mtime
        except Exception:
            # File missing/unreadable; warn once per run
            try:
                if not bool(getattr(self, "_data_warned_missing", False)):
                    self._data_warned_missing = True
                    print(f"[ui_interaction_boxes] ⚠️ JSON not found/unreadable: {path}")
            except Exception:
                pass
            return

        try:
            import json

            with open(path, "r", encoding="utf-8") as f:
                raw = json.load(f) or {}
            boxes = raw.get("boxes") if isinstance(raw, dict) else None
            if not isinstance(boxes, list):
                return
            by_id = {}
            for b in boxes:
                if not isinstance(b, dict):
                    continue
                _id = str(b.get("id") or "").strip()
                if not _id:
                    continue
                by_id[_id] = b
            self._boxes_by_id = by_id
            try:
                print(f"[ui_interaction_boxes] loaded {len(by_id)} boxes from {path}")
            except Exception:
                pass
        except Exception:
            # keep silent (avoid spam) if JSON malformed
            return

    def _get_box_cfg(self, box_id: str) -> dict:
        try:
            return dict((getattr(self, "_boxes_by_id", {}) or {}).get(str(box_id), {}) or {})
        except Exception:
            return {}

    def _get_box_world_units_from_cfg(self, cfg: dict, *, meters_per_unit: float) -> Optional[Tuple[float, float, float]]:
        """
        Return world position in *stage units* from a box cfg if USD coordinates are provided.

        Supported keys (preferred first):
        - `usdWorldCoordinates`: [x, y, z] in USD stage units (e.g. cm if metersPerUnit=0.01)
        - `worldCoordinates`: legacy alias for the same thing (USD stage units)

        NOTE: This is intentionally *not* meters; range gating uses metersPerUnit separately.
        """
        try:
            if not isinstance(cfg, dict):
                return None
            wc = cfg.get("usdWorldCoordinates", None)
            if not (isinstance(wc, (list, tuple)) and len(wc) >= 3):
                wc = cfg.get("worldCoordinates", None)
            if isinstance(wc, (list, tuple)) and len(wc) >= 3:
                return (float(wc[0]), float(wc[1]), float(wc[2]))
        except Exception:
            return None
        return None

    def _ui_for_box(self, box_id: str, cfg: dict) -> Optional[dict]:
        """
        UI payload MUST come from backend JSON.
        If JSON has no entry (or no `ui`), the box is not shown.
        """
        try:
            if not isinstance(cfg, dict):
                return None
            ui = cfg.get("ui")
            if not isinstance(ui, dict):
                return None
            out = dict(ui or {})
            # Allow rangeMeters at top-level; UI may omit it.
            if cfg.get("rangeMeters") is not None:
                out["rangeMeters"] = float(cfg.get("rangeMeters"))
            return out
        except Exception:
            return None

    @staticmethod
    def _get_player_world_pos(stage) -> Optional[Tuple[float, float, float]]:
        """Best-effort player world position at canonical path."""
        try:
            from pxr import Usd, UsdGeom
        except Exception:
            return None
        try:
            prim = stage.GetPrimAtPath("/World/PlayerCharacter")
            if not (prim and prim.IsValid()):
                return None
            cache = UsdGeom.XformCache(Usd.TimeCode.Default())
            m = cache.GetLocalToWorldTransform(prim)
            if hasattr(m, "ExtractTranslation"):
                t = m.ExtractTranslation()
                return (float(t[0]), float(t[1]), float(t[2]))
            return (float(m[3][0]), float(m[3][1]), float(m[3][2]))
        except Exception:
            return None

    @staticmethod
    def _get_stage_meters_per_unit(stage) -> float:
        try:
            mpu = stage.GetMetadata("metersPerUnit")
            mpu = float(mpu) if mpu is not None else 0.01
            return mpu if mpu > 0 else 0.01
        except Exception:
            return 0.01

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._update_sub = None
        self._enabled = True
        self._min_interval_ms = 100
        self._last_sent_ms = 0
        self._boxes_by_id = {}
        self._data_mtime = 0
        self._data_last_check_ms = 0
        self._data_warned_missing = False
        self._last_empty_payload_ms = 0

        # Settings
        self._settings = None
        try:
            import carb.settings as carb_settings

            self._settings = carb_settings.get_settings()
            prefix = self._settings.get("/exts/younite.ui_interaction_boxes_extension/ibox_name_prefix")
            enabled = self._settings.get("/exts/younite.ui_interaction_boxes_extension/enabled")
            interval = self._settings.get("/exts/younite.ui_interaction_boxes_extension/update_interval_ms")
        except Exception:
            prefix = None
            enabled = None
            interval = None

        from .interaction_boxes_service import InteractionBoxesService, now_ms
        from younite.messaging_core_extension.message_utils import register_outbound_events, normalize_event_payload

        self._now_ms = now_ms
        self._service = InteractionBoxesService(name_prefix=str(prefix or "iBox_"))
        self._enabled = bool(True if enabled is None else enabled)
        try:
            self._min_interval_ms = max(16, int(interval or 100))
        except Exception:
            self._min_interval_ms = 100
        try:
            print(
                f"[ui_interaction_boxes] started (prefix='{self._service.get_name_prefix()}', "
                f"enabled={self._enabled}, intervalMs={self._min_interval_ms})"
            )
        except Exception:
            pass

        # Make sure the update event is forwarded to the web client (best-effort).
        try:
            register_outbound_events([self.UPDATE_EVENT])
        except Exception:
            pass

        # Subscribe to toggle events from UI.
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            import carb

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(name, handler):
                try:
                    kit_app.register_event_alias(carb.events.type_from_string(name), name)
                except Exception:
                    pass
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.ui_interaction_boxes_extension/{name}",
                        event_name=name,
                        on_event=handler,
                        order=0,
                    )
                )

            def _on_toggle(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                enabled_val = bool(payload.get("enabled", True))
                self._enabled = enabled_val
                print(f"[ui_interaction_boxes] {'enabled' if self._enabled else 'disabled'}")
                # Force data reload when enabling, so coordinate-only boxes appear immediately
                if self._enabled:
                    try:
                        self._data_mtime = 0
                        self._data_last_check_ms = 0
                    except Exception:
                        pass

            _observe(self.TOGGLE_EVENT, _on_toggle)
        except Exception as e:
            print(f"[ui_interaction_boxes] subscribe failed: {e}")

        # Start per-frame publisher.
        self._start_update_loop()

    def _start_update_loop(self) -> None:
        try:
            import omni.kit.app as kit_app

            app = kit_app.get_app()
            self._update_sub = app.get_update_event_stream().create_subscription_to_pop(
                self._on_update,
                name="UiInteractionBoxesUpdate",
            )
        except Exception as e:
            self._update_sub = None
            print(f"[ui_interaction_boxes] update loop start failed: {e}")

    def _on_update(self, _e=None):
        if not getattr(self, "_enabled", True):
            return

        now_ms = int(self._now_ms())
        self._maybe_reload_data(now_ms)
        if (now_ms - int(self._last_sent_ms)) < int(self._min_interval_ms):
            return
        self._last_sent_ms = now_ms

        try:
            import omni.usd
            import omni.kit.viewport.utility as vp_util
            import carb.eventdispatcher as ed

            usd_context = omni.usd.get_context()
            stage = None
            try:
                stage = usd_context.get_stage()
            except Exception:
                stage = None
            viewport = vp_util.get_active_viewport()
            viewport_api = viewport.viewport_api if viewport and hasattr(viewport, "viewport_api") else viewport

            player_pos = None
            meters_per_unit = 0.01
            if stage:
                meters_per_unit = self._get_stage_meters_per_unit(stage)
                player_pos = self._get_player_world_pos(stage)

            # Range gating is done in backend to avoid frontend work and reduce bandwidth.
            def _should_include(name: str, world: tuple) -> bool:
                try:
                    cfg = self._get_box_cfg(name)
                    ui = self._ui_for_box(name, cfg)
                    if ui is None:
                        # No JSON definition => do not show this prim anchor at all.
                        return False
                    r = ui.get("rangeMeters", None)
                    if r is None:
                        return True
                    if player_pos is None:
                        return True  # can't gate without player pos
                    dx = float(world[0]) - float(player_pos[0])
                    dy = float(world[1]) - float(player_pos[1])
                    dz = float(world[2]) - float(player_pos[2])
                    dist_units = (dx * dx + dy * dy + dz * dz) ** 0.5
                    dist_m = dist_units * float(meters_per_unit)
                    return dist_m <= float(r)
                except Exception:
                    return True

            items, res = self._service.project_all(
                usd_context=usd_context,
                viewport_api=viewport_api,
                now_ms=now_ms,
                should_include_world=_should_include,
            )

            # Reduce spam: if nothing is visible *and* we can't even determine viewport size, slow down.
            if not res and items:
                try:
                    # if all have no screen and not in_view, it's usually projection/viewport issue
                    if all((not it.in_view) and (it.screen is None) for it in items):
                        self._last_sent_ms = now_ms - int(self._min_interval_ms) + 800  # ~1s effective rate
                except Exception:
                    pass

            payload = {
                "timestampMs": now_ms,
                "viewport": {"width": int(res[0]), "height": int(res[1])} if res else None,
                "items": [],
            }
            out_items = []
            for it in items:
                # Only send boxes that are in front of camera and have valid screen position
                if not it.in_view or it.screen is None:
                    continue
                cfg = self._get_box_cfg(it.name)
                ui = self._ui_for_box(it.name, cfg)
                if ui is None:
                    continue
                # Attach useful debug info for range-gated UIs (safe to ignore in frontend)
                try:
                    if stage and player_pos is not None:
                        dx = float(it.world[0]) - float(player_pos[0])
                        dy = float(it.world[1]) - float(player_pos[1])
                        dz = float(it.world[2]) - float(player_pos[2])
                        dist_units = (dx * dx + dy * dy + dz * dz) ** 0.5
                        ui["distanceMeters"] = float(dist_units) * float(meters_per_unit)
                except Exception:
                    pass

                out_items.append(
                    {
                        "id": it.name,
                        "path": it.prim_path,
                        "world": {"x": it.world[0], "y": it.world[1], "z": it.world[2]},
                        "screen": {"x": int(it.screen[0]), "y": int(it.screen[1])},
                        "inView": True,
                        "ui": ui,
                    }
                )

            # Add coordinate-only boxes from JSON (no USD prim required).
            # Contract: if `usdWorldCoordinates` / `worldCoordinates` exists -> use it; else we will rely on USD prim (if any).
            try:
                if isinstance(getattr(self, "_boxes_by_id", None), dict):
                    for box_id, cfg in (self._boxes_by_id or {}).items():
                        if str(box_id).startswith("__"):
                            continue
                        world_units = self._get_box_world_units_from_cfg(cfg, meters_per_unit=meters_per_unit)
                        if world_units is None:
                            continue
                        ui = self._ui_for_box(box_id, cfg)
                        if ui is None:
                            continue
                        r = ui.get("rangeMeters", None)
                        if r is not None and player_pos is not None:
                            dx = float(world_units[0]) - float(player_pos[0])
                            dy = float(world_units[1]) - float(player_pos[1])
                            dz = float(world_units[2]) - float(player_pos[2])
                            dist_units = (dx * dx + dy * dy + dz * dz) ** 0.5
                            dist_m = float(dist_units) * float(meters_per_unit)
                            if dist_m > float(r):
                                continue
                            ui["distanceMeters"] = float(dist_m)

                        screen, in_view = self._service.project_world_point(
                            usd_context=usd_context, viewport_api=viewport_api, world=world_units
                        )
                        if not in_view or screen is None:
                            continue
                        out_items.append(
                            {
                                "id": str(box_id),
                                "path": f"/VirtualIBoxes/{box_id}",
                                "world": {"x": float(world_units[0]), "y": float(world_units[1]), "z": float(world_units[2])},
                                "screen": {"x": int(screen[0]), "y": int(screen[1])},
                                "inView": True,
                                "ui": ui,
                            }
                        )
            except Exception:
                pass
            payload["items"] = out_items

            # Avoid spamming the client with empty payloads; still send occasionally to clear overlays.
            if not out_items:
                if (now_ms - int(getattr(self, "_last_empty_payload_ms", 0) or 0)) < 1000:
                    return
                self._last_empty_payload_ms = now_ms

            ed.get_eventdispatcher().dispatch_event(self.UPDATE_EVENT, payload)
        except Exception:
            # keep it silent to avoid console spam
            return

    def on_shutdown(self):
        for sub in getattr(self, "_subs", []) or []:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subs = []

        try:
            if getattr(self, "_update_sub", None):
                self._update_sub.unsubscribe()
        except Exception:
            pass
        self._update_sub = None

        self._service = None
        self._settings = None

