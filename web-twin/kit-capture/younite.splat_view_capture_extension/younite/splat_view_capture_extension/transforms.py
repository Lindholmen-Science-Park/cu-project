"""USD row-vector camera xform → nerfstudio OpenGL camera-to-world (metres)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

from .poses import EYE_HEIGHT_CM, aabb_from_spawns

USD_METERS_PER_UNIT = 0.01


def camera_basis_rows(yaw_deg: float, pitch_deg: float) -> Tuple[Tuple[float, float, float], Tuple[float, float, float], Tuple[float, float, float]]:
    """Right / up / back rows — same R_X(pitch)×R_Y(yaw) as camera-placement.mdc."""
    yaw = math.radians(yaw_deg)
    pitch = math.radians(pitch_deg)
    cy, sy = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    right = (cy, 0.0, -sy)
    up = (sp * sy, cp, sp * cy)
    back = (cp * sy, -sp, cp * cy)
    return right, up, back


def opengl_c2w_meters(x_cm: float, y_cm: float, z_cm: float, yaw_deg: float, pitch_deg: float) -> List[List[float]]:
    right, up, back = camera_basis_rows(yaw_deg, pitch_deg)
    tx, ty, tz = x_cm * USD_METERS_PER_UNIT, y_cm * USD_METERS_PER_UNIT, z_cm * USD_METERS_PER_UNIT
    return [
        [right[0], up[0], back[0], tx],
        [right[1], up[1], back[1], ty],
        [right[2], up[2], back[2], tz],
        [0.0, 0.0, 0.0, 1.0],
    ]


def focals_from_fov(height_px: int, fov_y_deg: float) -> Tuple[float, float]:
    fl_y = 0.5 * height_px / math.tan(math.radians(max(fov_y_deg, 0.1)) / 2.0)
    return fl_y, fl_y


def write_transforms_json(
    path: Path,
    *,
    width: int,
    height: int,
    fl_x: float,
    fl_y: float,
    frames: Sequence[Dict[str, Any]],
) -> None:
    payload = {
        "camera_model": "OPENCV",
        "w": width,
        "h": height,
        "fl_x": fl_x,
        "fl_y": fl_y,
        "cx": width * 0.5,
        "cy": height * 0.5,
        "aabb_scale": 16,
        "frames": list(frames),
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def write_frame_md(path: Path, *, output_dir: Path, pose_count: int, width: int, height: int) -> None:
    mins, maxs = aabb_from_spawns()
    path.write_text(
        "\n".join(
            [
                "# Foyer splat capture frame",
                "",
                "- **Units in transforms.json:** metres (`USD cm * 0.01`)",
                "- **Axes:** Y-up, +X east, −Z north (same as Web Twin bowl / USD)",
                "- **Camera:** OpenGL look −Z; `transform_matrix` is camera-to-world, translation in the last column",
                "- **LOD:** stadium `full` (do not capture `light` — interiors are deactivated)",
                f"- **Eye height:** {EYE_HEIGHT_CM:.0f} cm above spawn floor Y (`cu-camera-height` default 1m70)",
                f"- **AABB cm (spawns + margin):** min {mins} max {maxs}",
                f"- **Views:** {pose_count}",
                f"- **Resolution:** {width}×{height}",
                f"- **Output:** `{output_dir}`",
                "",
                "Train with known poses — do not run COLMAP. See `web-twin/docs/FOYER_SPLAT.md`.",
                "",
            ]
        ),
        encoding="utf-8",
    )
