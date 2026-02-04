import carb
import omni.kit.viewport.utility as vp_util
import omni.kit.raycast.query as rcq
from pxr import Gf


class RaycastService:
    """Service for performing raycasts from screen coordinates."""

    def __init__(self, raycast_interface):
        self._raycast_interface = raycast_interface

    def raycast_from_ndc(self, ndc_x: float, ndc_y: float):
        try:
            viewport = vp_util.get_active_viewport()
            if not viewport:
                return (None, None, {})

            viewport_api = viewport.viewport_api if hasattr(viewport, 'viewport_api') else viewport
            ndc_to_world = viewport_api.ndc_to_world

            p_near = ndc_to_world.Transform(Gf.Vec3d(ndc_x, ndc_y, 0.0))
            p_far = ndc_to_world.Transform(Gf.Vec3d(ndc_x, ndc_y, 1.0))

            direction = (p_far - p_near)
            direction.Normalize()

            # Try RTX first so we hit visible geometry (e.g. Mesh like Cube1) and get prim path.
            # PhysX only hits colliders, so it often returns position but no primPath, and can hit ground "through" a mesh.
            if self._raycast_interface:
                import omni.kit.app as kit_app
                import time
                app = kit_app.get_app()
                try:
                    for _ in range(5):
                        app.update()
                    time.sleep(0.05)
                except Exception:
                    pass
                ray = rcq.Ray(
                    origin=p_near,
                    direction=direction,
                    min_t=0.0,
                    max_t=1e6
                )
                seq_id = self._raycast_interface.add_raycast_sequence()
                try:
                    self._raycast_interface.set_raycast_sequence_array_size(seq_id, 1)
                    self._raycast_interface.submit_ray_to_raycast_sequence(seq_id, ray)
                    max_wait_time = 0.3
                    poll_interval = 0.01
                    start_time = time.time()
                    result = None
                    hit = None
                    while time.time() - start_time < max_wait_time:
                        result, _, hit = self._raycast_interface.get_latest_result_from_raycast_sequence(seq_id)
                        if result == rcq.Result.SUCCESS:
                            break
                        time.sleep(poll_interval)
                    if result == rcq.Result.SUCCESS and hit and hit.valid:
                        hit_position = hit.hit_position
                        hit_normal = hit.normal if hasattr(hit, 'normal') else None
                        world_pos = (hit_position[0], hit_position[1], hit_position[2])
                        normal = (hit_normal[0], hit_normal[1], hit_normal[2]) if hit_normal else None
                        meta = {}
                        try:
                            for attr in ["prim_path", "primPath", "path", "colliderPrimPath", "bodyPrimPath", "rigidBodyPrimPath"]:
                                v = getattr(hit, attr, None)
                                if isinstance(v, str) and v.strip():
                                    meta[attr] = v.strip()
                        except Exception:
                            pass
                        return (world_pos, normal, meta)
                finally:
                    try:
                        self._raycast_interface.remove_raycast_sequence(seq_id)
                    except Exception:
                        pass

            # Fallback: PhysX (hits colliders only; good for navmesh/ground)
            physx_hit_position = None
            physx_hit_normal = None
            physx_meta = {}
            try:
                import omni.physx
                import carb._carb as _carb_c

                sqi = omni.physx.get_physx_scene_query_interface()
                if sqi:
                    origin_f3 = _carb_c.Float3(float(p_near[0]), float(p_near[1]), float(p_near[2]))
                    dir_f3 = _carb_c.Float3(float(direction[0]), float(direction[1]), float(direction[2]))
                    hit_result = sqi.raycast_closest(origin_f3, dir_f3, float(1e6), bool(True))

                    if hit_result and hit_result.get("hit", False):
                        try:
                            if isinstance(hit_result, dict):
                                for k in [
                                    "colliderPrimPath",
                                    "bodyPrimPath",
                                    "primPath",
                                    "path",
                                    "collider_path",
                                    "body_path",
                                    "rigidBodyPrimPath",
                                ]:
                                    v = hit_result.get(k)
                                    if isinstance(v, str) and v.strip():
                                        physx_meta[k] = v.strip()
                        except Exception:
                            pass
                        hit_pos = hit_result.get("position")
                        if hit_pos:
                            try:
                                if isinstance(hit_pos, (list, tuple)) and len(hit_pos) >= 3:
                                    physx_hit_position = (float(hit_pos[0]), float(hit_pos[1]), float(hit_pos[2]))
                                elif hasattr(hit_pos, '__getitem__'):
                                    x = float(hit_pos[0]) if len(hit_pos) > 0 else 0.0
                                    y = float(hit_pos[1]) if len(hit_pos) > 1 else 0.0
                                    z = float(hit_pos[2]) if len(hit_pos) > 2 else 0.0
                                    physx_hit_position = (x, y, z)
                            except (IndexError, TypeError, ValueError):
                                pass
                        hit_norm = hit_result.get("normal")
                        if hit_norm:
                            try:
                                if isinstance(hit_norm, (list, tuple)) and len(hit_norm) >= 3:
                                    physx_hit_normal = (float(hit_norm[0]), float(hit_norm[1]), float(hit_norm[2]))
                                elif hasattr(hit_norm, '__getitem__'):
                                    x = float(hit_norm[0]) if len(hit_norm) > 0 else 0.0
                                    y = float(hit_norm[1]) if len(hit_norm) > 1 else 0.0
                                    z = float(hit_norm[2]) if len(hit_norm) > 2 else 0.0
                                    physx_hit_normal = (x, y, z)
                            except (IndexError, TypeError, ValueError):
                                pass
            except Exception:
                pass

            if physx_hit_position:
                return (physx_hit_position, physx_hit_normal, physx_meta)

            return (None, None, {})

        except Exception:
            return (None, None, {})

