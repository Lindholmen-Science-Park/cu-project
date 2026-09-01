"""NavMesh walk + LLM-shaped primitives. No AnimGraph."""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from .constants import (
    BUBBLE_HOLD_S,
    BUBBLE_INTERVAL_MS,
    BUBBLE_Y_OFFSET_CM,
    CLIP_HOLD_S,
    CORRIDOR_JITTER_M,
    CROWD_FALLBACK_IDLE_S,
    CROWD_IDLE_MAX_S,
    CROWD_IDLE_MIN_S,
    CROWD_MIN_STEP_CM,
    CROWD_RADIUS_MAX_M,
    CROWD_RADIUS_MIN_M,
    CROWD_SNAP_TRIES,
    FIND_EXIT_NEARBY,
    FIND_SEAT_SECTIONS,
    FIND_SEAT_STAGGER_S,
    LOG_TAG,
    SIM_FALLBACK_IDLE_S,
    SIM_RECYCLE_MAX_S,
    SIM_RECYCLE_MIN_S,
    SIM_STAGGER_S,
    WALK_DISTANCE_M,
)
from .destinations import list_exit_paths, list_named_targets, list_toilet_paths, resolve_walk_target
from .passers import floor_snap_limits, sample_near_player_path
from .planner import OfflinePlanner, parse_offline_command, primitive
from .spawn_service import (
    MAX_AGENTS,
    list_agent_paths,
    navmesh_handle,
    offset_xz,
    relocate_agent,
    remove_agents,
    shortest_navmesh,
    snap_navmesh,
    snap_or_keep,
    spawn_visual_agents,
    units_resolve_scale,
)
from .walk_mover import Vec3, WalkMover


@dataclass
class _ShuffledPool:
    """Shuffled assignment list: pop unique items, or cycle when extras remain."""

    items: List[str] = field(default_factory=list)
    index: int = 0

    def load(self, items: List[str]) -> None:
        self.items = list(items)
        random.shuffle(self.items)
        self.index = 0

    def clear(self) -> None:
        self.items.clear()
        self.index = 0

    def pop_unique(self) -> Optional[str]:
        return self.items.pop() if self.items else None

    def next_cycle(self) -> Optional[str]:
        if not self.items:
            return None
        item = self.items[self.index % len(self.items)]
        self.index += 1
        return item


@dataclass
class _AgentState:
    prim_path: str
    mover: WalkMover = field(default_factory=WalkMover)
    facing_yaw: float = 0.0
    clip_id: str = "idle"
    clip_hold_s: float = 0.0
    delay_s: float = 0.0
    pending_dest: Optional[Vec3] = None
    pending_section: str = ""
    passer_recycle: bool = False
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
        # Status replies must not play Talk — play_clip() stops the walker.
        self.host.emit_chat(from_, message)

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
            destination: Name of a character, alias (saga, oliv, vera, kiosk),
                or prim path. If None, walks a short NavMesh path from here.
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
    def FindToilet(self) -> None:
        """Walk to a random CMS restroom (unique first, then wrap)."""
        if not self.host.start_find_toilet(self.prim_path, on_done=self._complete):
            self._fail("No toilet in the scene (select a CMS event that has restrooms).")
            return

    @primitive
    def FindEmergencyExit(self) -> None:
        """Walk to one of the nearest CMS emergency exits."""
        if not self.host.start_find_exit(self.prim_path, on_done=self._complete):
            self._fail("No emergency exit in the scene (select a CMS event that has exits).")
            return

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
        self._passers: set[str] = set()
        self._seat_pool = _ShuffledPool()
        self._toilet_pool = _ShuffledPool()
        self._seat_stagger = 0
        self._get_player_pos: Optional[Callable[[], Optional[Vec3]]] = None
        self._get_player_forward: Optional[Callable[[], Optional[Tuple[float, float]]]] = None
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
            "simulate": bool(self._passers),
        }
        if last_reply:
            payload["lastReply"] = last_reply
        if error:
            payload["error"] = error
        return payload

    @property
    def is_simulating(self) -> bool:
        return bool(self._passers)

    def set_chat_handler(self, handler: Optional[Callable[[str, str], None]]) -> None:
        self._on_chat = handler

    def set_player_locator(self, handler: Optional[Callable[[], Optional[Vec3]]]) -> None:
        self._get_player_pos = handler

    def set_player_forward(self, handler: Optional[Callable[[], Optional[Tuple[float, float]]]]) -> None:
        self._get_player_forward = handler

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
        self._passers.clear()
        self._seat_pool.clear()
        self._toilet_pool.clear()
        self._seat_stagger = 0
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
        primitive_name, _, _ = parse_offline_command(message)
        if primitive_name == "FindSeat":
            self.prepare_find_seats(len(brains))
        elif primitive_name == "FindToilet":
            self.prepare_find_toilets(len(brains))
        for brain in brains:
            try:
                self.interrupt_agent(brain.prim_path)
                brain.on_user_chat(from_, message)
            except Exception as exc:
                print(f"{LOG_TAG} planner chat error {brain.character_name}: {exc}")

    def interrupt_agent(self, prim_path: str) -> None:
        self._crowd.discard(prim_path)
        self._passers.discard(prim_path)
        state = self._state.get(prim_path)
        if state:
            state.mover.stop()
            state.clip_hold_s = 0.0
            state.delay_s = 0.0
            state.pending_dest = None
            state.pending_section = ""
            state.passer_recycle = False
            state.on_action_done = None
            state.clip_id = "idle"
        brain = self._brains.get(prim_path)
        if brain and brain.planner:
            brain.planner.stop()

    def start_crowd(self, prim_path: str) -> None:
        self._crowd.add(prim_path)
        self._ensure_ticking()
        if not self._begin_crowd_leg(prim_path):
            self._state_for(prim_path).delay_s = CROWD_FALLBACK_IDLE_S
        print(f"{LOG_TAG} crowd wander {prim_path}")

    def start_passersby(self) -> None:
        """Walk each agent past the player, then recycle from a new approach."""
        self._crowd.clear()
        self._passers.clear()
        for i, path in enumerate(list_agent_paths()):
            self._enroll_passer(path, i)
        self._ensure_ticking()
        print(f"{LOG_TAG} simulate crowd {len(self._passers)} passersby")

    def resize_passersby(self, count: int, origin) -> int:
        """Grow or shrink the passerby pool while the sim is running."""
        count = max(0, min(MAX_AGENTS, int(count)))
        existing = list_agent_paths()
        current = len(existing)
        if count == current:
            if count > 0 and not self._passers:
                self.start_passersby()
            return current
        if count > current:
            spawn_visual_agents(count - current, origin, clustered=True)
            self.prepare_agents()
            old = set(existing)
            added = 0
            for path in list_agent_paths():
                if path in old:
                    continue
                self._enroll_passer(path, added)
                added += 1
            self._ensure_ticking()
            print(f"{LOG_TAG} simulate crowd grow +{added} (now {len(self._passers)})")
            return len(list_agent_paths())
        extra = existing[count:]
        for path in extra:
            self._forget_agent(path)
        remove_agents(extra)
        self._ensure_ticking()
        print(f"{LOG_TAG} simulate crowd shrink -{len(extra)} (now {len(self._passers)})")
        return len(list_agent_paths())

    def _enroll_passer(self, prim_path: str, index: int) -> None:
        state = self._state_for(prim_path)
        state.mover.stop()
        state.on_action_done = None
        state.clip_hold_s = 0.0
        state.passer_recycle = False
        self._passers.add(prim_path)
        state.delay_s = index * SIM_STAGGER_S
        if state.delay_s <= 0.0 and not self._begin_passer_leg(prim_path):
            state.delay_s = SIM_FALLBACK_IDLE_S

    def _forget_agent(self, prim_path: str) -> None:
        self.interrupt_agent(prim_path)
        brain = self._brains.pop(prim_path, None)
        if brain:
            brain.stop()
        self._state.pop(prim_path, None)
        self._bubbles.pop(prim_path, None)

    def _player_origin(self) -> Optional[Vec3]:
        if not self._get_player_pos:
            return None
        try:
            return self._get_player_pos()
        except Exception:
            return None

    def _on_passer_arrived(self, prim_path: str) -> None:
        if prim_path not in self._passers:
            return
        self._state_for(prim_path).delay_s = random.uniform(SIM_RECYCLE_MIN_S, SIM_RECYCLE_MAX_S)

    def _player_forward_xz(self) -> Tuple[float, float]:
        if self._get_player_forward:
            try:
                fwd = self._get_player_forward()
                if fwd:
                    return fwd
            except Exception:
                pass
        heading = random.uniform(0.0, 2.0 * math.pi)
        return (math.cos(heading), math.sin(heading))

    def _begin_passer_leg(self, prim_path: str) -> bool:
        import omni.usd

        if prim_path not in self._passers:
            return False
        origin = self._player_origin()
        if not origin:
            return False
        stage = omni.usd.get_context().get_stage()
        if not stage:
            return False
        scale = units_resolve_scale(stage)
        mesh = navmesh_handle()
        path = sample_near_player_path(origin, self._player_forward_xz(), scale, mesh)
        if not path:
            self._park_on_floor(prim_path, origin, mesh, scale)
            return False
        start = path[0]
        end = path[-1]
        yaw = math.degrees(math.atan2(end[0] - start[0], end[2] - start[2]))
        state = self._state_for(prim_path)
        if not relocate_agent(prim_path, start, yaw, swap_usd=state.passer_recycle):
            return False
        state.facing_yaw = yaw
        state.passer_recycle = True
        return self._apply_walk(
            prim_path,
            path,
            on_done=lambda p=prim_path: self._on_passer_arrived(p),
            lock_ground=True,
        )

    def _park_on_floor(self, prim_path: str, origin: Vec3, mesh, scale: float) -> None:
        import carb

        max_dy, max_xz = floor_snap_limits(scale)
        floor = snap_navmesh(
            mesh,
            carb.Float3(float(origin[0]), float(origin[1]), float(origin[2])),
            max_dy=max_dy,
            max_xz=max_xz,
        )
        if floor is None:
            return
        relocate_agent(prim_path, floor, 0.0, swap_usd=False)

    def prepare_find_seats(self, count: int) -> None:
        from younite.navmesh_route_extension.services.kit_services.seat_lookup import list_seat_ids

        ids = list_seat_ids(list(FIND_SEAT_SECTIONS), available_only=True)
        self._seat_pool.load(ids)
        self._seat_stagger = 0
        print(f"{LOG_TAG} find-seat pool {len(self._seat_pool.items)} (need {count})")

    def start_find_seat(self, prim_path: str) -> bool:
        from younite.navmesh_route_extension.services.kit_services.seat_lookup import get_seat_position

        if not self._seat_pool.items:
            self.prepare_find_seats(1)
        seat_id = self._seat_pool.pop_unique()
        if not seat_id:
            return False
        pos = get_seat_position(seat_id)
        if pos is None:
            return False
        state = self._state_for(prim_path)
        state.pending_dest = pos
        state.pending_section = str(seat_id).split("-", 1)[0].upper()
        state.delay_s = self._seat_stagger * FIND_SEAT_STAGGER_S
        self._seat_stagger += 1
        self._ensure_ticking()
        print(f"{LOG_TAG} find seat {prim_path} -> {seat_id}")
        if state.delay_s <= 0.0:
            return self._begin_seat_walk(prim_path)
        return True

    def prepare_find_toilets(self, count: int) -> None:
        self._toilet_pool.load(list_toilet_paths())
        print(f"{LOG_TAG} find-toilet pool {len(self._toilet_pool.items)} (need {count})")

    def start_find_toilet(self, prim_path: str, on_done=None) -> bool:
        if not self._toilet_pool.items:
            self.prepare_find_toilets(1)
        dest = self._toilet_pool.next_cycle()
        if not dest:
            return False
        print(f"{LOG_TAG} find toilet {prim_path} -> {dest}")
        return self.start_walk(prim_path, dest, on_done=on_done)

    def start_find_exit(self, prim_path: str, on_done=None) -> bool:
        dest = self._pick_nearby_exit(prim_path)
        if not dest:
            return False
        print(f"{LOG_TAG} find exit {prim_path} -> {dest}")
        return self.start_walk(prim_path, dest, on_done=on_done)

    def _pick_nearby_exit(self, prim_path: str) -> Optional[str]:
        import omni.usd

        paths = list_exit_paths()
        if not paths:
            return None
        stage = omni.usd.get_context().get_stage()
        if not stage:
            return random.choice(paths)
        agent = stage.GetPrimAtPath(prim_path)
        origin = self._world_pos(agent) if agent and agent.IsValid() else None
        if origin is None:
            return random.choice(paths)
        scored: List[tuple[float, str]] = []
        for path in paths:
            prim = stage.GetPrimAtPath(path)
            pos = self._world_pos(prim) if prim and prim.IsValid() else None
            if pos is None:
                continue
            dx = pos[0] - origin[0]
            dz = pos[2] - origin[2]
            scored.append((dx * dx + dz * dz, path))
        if not scored:
            return None
        scored.sort()
        nearby = [path for _, path in scored[:FIND_EXIT_NEARBY]]
        return random.choice(nearby)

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
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            return False
        current = self._world_pos(prim)
        if current is None:
            return False

        mesh = navmesh_handle()
        origin = carb.Float3(current[0], current[1], current[2])
        dest = None
        if world_dest is not None:
            dest = snap_or_keep(mesh, carb.Float3(world_dest[0], world_dest[1], world_dest[2]))
        elif destination:
            dest_prim = stage.GetPrimAtPath(destination)
            if dest_prim and dest_prim.IsValid():
                pos = self._world_pos(dest_prim)
                if pos is not None:
                    dest = snap_or_keep(mesh, carb.Float3(pos[0], pos[1], pos[2]))
        if dest is None:
            scale = units_resolve_scale(stage)
            dest = snap_or_keep(mesh, offset_xz(origin, WALK_DISTANCE_M * scale))
        origin_snap = snap_or_keep(mesh, origin)
        waypoints = shortest_navmesh(mesh, origin_snap, dest) or [
            (float(origin.x), float(origin.y), float(origin.z)),
            (float(dest.x), float(dest.y), float(dest.z)),
        ]
        return self._apply_walk(prim_path, waypoints, on_done)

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

    def _apply_walk(self, prim_path: str, waypoints: List[Vec3], on_done=None, *, lock_ground: bool = False) -> bool:
        if len(waypoints) < 2:
            return False
        state = self._state_for(prim_path)
        state.clip_hold_s = 0.0
        state.clip_id = "walk"
        state.on_action_done = on_done
        state.mover.set_waypoints(waypoints, state.facing_yaw, lock_ground=lock_ground)
        self._ensure_ticking()
        print(f"{LOG_TAG} WalkTo {prim_path} ({len(waypoints)} pts)")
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
        origin = snap_or_keep(mesh, carb.Float3(current[0], current[1], current[2]))
        dest = snap_or_keep(mesh, carb.Float3(dest_xyz[0], dest_xyz[1], dest_xyz[2]))

        vias: List[Vec3] = []
        try:
            from younite.navmesh_route_extension.services.kit_services.navigation_graph.graph_route import (
                plan_route_vias,
            )

            vias = plan_route_vias(
                (float(origin.x), float(origin.y), float(origin.z)),
                (float(dest.x), float(dest.y), float(dest.z)),
                corridor_section=section or None,
                prune_from=(
                    float(origin.x),
                    float(origin.y),
                    float(origin.z),
                ),
                prune_to=(float(dest.x), float(dest.y), float(dest.z)),
            ) or []
        except Exception as exc:
            print(f"{LOG_TAG} seat corridor plan failed: {exc}")

        waypoints = self._stitch_navmesh_chain(mesh, origin, dest, vias)
        return self._apply_walk(prim_path, waypoints)

    @staticmethod
    def _jitter_corridor_via(mesh, point, scale: float):
        radius = CORRIDOR_JITTER_M * scale * math.sqrt(random.random())
        return snap_or_keep(mesh, offset_xz(point, radius))

    @staticmethod
    def _stitch_navmesh_chain(mesh, origin, dest, vias: List[Vec3]) -> List[Vec3]:
        import carb
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        scale = units_resolve_scale(stage) if stage else 1.0
        waypoints: List[Vec3] = []
        prev = origin
        via_count = len(vias)
        chain = list(vias) + [(float(dest.x), float(dest.y), float(dest.z))]
        for i, nxt in enumerate(chain):
            nxt_pt = snap_or_keep(mesh, carb.Float3(nxt[0], nxt[1], nxt[2]))
            if i < via_count:
                nxt_pt = AgentActionService._jitter_corridor_via(mesh, nxt_pt, scale)
            leg = shortest_navmesh(mesh, prev, nxt_pt) or [
                (float(prev.x), float(prev.y), float(prev.z)),
                (float(nxt_pt.x), float(nxt_pt.y), float(nxt_pt.z)),
            ]
            waypoints.extend(leg[1:] if waypoints else leg)
            prev = nxt_pt
        return waypoints

    def _crowd_anchor(self, fallback: Vec3) -> Vec3:
        return self._player_origin() or fallback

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
        origin = snap_or_keep(
            mesh,
            carb.Float3(float(anchor[0]), float(anchor[1]), float(anchor[2])),
        )
        dest = None
        min_step_sq = CROWD_MIN_STEP_CM * CROWD_MIN_STEP_CM
        for _ in range(CROWD_SNAP_TRIES):
            radius = random.uniform(CROWD_RADIUS_MIN_M, CROWD_RADIUS_MAX_M) * scale
            snapped = snap_or_keep(mesh, offset_xz(origin, radius))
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
        self._state_for(prim_path).delay_s = random.uniform(CROWD_IDLE_MIN_S, CROWD_IDLE_MAX_S)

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
                observer_name="younite.people_agents_extension/update",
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
            self._forget_agent(path)
        self._publish_bubbles()

    def _tick_delay(self, state: _AgentState, dt: float) -> bool:
        if state.delay_s > 0.0:
            state.delay_s = max(0.0, state.delay_s - dt)
        return state.delay_s <= 0.0

    def _is_idle(self, state: _AgentState) -> bool:
        return not state.mover.is_active and state.clip_hold_s <= 0.0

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

        if state.prim_path in self._crowd and self._is_idle(state):
            if self._tick_delay(state, dt) and not state.mover.is_active:
                if not self._begin_crowd_leg(state.prim_path):
                    state.delay_s = CROWD_FALLBACK_IDLE_S

        if state.prim_path in self._passers and self._is_idle(state):
            if self._tick_delay(state, dt) and not state.mover.is_active:
                if not self._begin_passer_leg(state.prim_path):
                    state.delay_s = SIM_FALLBACK_IDLE_S

        if state.pending_dest is not None and self._is_idle(state):
            if self._tick_delay(state, dt) and state.pending_dest is not None:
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

            dispatch_to_events2("peopleAgentsBubbles", {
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
    def _viewport_resolution(viewport_api) -> Optional[tuple[int, int]]:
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
    def _world_to_screen(world: Vec3, viewport_api, usd_context) -> tuple[Optional[tuple[int, int]], bool]:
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
