"""Dev people agents: Isaac meshes, NavMesh walk, LLM-shaped primitives."""
from __future__ import annotations

from typing import List, Optional, Tuple

import omni.ext

from .agent_actions import AgentActionService
from .constants import LOG_TAG
from .spawn_service import MAX_AGENTS, despawn_all, spawn_visual_agents


def _spawn_count(payload: dict) -> int:
    try:
        count = int(payload.get("count", payload.get("agents", 3)))
    except (TypeError, ValueError):
        count = 3
    return max(1, min(MAX_AGENTS, count))


def _command_from_payload(payload: dict) -> tuple[str, Optional[List[str]]]:
    text = str(payload.get("text") or payload.get("command") or "").strip()
    alias = text.lower()
    if alias in ("talk", "animate"):
        text = "animate talk"
    elif alias == "say":
        extra = str(payload.get("message") or "Hello").strip() or "Hello"
        text = f"say {extra}"
    raw_names = payload.get("agents")
    if raw_names is None:
        raw_names = payload.get("characters")
    names = None
    if isinstance(raw_names, list):
        names = [str(n).strip() for n in raw_names if str(n).strip()]
    return text, names


class PeopleAgentsExtension(omni.ext.IExt):

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._spawned = 0
        self._actions = AgentActionService()

        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import (
                normalize_event_payload,
                dispatch_to_events2,
            )

            ed = carb.eventdispatcher.get_eventdispatcher()

            def _observe(event_name, handler):
                try:
                    kit_app.register_event_alias(
                        carb.events.type_from_string(event_name), event_name
                    )
                except Exception:
                    pass
                self._subs.append(
                    ed.observe_event(
                        observer_name=f"younite.people_agents_extension/{event_name}",
                        event_name=event_name,
                        on_event=handler,
                        order=0,
                    )
                )

            def _on_agent_chat(speaker: str, text: str) -> None:
                dispatch_to_events2("peopleAgentsChat", {
                    "speaker": speaker or "Agent",
                    "text": text or "",
                })

            self._actions.set_chat_handler(_on_agent_chat)
            self._actions.set_player_locator(self._get_player_position)
            self._actions.set_player_forward(self._get_player_forward_xz)

            def _on_spawn(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                count = _spawn_count(payload)
                origin = self._get_player_position()
                try:
                    if self._actions.is_simulating:
                        self._actions.stop_all()
                        despawn_all()
                        self._spawned = 0
                    added = spawn_visual_agents(count, origin)
                    self._spawned += added
                    self._actions.prepare_agents()
                    print(f"{LOG_TAG} spawned {added} (total {self._spawned})")
                    dispatch_to_events2(
                        "peopleAgentsStatus",
                        self._actions.status_payload(self._spawned),
                    )
                except Exception as exc:
                    print(f"{LOG_TAG} spawn failed: {exc}")
                    import traceback
                    traceback.print_exc()
                    dispatch_to_events2(
                        "peopleAgentsStatus",
                        self._actions.status_payload(self._spawned, error=str(exc)),
                    )

            def _on_despawn(evt):
                try:
                    self._actions.stop_all()
                    despawn_all()
                    self._spawned = 0
                    dispatch_to_events2(
                        "peopleAgentsStatus",
                        self._actions.status_payload(0),
                    )
                    print(f"{LOG_TAG} despawned agents")
                except Exception as ext_exc:
                    print(f"{LOG_TAG} despawn failed: {ext_exc}")

            def _on_simulate(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                enabled = payload.get("enabled")
                if enabled is None:
                    enabled = payload.get("active", True)
                if not bool(enabled):
                    try:
                        self._actions.stop_all()
                        despawn_all()
                        self._spawned = 0
                        dispatch_to_events2(
                            "peopleAgentsStatus",
                            self._actions.status_payload(0),
                        )
                        print(f"{LOG_TAG} simulate crowd off")
                    except Exception as exc:
                        print(f"{LOG_TAG} simulate off failed: {exc}")
                    return
                count = _spawn_count(payload)
                origin = self._get_player_position()
                try:
                    if self._actions.is_simulating:
                        self._spawned = self._actions.resize_passersby(count, origin)
                        print(f"{LOG_TAG} simulate crowd resize ({self._spawned})")
                        dispatch_to_events2(
                            "peopleAgentsStatus",
                            self._actions.status_payload(self._spawned, last_reply="simulate crowd"),
                        )
                        return
                    self._actions.stop_all()
                    despawn_all()
                    added = spawn_visual_agents(count, origin, clustered=True)
                    self._spawned = added
                    self._actions.prepare_agents()
                    self._actions.start_passersby()
                    print(f"{LOG_TAG} simulate crowd on ({added})")
                    dispatch_to_events2(
                        "peopleAgentsStatus",
                        self._actions.status_payload(self._spawned, last_reply="simulate crowd"),
                    )
                except Exception as exc:
                    print(f"{LOG_TAG} simulate crowd failed: {exc}")
                    import traceback
                    traceback.print_exc()
                    dispatch_to_events2(
                        "peopleAgentsStatus",
                        self._actions.status_payload(self._spawned, error=str(exc)),
                    )

            def _on_command(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                text, names = _command_from_payload(payload)
                if not text:
                    return
                try:
                    self._actions.dispatch_user_chat("Stream", text, names)
                    print(f"{LOG_TAG} command: {text}")
                    dispatch_to_events2(
                        "peopleAgentsStatus",
                        self._actions.status_payload(self._spawned, last_reply=text),
                    )
                except Exception as exc:
                    print(f"{LOG_TAG} command failed: {exc}")
                    import traceback
                    traceback.print_exc()
                    dispatch_to_events2(
                        "peopleAgentsStatus",
                        self._actions.status_payload(self._spawned, error=str(exc)),
                    )

            _observe("peopleAgentsSpawn", _on_spawn)
            _observe("peopleAgentsDespawn", _on_despawn)
            _observe("peopleAgentsSimulate", _on_simulate)
            _observe("peopleAgentsCommand", _on_command)
            print(f"{LOG_TAG} extension started ({ext_id})")
        except Exception as exc:
            print(f"{LOG_TAG} subscribe failed: {exc}")

    def on_shutdown(self):
        try:
            self._actions.shutdown()
        except Exception:
            pass
        try:
            despawn_all()
        except Exception:
            pass
        self._subs.clear()

    @staticmethod
    def _get_player_forward_xz() -> Optional[Tuple[float, float]]:
        try:
            from younite.usd_viewer_player_core_extension import extension as _pc

            inst = getattr(_pc, "_instance", None)
            if not inst:
                return None
            pls = inst.get_player_location_service()
            if pls:
                fwd = pls.get_player_forward()
                if fwd and len(fwd) >= 3:
                    fx, fz = float(fwd[0]), float(fwd[2])
                    length = (fx * fx + fz * fz) ** 0.5
                    if length > 1e-4:
                        return (fx / length, fz / length)
        except Exception:
            pass
        return None

    @staticmethod
    def _get_player_position() -> Optional[Tuple[float, float, float]]:
        try:
            from younite.usd_viewer_player_core_extension import extension as _pc

            inst = getattr(_pc, "_instance", None)
            if not inst:
                return None

            pls = inst.get_player_location_service()
            if pls:
                pos = pls.get_player_world_position()
                if pos and len(pos) >= 3:
                    return (float(pos[0]), float(pos[1]), float(pos[2]))

            player_path = getattr(inst, "_player_character_path", None) or "/World/PlayerCharacter"
            import omni.usd
            from pxr import Usd, UsdGeom

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return None
            prim = stage.GetPrimAtPath(player_path)
            if not prim or not prim.IsValid():
                return None
            cache = UsdGeom.XformCache(Usd.TimeCode.Default())
            translation = cache.GetLocalToWorldTransform(prim).ExtractTranslation()
            return (float(translation[0]), float(translation[1]), float(translation[2]))
        except Exception as exc:
            print(f"{LOG_TAG} player position lookup failed: {exc}")
            return None
