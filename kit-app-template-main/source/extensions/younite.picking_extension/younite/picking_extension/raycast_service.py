import carb
import omni.kit.viewport.utility as vp_util
import omni.kit.raycast.query as rcq
from pxr import Gf


# Skip the player capsule and continue a short step if the origin sits inside
# a collider (stairs / walls). Stage units are metres.
_PLAYER_PATH_SUBSTR = "/World/PlayerCharacter"
_EMBEDDED_HIT_M = 0.05
_CONTINUE_ALONG_RAY_M = 0.15
# Leftover 1e6 was ~10 km on the cm stage; on metres it is 1000 km.
_PHYSX_RAY_MAX_M = 2000.0


class RaycastService:
    """Viewport raycast service with sync (PhysX) and async (PhysX + RTX) modes."""

    def __init__(self, raycast_interface):
        self._raycast_interface = raycast_interface

    # ── ray construction ─────────────────────────────────────────────

    def _get_ray_from_ndc(self, ndc_x: float, ndc_y: float):
        """Ray from the active camera position through the clicked pixel.

        Origin is the camera prim (eye), not the near clip plane. A metre-stage
        near plane of 0.1 m along the look vector skips stair treads and can
        start the ray on the far side of a nearby wall.
        """
        viewport = vp_util.get_active_viewport()
        if not viewport:
            return None, None

        viewport_api = viewport.viewport_api if hasattr(viewport, "viewport_api") else viewport
        ndc_to_world = viewport_api.ndc_to_world
        p_far = ndc_to_world.Transform(Gf.Vec3d(ndc_x, ndc_y, 1.0))

        origin = self._camera_world_position(viewport, viewport_api)
        if origin is None:
            origin = ndc_to_world.Transform(Gf.Vec3d(ndc_x, ndc_y, 0.0))

        direction = p_far - origin
        if direction.GetLength() < 1e-8:
            return None, None
        direction.Normalize()
        return origin, direction

    @staticmethod
    def _camera_world_position(viewport, viewport_api):
        """World translation of the viewport camera prim (eye / bird-eye)."""
        try:
            import omni.usd
            from pxr import Usd, UsdGeom
        except Exception:
            return None

        cam_path = getattr(viewport_api, "camera_path", None) or getattr(
            viewport, "camera_path", None
        )
        if not cam_path:
            getter = getattr(viewport, "get_active_camera", None)
            if callable(getter):
                try:
                    cam_path = getter()
                except Exception:
                    cam_path = None
        if not cam_path:
            return None

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return None
        prim = stage.GetPrimAtPath(str(cam_path))
        if not prim or not prim.IsValid():
            return None
        xf = UsdGeom.Xformable(prim)
        if not xf:
            return None
        mat = xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
        t = mat.ExtractTranslation()
        return Gf.Vec3d(float(t[0]), float(t[1]), float(t[2]))

    # ── public API ───────────────────────────────────────────────────

    def raycast_from_ndc(self, ndc_x: float, ndc_y: float):
        """
        Synchronous raycast (PhysX only — instant, no frame pump).
        Returns (world_pos, normal, meta) or (None, None, {}).
        """
        try:
            origin, direction = self._get_ray_from_ndc(ndc_x, ndc_y)
            if origin is None:
                return (None, None, {})

            result = self._physx_raycast(origin, direction)
            if result[0] is not None:
                return result

            return (None, None, {})
        except Exception:
            return (None, None, {})

    async def raycast_from_ndc_async(self, ndc_x: float, ndc_y: float):
        """
        Non-blocking raycast: PhysX first (instant), RTX if PhysX misses
        (awaits natural frame ticks — never blocks the main thread).
        Returns (world_pos, normal, meta) or (None, None, {}).
        """
        try:
            origin, direction = self._get_ray_from_ndc(ndc_x, ndc_y)
            if origin is None:
                return (None, None, {})

            result = self._physx_raycast(origin, direction)
            if result[0] is not None:
                return result

            if self._raycast_interface:
                result = await self._rtx_raycast_async(origin, direction)
                if result[0] is not None:
                    return result

            return (None, None, {})
        except Exception:
            return (None, None, {})

    # ── PhysX (synchronous) ──────────────────────────────────────────

    def _physx_raycast(self, origin, direction):
        """Synchronous PhysX scene-query raycast (fast, no frame pump)."""
        try:
            import omni.physx
            import carb._carb as _carb_c

            sqi = omni.physx.get_physx_scene_query_interface()
            if not sqi:
                return (None, None, {})

            ox, oy, oz = float(origin[0]), float(origin[1]), float(origin[2])
            dx, dy, dz = float(direction[0]), float(direction[1]), float(direction[2])
            cur = (ox, oy, oz)

            for _ in range(3):
                origin_f3 = _carb_c.Float3(cur[0], cur[1], cur[2])
                dir_f3 = _carb_c.Float3(dx, dy, dz)
                hit_result = sqi.raycast_closest(origin_f3, dir_f3, _PHYSX_RAY_MAX_M, True)
                parsed = self._parse_physx_hit(hit_result)
                if parsed[0] is None:
                    return (None, None, {})
                world_pos, normal, meta = parsed
                meta["rayOrigin"] = (ox, oy, oz)
                if self._should_continue_past_hit(cur, world_pos, meta):
                    cur = (
                        world_pos[0] + dx * _CONTINUE_ALONG_RAY_M,
                        world_pos[1] + dy * _CONTINUE_ALONG_RAY_M,
                        world_pos[2] + dz * _CONTINUE_ALONG_RAY_M,
                    )
                    continue
                return parsed

            return (None, None, {})
        except Exception:
            return (None, None, {})

    @staticmethod
    def _should_continue_past_hit(origin, world_pos, meta) -> bool:
        if RaycastService._hit_is_player(meta):
            return True
        try:
            dx = float(world_pos[0]) - float(origin[0])
            dy = float(world_pos[1]) - float(origin[1])
            dz = float(world_pos[2]) - float(origin[2])
            return (dx * dx + dy * dy + dz * dz) ** 0.5 < _EMBEDDED_HIT_M
        except Exception:
            return False

    @staticmethod
    def _hit_is_player(meta: dict) -> bool:
        if not isinstance(meta, dict):
            return False
        for v in meta.values():
            if isinstance(v, str) and _PLAYER_PATH_SUBSTR in v:
                return True
        return False

    def _parse_physx_hit(self, hit_result):
        if not hit_result or not hit_result.get("hit", False):
            return (None, None, {})

        meta = {}
        if isinstance(hit_result, dict):
            for k in (
                "collision",
                "collider", "rigidBody",
                "colliderPrimPath", "bodyPrimPath", "primPath", "path",
                "collider_path", "body_path", "rigidBodyPrimPath",
            ):
                v = hit_result.get(k)
                if isinstance(v, str) and v.strip():
                    meta[k] = v.strip()

        world_pos = self._extract_vec3(hit_result.get("position"))
        normal = self._extract_vec3(hit_result.get("normal"))
        return (world_pos, normal, meta)

    # ── RTX (async — non-blocking) ───────────────────────────────────

    async def _rtx_raycast_async(self, origin, direction):
        """Non-blocking RTX raycast — awaits natural frame ticks instead of
        pumping app.update() or sleeping."""
        try:
            import omni.kit.app
            app = omni.kit.app.get_app()

            ray = rcq.Ray(origin=origin, direction=direction, min_t=0.0, max_t=_PHYSX_RAY_MAX_M)
            seq_id = self._raycast_interface.add_raycast_sequence()
            try:
                self._raycast_interface.set_raycast_sequence_array_size(seq_id, 1)
                self._raycast_interface.submit_ray_to_raycast_sequence(seq_id, ray)

                for _ in range(3):
                    await app.next_update_async()
                    result, _, hit = (
                        self._raycast_interface.get_latest_result_from_raycast_sequence(seq_id)
                    )
                    if result == rcq.Result.SUCCESS and hit and hit.valid:
                        world_pos = (hit.hit_position[0], hit.hit_position[1], hit.hit_position[2])
                        normal = None
                        if hasattr(hit, "normal") and hit.normal:
                            normal = (hit.normal[0], hit.normal[1], hit.normal[2])
                        meta = {
                            "rayOrigin": (
                                float(origin[0]),
                                float(origin[1]),
                                float(origin[2]),
                            )
                        }
                        for attr in (
                            "prim_path", "primPath", "path",
                            "colliderPrimPath", "bodyPrimPath", "rigidBodyPrimPath",
                        ):
                            v = getattr(hit, attr, None)
                            if isinstance(v, str) and v.strip():
                                meta[attr] = v.strip()
                        return (world_pos, normal, meta)
            finally:
                try:
                    self._raycast_interface.remove_raycast_sequence(seq_id)
                except Exception:
                    pass

            return (None, None, {})
        except Exception:
            return (None, None, {})

    # ── helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _extract_vec3(val):
        """Extract a (x, y, z) tuple from various vector-like objects."""
        if val is None:
            return None
        try:
            if hasattr(val, "__getitem__") and hasattr(val, "__len__") and len(val) >= 3:
                return (float(val[0]), float(val[1]), float(val[2]))
        except (IndexError, TypeError, ValueError):
            pass
        return None
