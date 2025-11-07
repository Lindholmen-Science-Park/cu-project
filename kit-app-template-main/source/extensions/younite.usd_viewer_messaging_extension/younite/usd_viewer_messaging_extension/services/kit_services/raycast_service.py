import carb
import omni.kit.viewport.utility as vp_util
import omni.kit.raycast.query as rcq
from pxr import Gf


class RaycastService:
    """Service for performing raycasts from screen coordinates.
    
    Handles conversion from NDC (Normalized Device Coordinates) to world-space rays
    and performs raycasting using PhysX (primary) and RTX (fallback).
    
    Can optionally call other services (like MarkerPlacementService) when a hit is found.
    """

    def __init__(self, raycast_interface, marker_placement_service=None):
        """
        Initialize the raycast service.
        
        Args:
            raycast_interface: The RTX raycast interface from omni.kit.raycast.query
            marker_placement_service: Optional MarkerPlacementService for auto-placing markers
        """
        self._raycast_interface = raycast_interface
        self._marker_service = marker_placement_service

    def raycast_from_ndc(self, ndc_x: float, ndc_y: float, create_marker: bool = False):
        """
        Perform raycast from NDC (Normalized Device Coordinates) screen position.
        
        Args:
            ndc_x: X coordinate in NDC space (-1 to 1)
            ndc_y: Y coordinate in NDC space (-1 to 1)
            create_marker: If True and marker service is available, automatically create a marker at hit position
        
        Returns:
            tuple: (world_position, normal) where:
                - world_position: (x, y, z) tuple in world space, or None if no hit
                - normal: (x, y, z) tuple surface normal, or None if not available
        """
        try:
            # Get active viewport
            viewport = vp_util.get_active_viewport()
            if not viewport:
                return (None, None)
            
            # Get viewport API (may be the viewport itself or viewport.viewport_api)
            viewport_api = viewport.viewport_api if hasattr(viewport, 'viewport_api') else viewport
            
            # Convert NDC to world-space ray using viewport's ndc_to_world matrix
            ndc_to_world = viewport_api.ndc_to_world  # Gf.Matrix4d
            
            # Transform near and far points in NDC to world space
            # NDC z=0 is near plane, z=1 is far plane
            p_near = ndc_to_world.Transform(Gf.Vec3d(ndc_x, ndc_y, 0.0))
            p_far = ndc_to_world.Transform(Gf.Vec3d(ndc_x, ndc_y, 1.0))
            
            # Calculate ray direction
            direction = (p_far - p_near)
            direction.Normalize()
            
            # Try PhysX scene query FIRST - works on physics colliders (most reliable)
            physx_hit_position = None
            physx_hit_normal = None
            try:
                import omni.physx
                import carb._carb as _carb_c
                
                # Get PhysX scene query interface
                try:
                    sqi = omni.physx.get_physx_scene_query_interface()
                    if sqi:
                        # Perform raycast using PhysX with carb._carb.Float3
                        origin_f3 = _carb_c.Float3(float(p_near[0]), float(p_near[1]), float(p_near[2]))
                        dir_f3 = _carb_c.Float3(float(direction[0]), float(direction[1]), float(direction[2]))
                        hit_result = sqi.raycast_closest(origin_f3, dir_f3, float(1e6), bool(True))  # bothSides=True
                        
                        if hit_result and hit_result.get("hit", False):
                            # Extract hit position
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
                            
                            # Extract hit normal if available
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
                            
                            if physx_hit_position:
                                carb.log_info(f"[RAYCAST] ✅ PhysX hit at: ({physx_hit_position[0]:.2f}, {physx_hit_position[1]:.2f}, {physx_hit_position[2]:.2f})")
                except (AttributeError, Exception):
                    pass
            except (ImportError, Exception):
                pass
            
            # If PhysX found a hit, return it (most reliable)
            if physx_hit_position:
                # Optionally create marker if requested and service is available
                if create_marker and self._marker_service:
                    self._marker_service.place_marker(physx_hit_position, physx_hit_normal)
                return (physx_hit_position, physx_hit_normal)
            
            # Fallback to RTX raycast if PhysX didn't work
            if not self._raycast_interface:
                return (None, None)
            
            import omni.kit.app as kit_app
            import time
            app = kit_app.get_app()
            
            # Ensure render delegate has processed geometry
            try:
                for i in range(5):
                    app.update()
                time.sleep(0.05)
            except Exception:
                pass
            
            # RTX Raycast - Create and submit ray
            ray = rcq.Ray(
                origin=p_near,
                direction=direction,
                min_t=0.0,
                max_t=1e6
            )
            
            # Perform raycast query
            seq_id = self._raycast_interface.add_raycast_sequence()
            try:
                self._raycast_interface.set_raycast_sequence_array_size(seq_id, 1)
                self._raycast_interface.submit_ray_to_raycast_sequence(seq_id, ray)
                
                # Poll for result - RTX raycast is asynchronous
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
                    
                    # Optionally create marker if requested and service is available
                    if create_marker and self._marker_service:
                        self._marker_service.place_marker(world_pos, normal)
                    
                    return (world_pos, normal)
                else:
                    return (None, None)
            finally:
                try:
                    self._raycast_interface.remove_raycast_sequence(seq_id)
                except Exception:
                    pass
                    
        except Exception as e:
            carb.log_error(f"[RAYCAST] ❌ Error in raycast: {e}")
            return (None, None)

