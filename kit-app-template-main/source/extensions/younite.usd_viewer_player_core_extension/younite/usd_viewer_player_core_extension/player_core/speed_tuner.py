from __future__ import annotations

from typing import Any

from younite.usd_viewer_stage_core_extension.services.core_services.world_conventions import PLAYER_CHARACTER_PATH


class MovementSpeedTuner:
    """
    Extracted movement speed tuning from `extension.py`.

    Mutates the provided host object (PlayerCoreExtension) to preserve current behavior.
    """

    def __init__(self, host: Any):
        self._h = host

    def set_movement_speed(self, speed_multiplier: float) -> bool:
        h = self._h
        try:
            h._movement_speed_multiplier = max(0.1, min(10.0, float(speed_multiplier)))
            print(
                f"[SPEED] ✓ Movement speed multiplier set to: {h._movement_speed_multiplier}x (affects WASD only, jump unchanged)"
            )

            character_controller = getattr(h, "_nv_character_controller", None)
            if character_controller and hasattr(character_controller, "setup_controls"):
                try:
                    scaled_speed = 500.0 * float(h._movement_speed_multiplier)
                    character_controller.setup_controls(scaled_speed)
                    print(f"[SPEED] ✓ CharacterController movement speed updated to {scaled_speed} cm/s (jump unaffected)")
                except Exception as e:
                    print(f"[SPEED] ⚠️ Could not update CharacterController speed: {e}")

            try:
                cct = getattr(h, "_nv_cct_interface", None)
                cct_path = getattr(h, "_player_character_path", PLAYER_CHARACTER_PATH)
                if cct is not None:
                    scaled_speed = 500.0 * float(h._movement_speed_multiplier)

                    def _try_call(method_name, *args):
                        alts = [
                            method_name,
                            method_name.replace("_", ""),
                            "".join([p.capitalize() for p in method_name.split("_")]),
                        ]
                        for m in alts:
                            if hasattr(cct, m):
                                try:
                                    getattr(cct, m)(str(cct_path), *args)
                                    return True
                                except Exception:
                                    pass
                        return False

                    if not _try_call("set_move_speed", scaled_speed):
                        if not _try_call("set_walk_speed", scaled_speed):
                            if not _try_call("set_run_speed", scaled_speed):
                                _try_call("set_speed_multiplier", float(h._movement_speed_multiplier))
            except Exception:
                pass

            return True
        except Exception as e:
            print(f"[SPEED] Error setting movement speed: {e}")
            return False

