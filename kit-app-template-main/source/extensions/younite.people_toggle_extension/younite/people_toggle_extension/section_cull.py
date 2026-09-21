"""Hide section PointInstancers that miss the camera.

RTX keeps every live PointInstancer in the TLAS. On seating / pitch every
stand stays up. In corridor / foyer / plaza only stands in the camera
frustum stay up (payload orchestrator, not ``invisibleIds``).

Crowd sections follow Display crowd. Chair sections always cull.

In-bowl uses ``arena_rings.player_zone`` (XZ + Y). Seat meshes overhang
the concourse — do not derive in-bowl from crowd extents.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

_SOURCE = "seated_crowd_section_cull"
_CROWD_ROOT = "/World/Skandinavium/seated_people"
_SEAT_ROOT = "/World/Skandinavium/seats_instanced/SeatInstancer"
_TICK_S = 0.15
_SHOW_NDC = 1.25
_HIDE_NDC = 1.7
_IN_BOWL_ZONES = ("seating", "bowl")


class SeatedCrowdSectionCull:
    def __init__(self) -> None:
        self._crowd_enabled = False
        self._seats_enabled = False
        self._sub = None
        self._accum = 0.0
        self._shown: Dict[str, bool] = {}
        self._crowd_bounds: Dict[str, Tuple] = {}
        self._seat_bounds: Dict[str, Tuple] = {}

    def set_enabled(self, enabled: bool) -> None:
        """Crowd-only alias (Display crowd)."""
        self.set_crowd_enabled(enabled)

    def set_crowd_enabled(self, enabled: bool) -> None:
        want = bool(enabled)
        if want == self._crowd_enabled:
            if want:
                self._tick(force=True)
            return
        self._crowd_enabled = want
        if want:
            self._crowd_bounds.clear()
            self._subscribe()
            self._tick(force=True)
            return
        self._reset_group(self._crowd_bounds, "crowd_section_cull_reset")
        self._maybe_unsubscribe()

    def set_seats_enabled(self, enabled: bool) -> None:
        want = bool(enabled)
        if want == self._seats_enabled:
            if want:
                self._tick(force=True)
            return
        self._seats_enabled = want
        if want:
            self._seat_bounds.clear()
            self._subscribe()
            self._tick(force=True)
            return
        self._reset_group(self._seat_bounds, "seat_section_cull_reset")
        self._maybe_unsubscribe()

    def shutdown(self) -> None:
        self.set_crowd_enabled(False)
        self.set_seats_enabled(False)

    def _reset_group(self, bounds: Dict[str, Tuple], group: str) -> None:
        self._show_paths(list(bounds.keys()), group)
        for path in list(bounds.keys()):
            self._shown.pop(path, None)
        bounds.clear()

    def _maybe_unsubscribe(self) -> None:
        if not self._crowd_enabled and not self._seats_enabled:
            self._unsubscribe()

    def _subscribe(self) -> None:
        if self._sub is not None:
            return
        try:
            import carb.eventdispatcher
            import omni.kit.app

            ed = carb.eventdispatcher.get_eventdispatcher()
            self._sub = ed.observe_event(
                observer_name="younite.people_toggle_extension/section_cull",
                event_name=omni.kit.app.GLOBAL_EVENT_UPDATE,
                on_event=self._on_update,
                order=50,
            )
        except Exception as exc:
            print(f"[people_toggle] section cull subscribe failed: {exc}")

    def _unsubscribe(self) -> None:
        self._sub = None

    def _on_update(self, event) -> None:
        if not self._crowd_enabled and not self._seats_enabled:
            return
        dt = 0.0
        try:
            payload = getattr(event, "payload", None) or {}
            if isinstance(payload, dict):
                dt = float(payload.get("dt", 0.0) or 0.0)
        except Exception:
            dt = 0.0
        self._accum += max(dt, 0.0)
        if self._accum < _TICK_S:
            return
        self._accum = 0.0
        self._tick(force=False)

    def _tick(self, *, force: bool) -> None:
        try:
            import omni.usd

            from younite.navmesh_route_extension.services.kit_services.camera_view import (
                aabb_in_frustum,
                camera_frames,
                camera_zone,
            )
            from younite.payload_orchestrator_core_extension import (
                Priority,
                batch_show_hide,
            )
        except Exception:
            return

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return
        camera = camera_frames()
        if camera is None:
            return
        wtndc, world_to_camera, cam_world = camera

        if self._crowd_enabled and (force or not self._crowd_bounds):
            self._crowd_bounds = _collect_world_aabbs(stage, _CROWD_ROOT)
        if self._seats_enabled and (force or not self._seat_bounds):
            self._seat_bounds = _collect_world_aabbs(stage, _SEAT_ROOT)

        bounds: Dict[str, Tuple] = {}
        if self._crowd_enabled:
            bounds.update(self._crowd_bounds)
        if self._seats_enabled:
            bounds.update(self._seat_bounds)
        if not bounds:
            return

        in_bowl = camera_zone(cam_world) in _IN_BOWL_ZONES
        items: List[Tuple[str, bool]] = []
        for path, (mn, mx) in bounds.items():
            was = self._shown.get(path)
            if in_bowl:
                visible = True
            else:
                pad = _HIDE_NDC if was else _SHOW_NDC
                visible = aabb_in_frustum(mn, mx, wtndc, world_to_camera, pad)
            if was is None or was != visible or force:
                items.append((path, visible))
                self._shown[path] = visible

        if items:
            batch_show_hide(
                items, Priority.HIGH, source=_SOURCE, group="section_cull"
            )

    def _show_paths(self, paths: List[str], group: str) -> None:
        if not paths:
            return
        try:
            from younite.payload_orchestrator_core_extension import (
                Priority,
                batch_show_hide,
            )

            batch_show_hide(
                [(p, True) for p in paths],
                Priority.HIGH,
                source=_SOURCE,
                group=group,
            )
        except Exception:
            pass


def _collect_world_aabbs(stage, root_path: str) -> Dict[str, Tuple]:
    from pxr import Gf, Usd, UsdGeom

    root = stage.GetPrimAtPath(root_path)
    if not root or not root.IsValid():
        return {}
    cache = UsdGeom.XformCache(Usd.TimeCode.Default())
    children = [
        c for c in root.GetChildren() if c.GetTypeName() == "PointInstancer"
    ]
    if not children and root.GetTypeName() == "PointInstancer":
        children = [root]
    out: Dict[str, Tuple] = {}
    for child in children:
        inst = UsdGeom.PointInstancer(child)
        ext = inst.GetExtentAttr().Get()
        if ext is None or len(ext) < 2:
            continue
        dx = abs(float(ext[1][0]) - float(ext[0][0]))
        dy = abs(float(ext[1][1]) - float(ext[0][1]))
        dz = abs(float(ext[1][2]) - float(ext[0][2]))
        if dx + dy + dz < 1.0:
            continue
        l2w = cache.GetLocalToWorldTransform(child)
        corners = []
        for x in (ext[0][0], ext[1][0]):
            for y in (ext[0][1], ext[1][1]):
                for z in (ext[0][2], ext[1][2]):
                    corners.append(
                        l2w.Transform(Gf.Vec3d(float(x), float(y), float(z)))
                    )
        xs = [c[0] for c in corners]
        ys = [c[1] for c in corners]
        zs = [c[2] for c in corners]
        out[str(child.GetPath())] = (
            Gf.Vec3d(min(xs), min(ys), min(zs)),
            Gf.Vec3d(max(xs), max(ys), max(zs)),
        )
    return out
