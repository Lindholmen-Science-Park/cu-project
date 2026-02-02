from __future__ import annotations

from typing import Any, Dict

from .bird_eye_mover import try_bird_eye_move
from .cct_driver import drive_control_state_inputs, drive_set_move


class CctLocalInputMover:
    """
    Extracted `_drive_cct_move_with_local_input` from `extension.py`.

    Mutates/reads the provided host object (PlayerCoreExtension) to preserve behavior.
    """

    def __init__(self, host: Any):
        self._h = host

    def drive(self, dt: float, movement_state: Dict[str, Any]) -> None:
        """Drive CCT movement using control_state.inputs with set_move fallback."""
        h = self._h
        character_controller = getattr(h, "_nv_character_controller", None)

        # Bird-eye movement (direct USD prim): keep behavior identical
        try:
            view_type = getattr(h, "_camera_view_type", "firstPerson") or "firstPerson"
            if view_type == "firstPerson" and hasattr(h, "_camera_service") and h._camera_service:
                try:
                    view_type = getattr(h._camera_service, "_current_view_type", "firstPerson") or "firstPerson"
                except Exception:
                    view_type = "firstPerson"
            is_bird_eye = view_type == "birdEye"

            if is_bird_eye:
                import omni.usd as _omni_usd

                stage = _omni_usd.get_context().get_stage()
                fallback_yaw = 0.0
                try:
                    mc = getattr(h, "_movement_controller", None)
                    if mc is not None:
                        if hasattr(mc, "get_view_angles"):
                            fallback_yaw = float(mc.get_view_angles()[0])
                        elif hasattr(mc, "_yaw"):
                            # Backward compatibility (older movement controller versions)
                            fallback_yaw = float(getattr(mc, "_yaw", 0.0))
                except Exception:
                    pass

                handled, new_h = try_bird_eye_move(
                    stage=stage,
                    player_path=getattr(h, "_player_character_path", "/PlayerCharacter"),
                    camera_path=getattr(h, "_camera_path", None),
                    movement_state=movement_state,
                    dt=float(dt),
                    speed_multiplier=float(getattr(h, "_movement_speed_multiplier", 1.0)),
                    locked_height=getattr(h, "_bird_eye_locked_height", None),
                    fallback_yaw_deg=float(fallback_yaw),
                )
                h._bird_eye_locked_height = new_h
                if handled:
                    return
        except Exception:
            pass

        # Normal (first-person) movement via CharacterController control_state.inputs with fallback
        if character_controller:
            try:
                if drive_control_state_inputs(character_controller, movement_state):
                    return
            except Exception as e:
                print(f"[MOVEMENT] ⚠️ control_state.inputs failed, falling back to set_move: {e}")

        cct = getattr(h, "_nv_cct_interface", None)
        cct_path = getattr(h, "_player_character_path", "/PlayerCharacter")
        if not cct:
            return

        try:
            # If analog provided, use it directly; otherwise derive from WASD.
            if "forward" in movement_state and "right" in movement_state:
                f = float(movement_state.get("forward", 0.0))
                r = float(movement_state.get("right", 0.0))
            else:
                f = (1.0 if movement_state.get("W", False) else 0.0) + (-1.0 if movement_state.get("S", False) else 0.0)
                r = (1.0 if movement_state.get("D", False) else 0.0) + (-1.0 if movement_state.get("A", False) else 0.0)

            drive_set_move(
                cct=cct,
                cct_path=str(cct_path),
                dt=float(dt),
                forward=float(f),
                right=float(r),
                speed_multiplier=float(getattr(h, "_movement_speed_multiplier", 1.0)),
            )
        except Exception:
            pass

