"""NavMesh walk + LLM-shaped primitives. No AnimGraph."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from .planner import OfflinePlanner, primitive
from .destinations import list_named_targets, resolve_walk_target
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
BUBBLE_HOLD_S = 4.0
BUBBLE_Y_OFFSET_CM = 190.0
BUBBLE_INTERVAL_MS = 100
CROWD_RADIUS_MIN_M = 2.0
CROWD_RADIUS_MAX_M = 7.0
CROWD_IDLE_MIN_S = 0.6
CROWD_IDLE_MAX_S = 2.8
CROWD_MIN_STEP_CM = 80.0
CROWD_SNAP_TRIES = 8
FIND_SEAT_SECTIONS = ("A", "U")
FIND_SEAT_STAGGER_S = 0.12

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
    crowd_idle_s: float = 0.0
    pending_dest: Optional[Vec3] = None
    pending_section: str = ""
    on_action_done: Optional[Callable[[], None]] = None


@dataclass
class _ChatBubble:
    speaker: str
    listener: str
    text: str
    until: float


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
        who = str(person or "User").strip() or "User"
        text = str(message or "").strip()
        if not text:
            self._fail("Nothing to say.")
            return
        if who.lower() == self.character_name.lower():
            self._complete()
            return
        self.host.show_chat_bubble(self.prim_path, self.character_name, who, text)
        self.on_chat(self.planner.botname, who, text)
        self.host.play_clip(self.prim_path, "Talk", on_done=self._complete)

    @primitive
    def WalkTo(self, destination: str | None = None) -> None:
        """Walk to a specified destination.

        Args:
            destination: Name of a character, alias (saga, oliv, vera, kiosk,
                toilet), or prim path. If None, walks a short NavMesh path
                from the current position.
        """
        dest = destination
        if dest:
            path, err = resolve_walk_target(str(dest))
            if not path:
                self._fail(err or f"Unknown destination '{dest}'.")
                return
            if path == self.prim_path:
                self._complete()
                return
            dest = path
        if not self.host.start_walk(self.prim_path, dest, on_done=self._complete):
            self._fail("No walkable NavMesh path nearby.")

    @primitive
    def CrowdWander(self) -> None:
        """Keep walking to random NavMesh points around the player."""
        self.host.start_crowd(self.prim_path)
        self._complete()

    @primitive
    def FindSeat(self) -> None:
        """Walk to a random available seat in section A or U."""
        if not self.host.start_find_seat(self.prim_path):
            self._fail("No available A/U seats left.")
            return
        self._complete()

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
        self._bubbles: Dict[str, _ChatBubble] = {}
        self._crowd: set[str] = set()
        self._find_seat_pool: List[str] = []
        self._find_seat_index = 0
        self._get_player_pos: Optional[Callable[[], Optional[Vec3]]] = None
        self._update_sub = None
        self._on_chat: Optional[Callable[[str, str], None]] = None
        self._bubble_last_ms = 0
        self._bubble_last_count = 0

    def status_payload(self, spawned: int, last_reply: str = "", error: str = "") -> dict:
        payload = {
            "active": spawned > 0,
            "count": spawned,
            "agents": [p.rsplit("/", 1)[-1] for p in list_agent_paths()],
            "targets": list_named_targets(),
        }
        if last_reply:
            payload["lastReply"] = last_reply
        if error:
            payload["error"] = error
        return payload

    def set_chat_handler(self, handler: Optional[Callable[[str, str], None]]) -> None:
        self._on_chat = handler

    def set_player_locator(self, handler: Optional[Callable[[], Optional[Vec3]]]) -> None:
        self._get_player_pos = handler

    def emit_chat(self, speaker: str, text: str) -> None:
        if self._on_chat:
            try:
                self._on_chat(speaker, text)
            except Exception as exc:
                print(f"{LOG_TAG} chat handler error: {exc}")

    def show_chat_bubble(self, prim_path: str, speaker: str, listener: str, text: str) -> None:
        import time

        self._bubbles[prim_path] = _ChatBubble(
            speaker=speaker,
            listener=listener,
            text=text,
            until=time.monotonic() + BUBBLE_HOLD_S,
        )
        self._ensure_ticking()
        self._publish_bubbles(force=True)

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
        self._crowd.clear()
        self._find_seat_pool.clear()
        self._find_seat_index = 0
        self._bubbles.clear()
        self._publish_bubbles(force=True)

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

    def dispatch_user_chat(
        self,
        from_: str,
        message: str,
        names: Optional[List[str]] = None,
    ) -> None:
        wanted = {n.lower() for n in names} if names else None
        print(f"{LOG_TAG} chat from {from_}: {message} agents={names or 'all'}")
        brains = [
            brain for brain in list(self._brains.values())
            if wanted is None or brain.character_name.lower() in wanted
        ]
        if (message or "").strip().lower() in ("find seat", "findseat", "find-seat"):
            self.prepare_find_seats(len(brains))
        for brain in brains:
            try:
                self.interrupt_agent(brain.prim_path)
                brain.on_user_chat(from_, message)
            except Exception as exc:
                print(f"{LOG_TAG} planner chat error {brain.character_name}: {exc}")

    def interrupt_agent(self, prim_path: str) -> None:
        self._crowd.discard(prim_path)
        state = self._state.get(prim_path)
        if state:
            state.mover.stop()
            state.clip_hold_s = 0.0
            state.crowd_idle_s = 0.0
            state.pending_dest = None
            state.pending_section = ""
            state.on_action_done = None
            state.clip_id = "idle"
        brain = self._brains.get(prim_path)
        if brain and brain.planner:
            brain.planner.stop()

    def start_crowd(self, prim_path: str) -> None:
        self._crowd.add(prim_path)
        self._ensure_ticking()
        if not self._begin_crowd_leg(prim_path):
            state = self._state_for(prim_path)
            state.crowd_idle_s = 0.8
        print(f"{LOG_TAG} crowd wander {prim_path}")

    def prepare_find_seats(self, count: int) -> None:
        from younite.navmesh_route_extension.services.kit_services.seat_lookup import list_seat_ids

        ids = list_seat_ids(list(FIND_SEAT_SECTIONS), available_only=True)
        random.shuffle(ids)
        self._find_seat_pool = ids
        self._find_seat_index = 0
        print(f"{LOG_TAG} find-seat pool {len(ids)} (need {count})")

    def start_find_seat(self, prim_path: str) -> bool:
        from younite.navmesh_route_extension.services.kit_services.seat_lookup import get_seat_position

        if not self._find_seat_pool:
            self.prepare_find_seats(1)
        if not self._find_seat_pool:
            return False
        seat_id = self._find_seat_pool.pop()
        pos = get_seat_position(seat_id)
        if pos is None:
            return False
        state = self._state_for(prim_path)
        state.pending_dest = pos
        state.pending_section = str(seat_id).split("-", 1)[0].upper()
        state.crowd_idle_s = self._find_seat_index * FIND_SEAT_STAGGER_S
        self._find_seat_index += 1
        self._ensure_ticking()
        print(f"{LOG_TAG} find seat {prim_path} -> {seat_id}")
        if state.crowd_idle_s <= 0.0:
            return self._begin_seat_walk(prim_path)
        return True

    def _begin_seat_walk(self, prim_path: str) -> bool:
        import carb
        import omni.usd

        state = self._state.get(prim_path)
        if state is None or state.pending_dest is None:
            return False
        dest_xyz = state.pending_dest
        section = state.pending_section or "A"
        state.pending_dest = None
        state.pending_section = ""

        stage = omni.usd.get_context().get_stage()
        if not stage:
            return False
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return False
        current = self._world_pos(prim)
        if current is None:
            return False
        mesh = navmesh_handle()
        origin = snap_navmesh(mesh, carb.Float3(current[0], current[1], current[2])) or carb.Float3(
            current[0], current[1], current[2]
        )
        dest = snap_navmesh(mesh, carb.Float3(dest_xyz[0], dest_xyz[1], dest_xyz[2]))
        if dest is None:
            dest = carb.Float3(dest_xyz[0], dest_xyz[1], dest_xyz[2])

        vias: List[Vec3] = []
        try:
            from younite.navmesh_route_extension.services.kit_services.waypoint_router import plan_route

            vias = plan_route(
                (float(origin.x), float(origin.y), float(origin.z)),
                (float(dest.x), float(dest.y), float(dest.z)),
                section,
            ) or []
        except Exception as exc:
            print(f"{LOG_TAG} seat corridor plan failed: {exc}")

        waypoints: List[Vec3] = []
        prev = origin
        chain = list(vias) + [(float(dest.x), float(dest.y), float(dest.z))]
        for nxt in chain:
            nxt_pt = snap_navmesh(mesh, carb.Float3(nxt[0], nxt[1], nxt[2]))
            if nxt_pt is None:
                nxt_pt = carb.Float3(nxt[0], nxt[1], nxt[2])
            leg = shortest_navmesh(mesh, prev, nxt_pt)
            if not leg:
                leg = [
                    (float(prev.x), float(prev.y), float(prev.z)),
                    (float(nxt_pt.x), float(nxt_pt.y), float(nxt_pt.z)),
                ]
            if waypoints:
                waypoints.extend(leg[1:])
            else:
                waypoints.extend(leg)
            prev = nxt_pt
        if len(waypoints) < 2:
            return False
        return self._apply_walk(prim_path, waypoints)

    def _apply_walk(self, prim_path: str, waypoints: List[Vec3], on_done=None) -> bool:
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

    def _crowd_anchor(self, fallback: Vec3) -> Vec3:
        if self._get_player_pos:
            try:
                pos = self._get_player_pos()
                if pos:
                    return pos
            except Exception:
                pass
        return fallback

    def _begin_crowd_leg(self, prim_path: str) -> bool:
        import carb
        import omni.usd

        if prim_path not in self._crowd:
            return False
        stage = omni.usd.get_context().get_stage()
        if not stage:
            return False
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return False
        current = self._world_pos(prim)
        if current is None:
            return False
        scale = units_resolve_scale(stage)
        mesh = navmesh_handle()
        anchor = self._crowd_anchor(current)
        origin = carb.Float3(float(anchor[0]), float(anchor[1]), float(anchor[2]))
        origin = snap_navmesh(mesh, origin) or origin
        dest = None
        min_step_sq = CROWD_MIN_STEP_CM * CROWD_MIN_STEP_CM
        for _ in range(CROWD_SNAP_TRIES):
            radius = random.uniform(CROWD_RADIUS_MIN_M, CROWD_RADIUS_MAX_M) * scale
            candidate = offset_xz(origin, radius)
            snapped = snap_navmesh(mesh, candidate) or candidate
            dx = float(snapped.x) - current[0]
            dz = float(snapped.z) - current[2]
            if (dx * dx + dz * dz) < min_step_sq:
                continue
            dest = snapped
            break
        if dest is None:
            return False
        return self.start_walk(
            prim_path,
            None,
            on_done=lambda path=prim_path: self._on_crowd_arrived(path),
            world_dest=(float(dest.x), float(dest.y), float(dest.z)),
        )

    def _on_crowd_arrived(self, prim_path: str) -> None:
        if prim_path not in self._crowd:
            return
        state = self._state_for(prim_path)
        state.crowd_idle_s = random.uniform(CROWD_IDLE_MIN_S, CROWD_IDLE_MAX_S)

    def start_walk(
        self,
        prim_path: str,
        destination: Optional[str],
        on_done=None,
        world_dest: Optional[Vec3] = None,
    ) -> bool:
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
        if world_dest is not None:
            dest = snap_navmesh(mesh, carb.Float3(world_dest[0], world_dest[1], world_dest[2]))
            if dest is None:
                dest = carb.Float3(world_dest[0], world_dest[1], world_dest[2])
        elif destination:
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
            self._bubbles.pop(path, None)
            self._crowd.discard(path)
        self._publish_bubbles()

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

        if (
            state.prim_path in self._crowd
            and not state.mover.is_active
            and state.clip_hold_s <= 0.0
        ):
            if state.crowd_idle_s > 0.0:
                state.crowd_idle_s = max(0.0, state.crowd_idle_s - dt)
            if state.crowd_idle_s <= 0.0 and not state.mover.is_active:
                if not self._begin_crowd_leg(state.prim_path):
                    state.crowd_idle_s = 0.8

        if (
            state.pending_dest is not None
            and not state.mover.is_active
            and state.clip_hold_s <= 0.0
        ):
            if state.crowd_idle_s > 0.0:
                state.crowd_idle_s = max(0.0, state.crowd_idle_s - dt)
            if state.crowd_idle_s <= 0.0 and state.pending_dest is not None:
                if not self._begin_seat_walk(state.prim_path):
                    state.pending_dest = None
                    state.pending_section = ""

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

    def _publish_bubbles(self, force: bool = False) -> None:
        import time

        now = time.monotonic()
        expired = [path for path, bubble in self._bubbles.items() if bubble.until <= now]
        for path in expired:
            self._bubbles.pop(path, None)

        now_ms = int(now * 1000.0)
        if not force and (now_ms - self._bubble_last_ms) < BUBBLE_INTERVAL_MS:
            return
        if not self._bubbles and self._bubble_last_count == 0 and not force:
            return
        self._bubble_last_ms = now_ms

        items = []
        viewport = None
        if self._bubbles:
            import omni.usd

            stage = omni.usd.get_context().get_stage()
            viewport_api = self._active_viewport()
            usd_context = omni.usd.get_context()
            res = self._viewport_resolution(viewport_api) if viewport_api else None
            if res:
                viewport = {"width": int(res[0]), "height": int(res[1])}
            for path, bubble in self._bubbles.items():
                prim = stage.GetPrimAtPath(path) if stage else None
                if not prim or not prim.IsValid():
                    continue
                pos = self._world_pos(prim)
                if pos is None:
                    continue
                world = (pos[0], pos[1] + BUBBLE_Y_OFFSET_CM, pos[2])
                screen, in_view = self._world_to_screen(world, viewport_api, usd_context)
                items.append({
                    "id": path.rsplit("/", 1)[-1],
                    "path": path,
                    "speaker": bubble.speaker,
                    "listener": bubble.listener,
                    "text": bubble.text,
                    "screen": {"x": screen[0], "y": screen[1]} if screen else None,
                    "inView": bool(in_view and screen),
                })

        self._bubble_last_count = len(items)
        try:
            from younite.messaging_core_extension.message_utils import dispatch_to_events2

            dispatch_to_events2("midbrainPeopleBubbles", {
                "timestampMs": now_ms,
                "viewport": viewport,
                "items": items,
            })
        except Exception as exc:
            print(f"{LOG_TAG} bubble dispatch failed: {exc}")

    @staticmethod
    def _active_viewport():
        try:
            import omni.kit.viewport.utility as vp_util

            return vp_util.get_active_viewport()
        except Exception:
            return None

    @staticmethod
    def _viewport_resolution(viewport_api) -> Optional[Tuple[int, int]]:
        try:
            import carb.settings

            settings = carb.settings.get_settings()
            for key_w, key_h in (
                ("/app/renderer/resolution/width", "/app/renderer/resolution/height"),
                ("/renderer/resolution/width", "/renderer/resolution/height"),
            ):
                width = int(settings.get(key_w) or 0)
                height = int(settings.get(key_h) or 0)
                if width > 0 and height > 0:
                    return (width, height)
        except Exception:
            pass
        return None

    @staticmethod
    def _world_to_screen(world: Vec3, viewport_api, usd_context) -> Tuple[Optional[Tuple[int, int]], bool]:
        if not viewport_api:
            return None, False
        res = AgentActionService._viewport_resolution(viewport_api)
        if not res:
            return None, False
        width, height = res
        try:
            from pxr import Gf, UsdGeom

            pos = Gf.Vec3d(float(world[0]), float(world[1]), float(world[2]))
            wtndc = getattr(viewport_api, "world_to_ndc", None)
            if wtndc is None or not hasattr(wtndc, "Transform"):
                return None, False
            ndc = wtndc.Transform(pos)
            in_front = True
            camera_path = getattr(viewport_api, "camera_path", None)
            if camera_path and usd_context:
                stage = usd_context.get_stage()
                camera_prim = stage.GetPrimAtPath(camera_path) if stage else None
                if camera_prim and camera_prim.IsValid():
                    xform = UsdGeom.Xformable(camera_prim)
                    cam_pos = xform.ComputeLocalToWorldTransform(0).GetInverse().Transform(pos)
                    in_front = float(cam_pos[2]) < 0.0
            if not in_front:
                return None, False
            ndc_x, ndc_y = float(ndc[0]), float(ndc[1])
            in_view = abs(ndc_x) <= 1.0 and abs(ndc_y) <= 1.0
            x_px = int((ndc_x + 1.0) * 0.5 * width)
            y_px = int((1.0 - ndc_y) * 0.5 * height)
            return (x_px, y_px), in_view
        except Exception:
            return None, False

