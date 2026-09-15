"""NPC body-forward — spawn + face-player on the scene **wrapper**.

Scene anchors carry a pure Y-yaw op — ``xformOp:rotateXYZ`` (standard, shared with
spawn points / CMS placements; ``xformOp:orient`` is still accepted as a legacy
fallback) — with RotationService assuming **+Z** is the look-at forward.

CMS ``modelRotation`` / ``avatarMountRotateYDeg`` stay on session ``AvatarModel``
(one Euler; never a later ``rotateY`` after −90 X). They are **not** a wrapper
rest rotate. Mesh yaw near 180° means the visual faces wrapper **−Z**, so spawn
and the face-player offset follow −Z / +180° (meet in front, click looks at the
face). Mesh yaw near 0° stays on wrapper +Z.

``npcSpawnForwardLocalZ`` (±1) is an explicit override of that derived axis.
Optional ``facePlayerYawOffsetDeg`` overrides only the click yaw.
"""
from __future__ import annotations


def _wrap_signed_deg(degrees: float) -> float:
    x = (float(degrees) + 180.0) % 360.0 - 180.0
    if x <= -180.0:
        x += 360.0
    return x


def _mesh_facing_yaw_deg(npc_cfg: dict) -> float:
    yaw = 0.0
    mr = npc_cfg.get("modelRotation")
    if isinstance(mr, (list, tuple)) and len(mr) >= 2:
        try:
            yaw += float(mr[1])
        except (TypeError, ValueError):
            pass
    try:
        yaw += float(npc_cfg.get("avatarMountRotateYDeg", 0.0) or 0.0)
    except (TypeError, ValueError):
        pass
    return _wrap_signed_deg(yaw)


def npc_body_forward_local_z(npc_cfg: dict) -> float:
    if "npcSpawnForwardLocalZ" in npc_cfg:
        try:
            z = float(npc_cfg.get("npcSpawnForwardLocalZ") or 1.0)
        except (TypeError, ValueError):
            z = 1.0
        return -1.0 if z < 0.0 else 1.0
    return -1.0 if abs(_mesh_facing_yaw_deg(npc_cfg)) >= 90.0 else 1.0


def npc_face_player_yaw_offset_deg(npc_cfg: dict) -> float:
    if "facePlayerYawOffsetDeg" in npc_cfg:
        try:
            return float(npc_cfg["facePlayerYawOffsetDeg"])
        except (TypeError, ValueError):
            pass
    return 180.0 if npc_body_forward_local_z(npc_cfg) < 0.0 else 0.0
