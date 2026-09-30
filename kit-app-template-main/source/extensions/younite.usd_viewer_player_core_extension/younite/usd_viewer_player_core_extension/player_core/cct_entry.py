"""Preconditions for entering WASD / joystick CCT: running simulation and first-person view."""

from __future__ import annotations

from typing import Any, Callable

_VIEW_TYPE_SETTING = "/younite/camera/viewType"


def ensure_physics_simulation_running() -> None:
    """Timeline + simulation loop (same contract as physicsControlRequest start)."""
    try:
        import omni.timeline

        tl = omni.timeline.get_timeline_interface()
        if tl and not tl.is_playing():
            tl.play()
    except Exception:
        pass
    try:
        import carb.settings

        carb.settings.get_settings().set("/app/runLoops/mainLoop/simulationEnabled", True)
    except Exception:
        pass
    _publish_world_state("physicsState", "enabled")


def current_view_type(host: Any) -> str:
    """Carb setting wins over the host cache (bird-eye transitions write the setting first)."""
    view_type = getattr(host, "_camera_view_type", None) or "firstPerson"
    try:
        import carb.settings

        carb_vt = carb.settings.get_settings().get(_VIEW_TYPE_SETTING)
        if carb_vt:
            view_type = carb_vt
    except Exception:
        pass
    return str(view_type)


def set_first_person_view_type(host: Any) -> None:
    host._camera_view_type = "firstPerson"
    try:
        import carb.settings

        carb.settings.get_settings().set(_VIEW_TYPE_SETTING, "firstPerson")
    except Exception:
        pass


def enter_first_person_from_bird_eye(
    host: Any,
    player_path: str,
    teleport_to_spawn: Callable[[str], None],
) -> None:
    """Dev WASD from bird-eye: enter FP at stored pose or default spawn (no view-transition overlay)."""
    set_first_person_view_type(host)
    try:
        import carb.eventdispatcher

        carb.eventdispatcher.get_eventdispatcher().dispatch_event(
            "younite.camera.viewTypeChanged",
            {"viewType": "firstPerson"},
        )
    except Exception:
        pass
    _activate_first_person_camera(player_path)
    _publish_world_state("cameraViewType", "firstPerson")

    try:
        from younite.usd_viewer_stage_core_extension.services.core_services.feature_commands_service.fp_state import (
            FpStateStore,
        )
        from younite.usd_viewer_stage_core_extension.teleport_registry import get_teleport_service

        stored = FpStateStore(None).read()
        tp = get_teleport_service()
        if stored and stored.get("pos") and tp:
            x, y, z = stored["pos"]
            tp.teleport_to_coordinates(float(x), float(y), float(z))
            FpStateStore(None).restore_rotation(stored)
            print(f"[player_core] WASD CCT: restored FP pose ({float(x):.1f}, {float(y):.1f}, {float(z):.1f})")
            return
    except Exception as e:
        print(f"[player_core] WASD CCT: stored FP restore failed, using spawn: {e}")
    teleport_to_spawn(player_path)


def _activate_first_person_camera(player_path: str) -> None:
    try:
        import omni.kit.viewport.utility as vp_utils
        import omni.usd

        from younite.usd_viewer_stage_core_extension.services.core_services.world_conventions import (
            PLAYER_FIRST_PERSON_CAMERA_NAME,
            player_camera_path,
        )

        cam_path = player_camera_path(player_path=str(player_path), camera_name=PLAYER_FIRST_PERSON_CAMERA_NAME)
        stage = omni.usd.get_context().get_stage()
        cam_prim = stage.GetPrimAtPath(cam_path) if stage else None
        if cam_prim and cam_prim.IsValid():
            vp = vp_utils.get_active_viewport()
            if vp:
                vp.set_active_camera(cam_path)
    except Exception:
        pass


def _publish_world_state(key: str, value: Any) -> None:
    try:
        from younite.usd_viewer_stage_core_extension.services.core_services.world_state_sync_service import (
            get_world_state_sync_service,
        )

        wss = get_world_state_sync_service()
        if wss:
            wss.set(key, value)
    except Exception:
        pass
