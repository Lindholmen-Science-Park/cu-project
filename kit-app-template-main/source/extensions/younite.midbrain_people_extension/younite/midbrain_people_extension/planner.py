"""Offline command planner with Midbrain-compatible primitive names.

An LLM planner can call the same methods on each agent (WalkTo, PlayAnimation,
ChatTo, Sit, PushButton, PickUp, Drop). Offline mode maps tester chat to those
calls so we can wire BYOK / hosted later without changing locomotion.
"""
from __future__ import annotations

import functools
import inspect
from typing import Callable, List, Optional, Tuple


ParsedCommand = Tuple[Optional[str], List[str], str]

HELP_MESSAGE = (
    "Commands: help, walk, walk to <saga|oliv|vera|kiosk|Character_N>, "
    "crowd, find seat, find toilet, find emergency exit, "
    "animate <talk|phone|look|perform|guard>, "
    "say <message>, or tell <name> <message>."
)

ANIMATIONS = {
    "talk": "Talk",
    "phone": "TalkPhone",
    "look": "LookingStand",
    "perform": "StreetPerformerM",
    "guard": "TrafficGuardM",
}

CROWD_COMMANDS = frozenset({"crowd", "crowd behavior", "wander"})
FIND_SEAT_COMMANDS = frozenset({"find seat", "findseat", "find-seat"})
FIND_TOILET_COMMANDS = frozenset({
    "find toilet",
    "findtoilet",
    "find-toilet",
    "find toilets",
    "walk to toilet",
    "walk to toilets",
})
FIND_EXIT_COMMANDS = frozenset({
    "find emergency exit",
    "find emergency exits",
    "find exit",
    "find exits",
    "find-exit",
    "findexit",
})
CHAT_PREFIXES = (("tell ", 5), ("say to ", 7), ("chat to ", 8))


def primitive(func):
    """Mark an agent method as an LLM-callable action."""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)

    setattr(wrapper, "__is_primitive", True)
    return wrapper


def parse_offline_command(message: str) -> ParsedCommand:
    text = (message or "").strip()
    lowered = text.lower()

    if lowered in ("help", "?"):
        return None, [], HELP_MESSAGE
    if lowered == "walk":
        return "WalkTo", [], "Walking to a random point."
    if lowered in CROWD_COMMANDS:
        return "CrowdWander", [], "Wandering around the player."
    if lowered in FIND_SEAT_COMMANDS:
        return "FindSeat", [], "Walking to a seat in section A or U."
    if lowered in FIND_TOILET_COMMANDS:
        return "FindToilet", [], "Walking to a toilet."
    if lowered in FIND_EXIT_COMMANDS:
        return "FindEmergencyExit", [], "Walking to a nearby emergency exit."

    if lowered.startswith("walk to ") or lowered.startswith("walk "):
        destination = text[8:].strip() if lowered.startswith("walk to ") else text[5:].strip()
        if destination and destination.lower() not in ("to",):
            return "WalkTo", [destination], f"Walking to {destination}."

    if lowered.startswith("animate "):
        requested = lowered[8:].strip()
        animation = ANIMATIONS.get(requested)
        if animation:
            return "PlayAnimation", [animation], f"Playing the {requested} animation."
        return None, [], HELP_MESSAGE

    directed = ""
    for prefix, skip in CHAT_PREFIXES:
        if lowered.startswith(prefix):
            directed = text[skip:].strip()
            break
    if directed:
        person, _, spoken = directed.partition(" ")
        person = person.strip()
        spoken = spoken.strip()
        if person and spoken:
            return "ChatTo", [person, spoken], f"Saying to {person}: {spoken}"

    if lowered.startswith("say ") and (reply := text[4:].strip()):
        return "ChatTo", ["User", reply], f'Saying "{reply}".'

    return None, [], HELP_MESSAGE


class OfflinePlanner:
    """Deterministic planner: chat → one primitive, wait for complete/fail."""

    def __init__(self, botname: str, primitives_class: object) -> None:
        self.botname = botname
        self._agent = primitives_class
        self._methods = {}
        for name, method in inspect.getmembers(primitives_class, predicate=callable):
            marker = getattr(method, "__is_primitive", False) or getattr(
                getattr(method, "__func__", None), "__is_primitive", False
            )
            if marker:
                self._methods[name] = method
        self._on_chat: List[Callable[[str, str, str], None]] = []
        self._curr: Optional[str] = None

    def start(self) -> None:
        pass

    def stop(self) -> None:
        self._curr = None

    def register_on_chat_cb(self, observer: Callable[[str, str, str], None]) -> None:
        self._on_chat.append(observer)

    def send_env(self, env: str) -> None:
        self._environment = env

    def on_update(self, dt: float) -> None:
        pass

    @property
    def is_ongoing_primitive(self) -> bool:
        return self._curr is not None

    def send_chat_to_agent(self, from_: str, message: str) -> None:
        primitive_name, args, response = parse_offline_command(message)
        if primitive_name is None:
            self._reply(from_, response)
            return
        if self._curr is not None:
            self._reply(from_, "I am busy. Try the command again when the current action finishes.")
            return
        method = self._methods.get(primitive_name)
        if method is None:
            self._reply(from_, f"Unknown action {primitive_name}.")
            return
        self._curr = primitive_name
        try:
            method(*args)
        except Exception as exc:
            self.primitive_failed(str(exc))
            return
        self._reply(from_, response)

    def primitive_complete(self) -> None:
        self._curr = None

    def primitive_failed(self, reason: str) -> None:
        self._curr = None
        self._reply("User", reason)

    def _reply(self, to: str, message: str) -> None:
        for observer in self._on_chat:
            observer(self.botname, to, message)
