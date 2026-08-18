"""NavMesh walk + LLM-shaped primitives. No AnimGraph."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from .planner import OfflinePlanner, primitive
from .spawn_service import (
    list_agent_paths,
    navmesh_handle,
    offset_xz,
    shortest_navmesh,
    snap_navmesh,
    units_resolve_scale,
)


LOG_TAG = "[people_agents]"
WALK_DISTANCE_M = 10.0
WALK_SPEED_CM_S = 150.0
ARRIVE_THRESHOLD_CM = 30.0
TURN_RATE_DEG_S = 360.0
CLIP_HOLD_S = 2.0

Vec3 = Tuple[float, float, float]


class _WalkMover:
    """XZ polyline walker. Returns (translate, yaw_deg) or None when idle."""

    def __init__(self) -> None:
        self._waypoints: List[Vec3] = []
        self._wp_idx = 0
        self._active = False
        self._initialized = False
        self._pos_x = 0.0
        self._pos_z = 0.0
        self._height_offset = 0.0
        self._yaw = 0.0

    @property
    def is_active(self) -> bool:
        return self._active

    @property
    def yaw(self) -> float:
        return self._yaw

    def set_waypoints(self, waypoints: List[Vec3], yaw: float) -> None:
        if len(waypoints) < 2:
            self._active = False
            return
        self._waypoints = list(waypoints)
        self._wp_idx = 0
        self._initialized = False
        self._active = True
        self._yaw = yaw

    def stop(self) -> None:
        self._active = False
        self._waypoints = []
        self._initialized = False

    @staticmethod
    def _dist_xz(a: Vec3, b: Vec3) -> float:
        dx = a[0] - b[0]
        dz = a[2] - b[2]
        return math.sqrt(dx * dx + dz * dz)

    def update(self, dt: float, current: Vec3) -> Optional[Tuple[Vec3, float]]:
        if not self._active or not self._waypoints:
            return None

        if not self._initialized:
            self._pos_x = current[0]
            self._pos_z = current[2]
            self._height_offset = current[1] - self._waypoints[0][1]
            self._initialized = True

        idx = self._wp_idx
        pos_x = self._pos_x
        pos_z = self._pos_z

        if idx < len(self._waypoints) and self._dist_xz(
            (pos_x, 0.0, pos_z), self._waypoints[idx]
        ) <= ARRIVE_THRESHOLD_CM:
            pos_x = self._waypoints[idx][0]
            pos_z = self._waypoints[idx][2]
            idx += 1

        if idx >= len(self._waypoints):
            self._active = False
            last = self._waypoints[-1]
            return (last[0], last[1] + self._height_offset, last[2]), self._yaw

        budget = WALK_SPEED_CM_S * dt
        while budget > 1e-6 and idx < len(self._waypoints):
            tgt = self._waypoints[idx]
            seg_dx = tgt[0] - pos_x
            seg_dz = tgt[2] - pos_z
            seg_len = math.sqrt(seg_dx * seg_dx + seg_dz * seg_dz)
            if seg_len < 1e-6:
                idx += 1
                continue
            if budget >= seg_len:
                pos_x = tgt[0]
                pos_z = tgt[2]
                budget -= seg_len
                idx += 1
            else:
                t = budget / seg_len
                pos_x += seg_dx * t
                pos_z += seg_dz * t
                budget = 0.0

        self._wp_idx = idx
        self._pos_x = pos_x
        self._pos_z = pos_z

        h_idx = min(idx, len(self._waypoints) - 1)
        new_y = self._waypoints[h_idx][1] + self._height_offset

        look = self._waypoints[min(idx, len(self._waypoints) - 1)]
        la_x = look[0] - pos_x
        la_z = look[2] - pos_z
        if abs(la_x) > 1e-4 or abs(la_z) > 1e-4:
            # Isaac people face local +Z after the -90° X up-axis op.
            target_yaw = math.degrees(math.atan2(la_x, la_z))
            delta = (target_yaw - self._yaw + 180.0) % 360.0 - 180.0
            max_step = TURN_RATE_DEG_S * dt
            if abs(delta) > max_step:
                delta = max_step if delta > 0.0 else -max_step
            self._yaw += delta

        if idx >= len(self._waypoints):
            self._active = False

        return (pos_x, new_y, pos_z), self._yaw


@dataclass
class _AgentState:
    prim_path: str
    mover: _WalkMover = field(default_factory=_WalkMover)
    facing_yaw: float = 0.0
    clip_id: str = "idle"
    clip_hold_s: float = 0.0
    on_action_done: Optional[Callable[[], None]] = None


class StreamingAgent:
    """Same primitive names an LLM planner would call; locomotion is NavMesh."""

    def __init__(self, prim_path: str, host: "AgentActionService") -> None:
        self.prim_path = prim_path
        self.character_name = prim_path.rsplit("/", 1)[-1]
        self.host = host
        self.planner = OfflinePlanner(self.character_name, self)
        self.planner.register_on_chat_cb(self.on_chat)
        self.planner.start()
        print(f"{LOG_TAG} planner OfflinePlanner on {self.character_name}")

    def stop(self) -> None:
        if self.planner is not None:
            self.planner.stop()
            self.planner = None

    def on_user_chat(self, from_: str, message: str) -> None:
        if self.planner:
            self.planner.send_chat_to_agent(from_, message)

    def on_chat(self, from_: str, to: str, message: str) -> None:
        self.host.emit_chat(from_, message)
        busy = bool(self.planner and self.planner.is_ongoing_primitive)
        if not busy:
            self.host.play_clip(self.prim_path, "Talk")

    def tick_planner(self, dt: float) -> None:
        if self.planner:
            self.planner.on_update(dt)

    def _complete(self) -> None:
        if self.planner:
            self.planner.primitive_complete()

    def _fail(self, reason: str) -> None:
        if self.planner:
            self.planner.primitive_failed(reason)

    @primitive
    def ChatTo(self, person: str, message: str) -> None:
        """Say something to a person.

        Args:
            person: The name of the person that you are talking to.
            message: The message that you are saying to the person.
        """
        if self.planner and person != self.planner.botname:
            self.on_chat(self.planner.botname, person, message)

    @primitive
    def WalkTo(self, destination: str | None = None) -> None:
        """Walk to a specified destination.

        Args:
            destination: Name of a character or prim to walk to. If None, walks
                a short NavMesh path from the current position.
        """
        dest = destination
        if dest and not str(dest).startswith("/"):
            for path in list_agent_paths():
                if path.rsplit("/", 1)[-1] == dest:
                    dest = path
                    break
        if not self.host.start_walk(self.prim_path, dest, on_done=self._complete):
            self._fail("No walkable NavMesh path nearby.")

    @primitive
    def PlayAnimation(self, animation: str = "Talk") -> None:
        """Play a named character clip (Talk, LookingStand, Sit, Push, …).

        Skeletal clips are not bound yet; the primitive still completes so the
        planner is not blocked.
        """
        self.host.play_clip(self.prim_path, str(animation or "Talk"), on_done=self._complete)

    @primitive
    def PickUp(self, interactable_name: str) -> None:
        """Walk to a portable object and lift it."""
        self._fail("PickUp is not wired yet.")

    @primitive
    def Drop(self, drop_at: str | None = None) -> None:
        """Drop the currently held object at drop_at, or nearby if None."""
        self._fail("Drop is not wired yet.")

    @primitive
    def PushButton(self, button_name: str) -> None:
        """Walk to a button and push it."""
        self.host.play_clip(self.prim_path, "Push", on_done=self._complete)

    @primitive
    def Sit(self, object_to_sit_on: str) -> None:
        """Walk to an object and sit on it."""
        self.host.play_clip(self.prim_path, "Sit", on_done=self._complete)


class AgentActionService:
    def __init__(self) -> None:
        self._state: Dict[str, _AgentState] = {}
        self._brains: Dict[str, StreamingAgent] = {}
        self._update_sub = None
        self._on_chat: Optional[Callable[[str, str], None]] = None

    def set_chat_handler(self, handler: Optional[Callable[[str, str], None]]) -> None:
        self._on_chat = handler

    def emit_chat(self, speaker: str, text: str) -> None:
        if self._on_chat:
            try:
                self._on_chat(speaker, text)
            except Exception as exc:
                print(f"{LOG_TAG} chat handler error: {exc}")

    def shutdown(self) -> None:
        self.stop_all()
        self._on_chat = None
        self._update_sub = None

    def stop_all(self) -> None:
        for brain in self._brains.values():
            brain.stop()
        self._brains.clear()
        for state in self._state.values():
            state.mover.stop()
        self._state.clear()

    def prepare_agents(self) -> None:
        for path in list_agent_paths():
            self._state_for(path)
            if path not in self._brains:
                try:
                    self._brains[path] = StreamingAgent(path, self)
                except Exception as exc:
                    print(f"{LOG_TAG} planner init failed for {path}: {exc}")
                    import traceback
                    traceback.print_exc()
        self._ensure_ticking()

    def dispatch_user_chat(self, from_: str, message: str) -> None:
        print(f"{LOG_TAG} chat from {from_}: {message}")
        for brain in list(self._brains.values()):
            try:
                brain.on_user_chat(from_, message)
            except Exception as exc:
                print(f"{LOG_TAG} planner chat error {brain.character_name}: {exc}")

    def start_walk(self, prim_path: str, destination: Optional[str], on_done=None) -> bool:
        import carb
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return False
        scale = units_resolve_scale(stage)
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return False
        current = self._world_pos(prim)
        if current is None:
            return False

        origin = carb.Float3(current[0], current[1], current[2])
        mesh = navmesh_handle()
        dest = None
        if destination:
            dest_prim = stage.GetPrimAtPath(destination)
            if dest_prim and dest_prim.IsValid():
                pos = self._world_pos(dest_prim)
                if pos is not None:
                    dest = snap_navmesh(mesh, carb.Float3(pos[0], pos[1], pos[2]))
                    if dest is None:
                        dest = carb.Float3(pos[0], pos[1], pos[2])
        if dest is None:
            offset = offset_xz(origin, WALK_DISTANCE_M * scale)
            dest = snap_navmesh(mesh, offset) or offset
        origin_snap = snap_navmesh(mesh, origin) or origin
        waypoints = shortest_navmesh(mesh, origin_snap, dest)
        if not waypoints:
            waypoints = [
                (float(origin.x), float(origin.y), float(origin.z)),
                (float(dest.x), float(dest.y), float(dest.z)),
            ]
        if len(waypoints) < 2:
            return False
        state = self._state_for(prim_path)
        state.clip_hold_s = 0.0
        state.clip_id = "walk"
        state.on_action_done = on_done
        state.mover.set_waypoints(waypoints, state.facing_yaw)
        self._ensure_ticking()
        print(f"{LOG_TAG} WalkTo {prim_path} ({len(waypoints)} pts)")
        return True

    def play_clip(self, prim_path: str, clip_id: str, on_done=None) -> float:
        state = self._state_for(prim_path)
        state.mover.stop()
        state.clip_id = clip_id or "Talk"
        state.clip_hold_s = CLIP_HOLD_S
        state.on_action_done = on_done
        self._ensure_ticking()
        print(
            f"{LOG_TAG} PlayAnimation {prim_path} clip={state.clip_id} "
            f"(no skeletal clip yet, {CLIP_HOLD_S:.1f}s hold)"
        )
        return CLIP_HOLD_S

    def _state_for(self, prim_path: str) -> _AgentState:
        state = self._state.get(prim_path)
        if state is None:
            state = _AgentState(prim_path=prim_path)
            self._state[prim_path] = state
        return state

    def _ensure_ticking(self) -> None:
        if self._update_sub is not None:
            return
        try:
            import carb.eventdispatcher
            import omni.kit.app as kit_app

            ed = carb.eventdispatcher.get_eventdispatcher()
            self._update_sub = ed.observe_event(
                observer_name="younite.midbrain_people_extension/update",
                event_name=kit_app.GLOBAL_EVENT_UPDATE,
                on_event=self._on_update,
                order=0,
            )
        except Exception as exc:
            print(f"{LOG_TAG} update subscribe failed: {exc}")

    def _on_update(self, event) -> None:
        try:
            payload = getattr(event, "payload", None) or {}
            dt = float(payload.get("dt", 0.0)) if isinstance(payload, dict) else 0.0
        except Exception:
            dt = 0.0
        if dt <= 0.0 or dt > 0.25:
            dt = 1.0 / 60.0

        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return
        for brain in list(self._brains.values()):
            try:
                brain.tick_planner(dt)
            except Exception as exc:
                print(f"{LOG_TAG} planner tick error {brain.character_name}: {exc}")
        stale = []
        for path, state in list(self._state.items()):
            prim = stage.GetPrimAtPath(path)
            if not prim or not prim.IsValid():
                stale.append(path)
                continue
            try:
                self._tick_agent(prim, state, dt)
            except Exception as exc:
                print(f"{LOG_TAG} tick error {path}: {exc}")
        for path in stale:
            brain = self._brains.pop(path, None)
            if brain:
                brain.stop()
            self._state.pop(path, None)

    def _tick_agent(self, prim, state: _AgentState, dt: float) -> None:
        current = self._world_pos(prim)
        if current is None:
            return

        finished = False
        if state.mover.is_active:
            result = state.mover.update(dt, current)
            if result is not None:
                pos, yaw = result
                state.facing_yaw = yaw
                self._apply_xform(prim, pos, yaw)
            if not state.mover.is_active:
                state.clip_id = "idle"
                finished = True
        elif state.clip_hold_s > 0.0:
            state.clip_hold_s = max(0.0, state.clip_hold_s - dt)
            if state.clip_hold_s <= 0.0:
                state.clip_id = "idle"
                finished = True

        if finished and state.on_action_done:
            cb = state.on_action_done
            state.on_action_done = None
            try:
                cb()
            except Exception as exc:
                print(f"{LOG_TAG} primitive complete error: {exc}")

    @staticmethod
    def _world_pos(prim) -> Optional[Vec3]:
        from pxr import Usd, UsdGeom

        cache = UsdGeom.XformCache(Usd.TimeCode.Default())
        t = cache.GetLocalToWorldTransform(prim).ExtractTranslation()
        return (float(t[0]), float(t[1]), float(t[2]))

    @staticmethod
    def _apply_xform(prim, translate: Vec3, yaw_deg: float) -> None:
        from pxr import Gf, UsdGeom

        xf = UsdGeom.Xformable(prim)
        tr_op = None
        yaw_op = None
        up_op = None
        scale_op = None
        for op in xf.GetOrderedXformOps():
            name = op.GetName()
            op_type = op.GetOpType()
            if op_type == UsdGeom.XformOp.TypeTranslate and "pivot" not in name:
                tr_op = op
            elif op_type == UsdGeom.XformOp.TypeRotateY:
                yaw_op = op
            elif op_type == UsdGeom.XformOp.TypeRotateXYZ and "upAxis" in name:
                up_op = op
            elif op_type == UsdGeom.XformOp.TypeScale:
                scale_op = op

        if tr_op is None or yaw_op is None:
            pos = Gf.Vec3d(float(translate[0]), float(translate[1]), float(translate[2]))
            up = up_op.Get() if up_op is not None else Gf.Vec3f(-90.0, 0.0, 0.0)
            scale = scale_op.Get() if scale_op is not None else None
            xf.ClearXformOpOrder()
            xf.AddTranslateOp().Set(pos)
            xf.AddRotateYOp(opSuffix="facing").Set(float(yaw_deg))
            xf.AddRotateXYZOp(opSuffix="upAxis").Set(up)
            if scale is not None:
                xf.AddScaleOp(opSuffix="unitsResolve").Set(scale)
            return

        tr_op.Set(Gf.Vec3d(float(translate[0]), float(translate[1]), float(translate[2])))
        yaw_op.Set(float(yaw_deg))
