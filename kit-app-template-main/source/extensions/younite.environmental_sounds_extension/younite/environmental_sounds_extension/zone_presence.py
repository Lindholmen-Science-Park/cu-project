"""Kit-side console debug for LOS-driven environmental sound audibility."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple


def now_playing_log_signature(
    audibility: Optional[Dict[str, Dict[str, Any]]],
    *,
    player_pos: Optional[tuple] = None,
) -> Tuple[tuple, Optional[tuple]]:
    """Stable key for deduping console ``now playing`` lines."""
    if not audibility:
        active_sig: tuple = ()
    else:
        active = []
        for gid, entry in sorted(audibility.items()):
            if not isinstance(entry, dict):
                continue
            gain = float(entry.get("gain", 0.0))
            if gain <= 0.001:
                continue
            anchor = str(entry.get("anchorId", "")).strip()
            dist_cm = entry.get("distanceCm")
            dist_round = (
                round(float(dist_cm) / 100.0, 1)
                if isinstance(dist_cm, (int, float)) and float(dist_cm) > 0
                else None
            )
            active.append((gid, round(gain, 3), anchor, dist_round))
        active_sig = tuple(active)

    pos_sig = None
    if player_pos and len(player_pos) >= 3:
        pos_sig = (
            round(float(player_pos[0])),
            round(float(player_pos[1])),
            round(float(player_pos[2])),
        )
    return active_sig, pos_sig


def log_now_playing(
    audibility: Optional[Dict[str, Dict[str, Any]]],
    *,
    player_pos: Optional[tuple] = None,
) -> None:
    """Single-line console summary of audible zone beds.

    ``via <name>`` is the anchor suffix from ``environmental_sound_node_<group>_<name>``
    in ``environmental_sounds_layer.usda``. Audibility always requires PhysX line-of-sight.
    """
    pos_tag = ""
    if player_pos and len(player_pos) >= 3:
        pos_tag = f" @ ({float(player_pos[0]):.0f}, {float(player_pos[1]):.0f}, {float(player_pos[2]):.0f})"

    if not audibility:
        print(f"[environmental_sounds] now playing{pos_tag}: (none)")
        return

    active = [
        (gid, float(entry.get("gain", 0.0)))
        for gid, entry in sorted(audibility.items())
        if isinstance(entry, dict) and float(entry.get("gain", 0.0)) > 0.001
    ]
    if not active:
        print(f"[environmental_sounds] now playing{pos_tag}: (none)")
        return

    parts = []
    for gid, gain in active:
        entry = audibility.get(gid) or {}
        anchor = str(entry.get("anchorId", "")).strip()
        dist_cm = entry.get("distanceCm")
        anchor_s = f" via anchor '{anchor}'" if anchor else ""
        dist_s = ""
        if isinstance(dist_cm, (int, float)) and float(dist_cm) > 0:
            dist_s = f", {float(dist_cm) / 100.0:.1f}m"
        parts.append(f"{gid} ({gain:.3f}{anchor_s}{dist_s})")
    print(f"[environmental_sounds] now playing{pos_tag}: {', '.join(parts)}")
