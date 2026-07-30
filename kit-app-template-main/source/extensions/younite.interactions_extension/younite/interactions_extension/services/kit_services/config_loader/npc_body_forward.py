"""NPC body-forward convention — one knob for spawn + face-player on the scene anchor.

Scene anchors carry a pure Y-yaw op — ``xformOp:rotateXYZ`` (standard, shared with
spawn points / CMS placements; ``xformOp:orient`` is still accepted as a legacy
fallback) — with RotationService assuming **+Z** is the logical forward for yaw
math. The **visible** character may face **−Z** when the payload applies a 180°
correction (e.g. Blender Z-up wrappers). ``npcConfig``
uses ``npcSpawnForwardLocalZ`` (±1) to mean "which local axis the **body** faces":

  ``+1`` — Saga / RPM style (body forward = anchor +Z); default spawn and face-player.
  ``-1`` — body forward = anchor −Z; spawn along −Z and +180° face-player offset.

Optional ``facePlayerYawOffsetDeg`` overrides the derived face-player offset only.
"""
from __future__ import annotations


def npc_body_forward_local_z(npc_cfg: dict) -> float:
    try:
        z = float(npc_cfg.get("npcSpawnForwardLocalZ", 1.0) or 1.0)
    except (TypeError, ValueError):
        z = 1.0
    return -1.0 if z < 0.0 else 1.0


def npc_face_player_yaw_offset_deg(npc_cfg: dict) -> float:
    if "facePlayerYawOffsetDeg" in npc_cfg:
        try:
            return float(npc_cfg["facePlayerYawOffsetDeg"])
        except (TypeError, ValueError):
            pass
    return 180.0 if npc_body_forward_local_z(npc_cfg) < 0.0 else 0.0
