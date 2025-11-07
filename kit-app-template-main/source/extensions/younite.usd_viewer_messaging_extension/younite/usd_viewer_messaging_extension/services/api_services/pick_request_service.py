import carb
import carb.eventdispatcher
from typing import Optional


class PickRequestService:
    """Service for handling pick requests from the web viewer.
    
    Processes pick requests (screen coordinates), performs raycasts,
    optionally creates markers, and sends results back to the web viewer.
    """

    def __init__(self, raycast_service, marker_placement_service=None):
        """
        Initialize the pick request service.
        
        Args:
            raycast_service: RaycastService instance for performing raycasts
            marker_placement_service: Optional MarkerPlacementService for auto-placing markers
        """
        self._raycast_service = raycast_service
        self._marker_service = marker_placement_service
        self._marker_placement_enabled = False  # Default to disabled

    def handle_pick_request(self, payload: dict):
        """
        Handle coordinate picking request from web viewer.
        
        Args:
            payload: Dictionary containing 'ndcX' and 'ndcY' coordinates
        """
        try:
            # Extract NDC coordinates from payload
            ndc_x = float(payload.get('ndcX', 0.0))
            ndc_y = float(payload.get('ndcY', 0.0))
            
            carb.log_info(f"[PICK] 📍 Received pick request: NDC ({ndc_x:.3f}, {ndc_y:.3f})")
            
            # Use raycast service to perform raycast and optionally create marker
            if self._raycast_service:
                # Only create marker if marker placement is enabled
                world_pos, normal = self._raycast_service.raycast_from_ndc(ndc_x, ndc_y, create_marker=self._marker_placement_enabled)
                
                if world_pos:
                    # Send result back to web viewer
                    self._send_pick_result(world_pos)
                else:
                    # No hit found
                    self._send_pick_result(None)
            else:
                carb.log_error("[PICK] ❌ Raycast service not available")
                self._send_pick_result(None)
                    
        except Exception as e:
            carb.log_error(f"[PICK] ❌ Error handling pick request: {e}")
            import traceback
            traceback.print_exc()
            self._send_pick_result(None)

    def _send_pick_result(self, world_pos: Optional[tuple]):
        """
        Send pick result back to web viewer via Events 2.0.
        
        Args:
            world_pos: Tuple of (x, y, z) world coordinates, or None if no hit
        """
        try:
            ed = carb.eventdispatcher.get_eventdispatcher()
            
            if world_pos:
                payload = {
                    "world": {
                        "x": world_pos[0],
                        "y": world_pos[1],
                        "z": world_pos[2]
                    }
                }
            else:
                payload = {"world": None}
            
            # Dispatch via Events 2.0 (will be forwarded to WebRTC by outbound bridge)
            ed.dispatch_event("pickResult", payload=payload)
            carb.log_info(f"[PICK] 📤 Sent pick result: {payload}")
            
        except Exception as e:
            carb.log_error(f"[PICK] ❌ Error sending pick result: {e}")
            import traceback
            traceback.print_exc()

    def set_marker_placement_enabled(self, enabled: bool):
        """
        Enable or disable marker placement when picking.
        
        Args:
            enabled: True to enable marker placement, False to disable
        """
        self._marker_placement_enabled = bool(enabled)
        status = "enabled" if self._marker_placement_enabled else "disabled"
        carb.log_info(f"[PICK] Marker placement {status}")

    def is_marker_placement_enabled(self) -> bool:
        """
        Get the current marker placement enabled state.
        
        Returns:
            True if marker placement is enabled, False otherwise
        """
        return self._marker_placement_enabled

