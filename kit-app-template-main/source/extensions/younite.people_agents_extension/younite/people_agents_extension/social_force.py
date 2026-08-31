"""Helbing social-force steering for people agents.

Y-up / cm stage: callers pass XZ in centimetres and cm/s. The solver converts
to metres, applies published-scale forces, and returns cm/s. No Omniverse
imports — keep this file unit-testable.

Ped–ped plus optional moving obstacles (the player). No PhysX sweeps, no
group coherence / gaze (those need explicit group membership).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Sequence, Tuple

from .constants import (
    SFM_A,
    SFM_AGENT_RADIUS_M,
    SFM_B,
    SFM_BEHIND_WEIGHT,
    SFM_CLOSING,
    SFM_MAX_LATERAL,
    SFM_MIN_FORWARD,
    SFM_NEIGHBOR_RANGE_M,
    SFM_PLAYER_FACTOR,
    SFM_PUSH_THROUGH,
    SFM_SAME_DIR_WEIGHT,
    SFM_SIDE_BIAS,
    SFM_SOCIAL_FACTOR,
    SFM_TAU_S,
    SFM_YIELD_SPEED,
)

CM_TO_M = 0.01
M_TO_CM = 100.0
_GOAL_STOP_M = 0.10


@dataclass
class PedInput:
    ped_id: str
    x: float
    z: float
    vx: float
    vz: float
    goal_x: float
    goal_z: float
    max_speed: float
    mobile: bool
    pass_sign: float = 1.0
    stuck: bool = False
    blocked_by_player: bool = False
    blocked_by_wall: bool = False


@dataclass
class ObstacleInput:
    x: float
    z: float
    vx: float
    vz: float
    radius_m: float


def _normalize(vecs):
    import numpy as np

    norms = np.linalg.norm(vecs, axis=-1)
    scale = np.expand_dims(norms, -1)
    unit = np.divide(vecs, scale, out=np.zeros_like(vecs), where=scale > 1e-12)
    return unit, norms


def _left_normal(vecs):
    import numpy as np

    return np.stack((-vecs[..., 1], vecs[..., 0]), axis=-1)


def _helbing_repulsion(pos_diff, vel_diff, radius_sum, factor: float, range_m: float):
    """Helbing 1995 radial repulsion + closing anticipation + right-hand bias.

    pos_diff[..., 2] is from the other body to this one (self - other).
    """
    import numpy as np

    normal, dist = _normalize(pos_diff)
    too_far = dist > range_m
    closing = np.sum((-vel_diff) * normal, axis=-1)
    closing = np.maximum(closing, 0.0)
    mag = SFM_A * np.exp((radius_sum - dist) / max(SFM_B, 1e-4))
    mag = mag + SFM_CLOSING * closing
    side = _left_normal(normal)
    approaching = closing > 0.05
    force = (
        np.expand_dims(mag, -1) * normal
        + np.expand_dims(SFM_SIDE_BIAS * mag * approaching, -1) * side
    )
    force[too_far] = 0.0
    return force * factor


def compute_velocities(
    peds: Sequence[PedInput],
    obstacles: Sequence[ObstacleInput],
    dt: float,
) -> Dict[str, Tuple[float, float]]:
    """Return steered XZ velocity in cm/s for each mobile ped."""
    import numpy as np

    if not peds or dt <= 0.0:
        return {}

    n = len(peds)
    pos = np.array([(p.x * CM_TO_M, p.z * CM_TO_M) for p in peds], dtype=np.float64)
    vel = np.array([(p.vx * CM_TO_M, p.vz * CM_TO_M) for p in peds], dtype=np.float64)
    goal = np.array([(p.goal_x * CM_TO_M, p.goal_z * CM_TO_M) for p in peds], dtype=np.float64)
    max_speed = np.array([p.max_speed * CM_TO_M for p in peds], dtype=np.float64)
    mobile = np.array([p.mobile for p in peds], dtype=bool)
    max_speed = np.where(mobile, max_speed, 0.0)

    goal_dir, goal_dist = _normalize(goal - pos)
    desired = goal_dir * np.expand_dims(max_speed, -1)
    desired[goal_dist < _GOAL_STOP_M] = 0.0
    desired[~mobile] = 0.0
    force = (desired - vel) / max(SFM_TAU_S, 1e-4)

    if n > 1:
        pos_diff = pos[:, None, :] - pos[None, :, :]
        vel_diff = vel[:, None, :] - vel[None, :, :]
        social = _helbing_repulsion(
            pos_diff,
            vel_diff,
            2.0 * SFM_AGENT_RADIUS_M,
            SFM_SOCIAL_FACTOR,
            SFM_NEIGHBOR_RANGE_M,
        )
        to_other = -pos_diff
        ahead = np.sum(to_other * np.expand_dims(goal_dir, 1), axis=-1)
        weight = np.where(ahead > 0.0, 1.0, SFM_BEHIND_WEIGHT)
        same = np.sum(goal_dir[:, None, :] * goal_dir[None, :, :], axis=-1)
        weight = np.where(same > 0.45, weight * SFM_SAME_DIR_WEIGHT, weight)
        social = social * np.expand_dims(weight, -1)
        social[np.eye(n, dtype=bool)] = 0.0
        force = force + np.sum(social, axis=1)

    if obstacles:
        obs_pos = np.array([(o.x * CM_TO_M, o.z * CM_TO_M) for o in obstacles], dtype=np.float64)
        obs_vel = np.array([(o.vx * CM_TO_M, o.vz * CM_TO_M) for o in obstacles], dtype=np.float64)
        obs_r = np.array([o.radius_m for o in obstacles], dtype=np.float64)
        pos_diff = pos[:, None, :] - obs_pos[None, :, :]
        vel_diff = vel[:, None, :] - obs_vel[None, :, :]
        obs_force = _helbing_repulsion(
            pos_diff,
            vel_diff,
            SFM_AGENT_RADIUS_M + obs_r[None, :],
            SFM_PLAYER_FACTOR,
            SFM_NEIGHBOR_RANGE_M,
        )
        force = force + np.sum(obs_force, axis=1)

    new_vel = vel + force * dt
    new_vel[~mobile] = 0.0
    new_vel = _apply_corridor(new_vel, desired, max_speed, peds)
    speed = np.linalg.norm(new_vel, axis=1)
    scale = np.ones(n, dtype=np.float64)
    over = (speed > max_speed) & (max_speed > 1e-8)
    scale[over] = max_speed[over] / np.maximum(speed[over], 1e-12)
    new_vel = new_vel * np.expand_dims(scale, -1)

    out: Dict[str, Tuple[float, float]] = {}
    for i, ped in enumerate(peds):
        if not ped.mobile:
            continue
        out[ped.ped_id] = (float(new_vel[i, 0] * M_TO_CM), float(new_vel[i, 1] * M_TO_CM))
    return out


def _apply_corridor(new_vel, desired, max_speed, peds: Sequence[PedInput]):
    """Keep motion along the polyline; do not add a perpetual side force (that orbits)."""
    import numpy as np

    des_dir, des_len = _normalize(desired)
    forward = np.sum(new_vel * des_dir, axis=1)
    lateral = new_vel - np.expand_dims(forward, -1) * des_dir
    lat_speed = np.linalg.norm(lateral, axis=1)
    for i, ped in enumerate(peds):
        if not ped.mobile or des_len[i] < 1e-4:
            continue
        cap = float(max_speed[i])
        if cap <= 1e-8:
            continue
        max_lat = (0.70 if (ped.blocked_by_player or ped.blocked_by_wall) else SFM_MAX_LATERAL) * cap
        if lat_speed[i] > max_lat and lat_speed[i] > 1e-8:
            lateral[i] = lateral[i] * (max_lat / lat_speed[i])
        if ped.blocked_by_wall:
            min_fwd = 0.0
            if float(forward[i]) < 0.0:
                forward[i] = 0.0
        elif ped.blocked_by_player:
            min_fwd = 0.0
        elif ped.stuck:
            if ped.pass_sign >= 0.0:
                min_fwd = SFM_PUSH_THROUGH * cap
                lateral[i] = lateral[i] * 0.25
            else:
                min_fwd = 0.0
                forward[i] = min(float(forward[i]), SFM_YIELD_SPEED * cap)
        else:
            min_fwd = SFM_MIN_FORWARD * cap
        forward[i] = max(float(forward[i]), min_fwd)
        new_vel[i] = des_dir[i] * forward[i] + lateral[i]
    return new_vel
