import omni.ext


def _resolve_prim_at_world_point(stage, world_pos, tolerance=0.1):
    """
    When PhysX/RTX don't return a prim path, resolve the prim at the given world position
    by finding the smallest USD prim whose world bounds contain the point (e.g. Mesh like Cube1).
    """
    if not stage or not world_pos or len(world_pos) < 3:
        return None
    try:
        from pxr import Usd, UsdGeom, Gf

        x, y, z = float(world_pos[0]), float(world_pos[1]), float(world_pos[2])
        cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"])
        candidates = []
        for prim in stage.Traverse():
            if not prim.IsA(UsdGeom.Gprim):
                continue
            try:
                bbox = cache.ComputeWorldBound(prim)
                r = bbox.ComputeAlignedBox() if hasattr(bbox, "ComputeAlignedBox") else bbox.GetRange()
                mn, mx = r.GetMin(), r.GetMax()
                if not (mn[0] - tolerance <= x <= mx[0] + tolerance and mn[1] - tolerance <= y <= mx[1] + tolerance and mn[2] - tolerance <= z <= mx[2] + tolerance):
                    continue
                vol = (mx[0] - mn[0]) * (mx[1] - mn[1]) * (mx[2] - mn[2])
                if vol <= 0:
                    continue
                candidates.append((vol, prim.GetPath().pathString))
            except Exception:
                continue
        if not candidates:
            return None
        candidates.sort(key=lambda t: t[0])
        return candidates[0][1]
    except Exception:
        return None


class PickingExtension(omni.ext.IExt):
    """
    Intent-based picking:
    - listens to `younite.pick.request`
    - emits `younite.pick.response` with requestId+intent and hit info
    - also emits legacy `younite.pick.result` for backward compatibility

    Diagnostics: use print() (carb logs not reliably visible).
    """

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []

        # Init RTX raycast interface (fallback) and our raycast helper
        self._raycast_interface = None
        try:
            import omni.kit.raycast.query as rcq
            self._raycast_interface = rcq.acquire_raycast_query_interface()
            print("[picking] ✓ raycast interface acquired")
        except Exception as e:
            print(f"[picking] ⚠️ raycast interface not available: {e}")

        from .raycast_service import RaycastService
        self._raycast_service = RaycastService(self._raycast_interface)

        # Subscribe to events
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
                        observer_name=f"younite.picking_extension/{name}",
                        event_name=name,
                        on_event=handler,
                        order=0,
                    )
                )

            _observe("younite.pick.request", self._on_pick_request)
        except Exception as e:
            print(f"[picking] subscribe failed: {e}")

    def _on_pick_request(self, event):
        try:
            from younite.messaging_core_extension.message_utils import normalize_event_payload
            payload = normalize_event_payload(getattr(event, "payload", None) or {})
            request_id = str(payload.get("requestId") or "")
            intent = str(payload.get("intent") or "")
            ndc_x = float(payload.get("ndcX", 0.0))
            ndc_y = float(payload.get("ndcY", 0.0))
            if not request_id:
                request_id = "missing_requestId"
            if not intent:
                # Robust default: if marker mode is enabled, treat clicks as marker intent
                try:
                    import carb.settings as carb_settings
                    s = carb_settings.get_settings()
                    if bool(s.get("/younite/markers/enabled")):
                        intent = "marker"
                except Exception:
                    pass
            if not intent:
                intent = "unknown"
            allow_navigation = bool(payload.get("allowNavigation", False))
            self._handle_pick(
                ndc_x, ndc_y,
                request_id=request_id,
                intent=intent,
                allow_navigation=allow_navigation,
            )
        except Exception:
            pass

    def _handle_pick(self, ndc_x: float, ndc_y: float, *, request_id: str, intent: str, allow_navigation: bool = False):
        try:
            res = self._raycast_service.raycast_from_ndc(ndc_x, ndc_y)
            world_pos, normal, meta = (None, None, {})
            try:
                if isinstance(res, (list, tuple)) and len(res) >= 3:
                    world_pos, normal, meta = res[0], res[1], res[2] or {}
                elif isinstance(res, (list, tuple)) and len(res) >= 2:
                    world_pos, normal = res[0], res[1]
                    meta = {}
            except Exception:
                meta = {}

            hit = None
            if world_pos:
                hit = {
                    "world": {"x": float(world_pos[0]), "y": float(world_pos[1]), "z": float(world_pos[2])},
                }
                if normal:
                    hit["normal"] = {"x": float(normal[0]), "y": float(normal[1]), "z": float(normal[2])}
                # Best-effort: include hit prim identity if available
                try:
                    if isinstance(meta, dict):
                        prim_path = (
                            meta.get("primPath")
                            or meta.get("prim_path")
                            or meta.get("path")
                            or meta.get("colliderPrimPath")
                            or meta.get("bodyPrimPath")
                            or meta.get("rigidBodyPrimPath")
                        )
                        if isinstance(prim_path, str) and prim_path.strip():
                            hit["primPath"] = prim_path.strip()
                            # convenience: prim name
                            try:
                                hit["primName"] = prim_path.strip().rstrip("/").rsplit("/", 1)[-1]
                            except Exception:
                                pass
                        # Preserve raw meta too (debug-friendly)
                        hit["meta"] = dict(meta or {})
                except Exception:
                    pass

                # Fallback: PhysX often returns hit position but no prim path (e.g. plain Mesh like Cube1).
                # Resolve prim at world position using USD bounds.
                if hit and not hit.get("primPath") and world_pos:
                    try:
                        import omni.usd

                        usd_ctx = omni.usd.get_context()
                        stage = usd_ctx.get_stage() if usd_ctx else None
                        if stage:
                            resolved = _resolve_prim_at_world_point(stage, world_pos)
                            if isinstance(resolved, str) and resolved.strip():
                                hit["primPath"] = resolved.strip()
                                try:
                                    hit["primName"] = resolved.strip().rstrip("/").rsplit("/", 1)[-1]
                                except Exception:
                                    pass
                                if "meta" not in hit:
                                    hit["meta"] = {}
                                hit["meta"]["resolvedFromBounds"] = True
                    except Exception:
                        pass

            # Emit new contract (allowNavigation so interactions extension can decide whether to trigger navigation)
            try:
                import carb.eventdispatcher as _ed
                payload = {
                    "requestId": request_id,
                    "intent": intent,
                    "hit": hit,
                    "allowNavigation": allow_navigation,
                }
                _ed.get_eventdispatcher().dispatch_event("younite.pick.response", payload)
                _ed.get_eventdispatcher().dispatch_event("younite.pick.result", payload)
                # Log every hit (name + coordinate) for debugging any extension
                if hit and world_pos:
                    name = hit.get("primName") or hit.get("primPath") or "world"
                    try:
                        print(f"[picking] hit: {name} at ({world_pos[0]:.1f}, {world_pos[1]:.1f}, {world_pos[2]:.1f})")
                    except Exception:
                        pass
            except Exception as ex:
                print(f"[picking] dispatch error: {ex}")

        except Exception as e:
            print(f"[picking] pick handle error: {e}")

    def on_shutdown(self):
        for sub in getattr(self, "_subs", []) or []:
            try:
                sub.unsubscribe()
            except Exception:
                pass
        self._subs = []

