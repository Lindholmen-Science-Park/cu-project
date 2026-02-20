"""
Heatmap visualization for camera data (GDPR-friendly).
- Uses detection messages only (array of humans per timestamp), no tracker IDs.
- Builds a 2D density grid with exponential decay and smooth Gaussian falloff.
- Uses displayColor primvar on a subdivided mesh (no texture files) for reliable updates.
- Same start/stop as sphere playback; runs alongside playback_runner.

Implementation: Subdivided grid mesh with vertex displayColor primvar.
This avoids texture caching issues in Omniverse - we write colors directly to USD.
See: https://openusd.org/dev/user_guides/primvars.html
"""

import json
from pathlib import Path
from collections import defaultdict
from typing import Optional, List, Any, Dict, Tuple
from datetime import datetime

import numpy as np

import omni.kit.app
import omni.usd
from pxr import Usd, UsdGeom, UsdShade, Sdf, Gf

# -----------------------------
# CONFIG
# -----------------------------
HEATMAP_GRID_W = 64
HEATMAP_GRID_H = 64
HEATMAP_FPS = 5.0
HEATMAP_DECAY = 0.92
HEATMAP_ADD_SCALE = 2.0
HEATMAP_GAUSSIAN_SIGMA = 1.5
SCALE = 1
BOUNDS_EXTENT = 200.0
HEATMAP_GAMMA = 0.6
HEATMAP_BG_BRIGHTNESS = 0.2
PLAY_EVERY_NTH = 1
PLANE_EXTENT = 50.0  # local space -50 to 50 in X and Z
FRAMES_PER_TICK = 4  # process multiple data frames per visual update to compensate for lower FPS


def _parse_message_ts_ms(msg: dict) -> Optional[int]:
    iso_ts = msg.get("timestamp", "")
    if not iso_ts:
        return None
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        return int(dt.timestamp() * 1000)
    except Exception:
        return None


def get_heatmap_prim_path(camera_id: str) -> str:
    return f"/World/{camera_id}_heatmap"


def find_heatmap_prim_path(stage, camera_id: str) -> Optional[str]:
    expected_name = f"{camera_id}_heatmap"
    world = stage.GetPrimAtPath("/World")
    if not world or not world.IsValid():
        return None
    for prim in Usd.PrimRange(world):
        if prim.GetName() == expected_name and prim.IsA(UsdGeom.Mesh):
            return str(prim.GetPath())
    return None


def load_detection_frames(json_path: str) -> Tuple[List[int], Dict[int, List[Tuple[float, float]]]]:
    p = Path(json_path)
    with p.open("r", encoding="utf-8") as f:
        messages = json.load(f)
    by_ts: Dict[int, List[Tuple[float, float]]] = defaultdict(list)
    for msg in messages:
        topic = msg.get("topic", "")
        if "dataq/detections/" not in topic:
            continue
        payload_parsed = msg.get("payload_parsed", {})
        detection_list = payload_parsed.get("list", [])
        if not isinstance(detection_list, list):
            continue
        msg_ts_ms = _parse_message_ts_ms(msg)
        if msg_ts_ms is None:
            continue
        for det in detection_list:
            if not isinstance(det, dict):
                continue
            if (
                det.get("class") != "Human"
                or det.get("ignore", False)
                or "x" not in det
                or "y" not in det
            ):
                continue
            try:
                x = float(det.get("x", 0.0))
                y = float(det.get("y", 0.0))
                by_ts[msg_ts_ms].append((x, y))
            except Exception:
                continue
    timestamps = sorted(by_ts.keys())
    print(f"[Heatmap] load_detection_frames: {len(timestamps)} frames")
    return timestamps, dict(by_ts)


def load_detection_frames_from_data(messages: List[Any]) -> Tuple[List[int], Dict[int, List[Tuple[float, float]]]]:
    by_ts: Dict[int, List[Tuple[float, float]]] = defaultdict(list)
    for msg in messages:
        topic = msg.get("topic", "")
        if "dataq/detections/" not in topic:
            continue
        payload_parsed = msg.get("payload_parsed", {})
        detection_list = payload_parsed.get("list", [])
        if not isinstance(detection_list, list):
            continue
        msg_ts_ms = _parse_message_ts_ms(msg)
        if msg_ts_ms is None:
            continue
        for det in detection_list:
            if not isinstance(det, dict):
                continue
            if (
                det.get("class") != "Human"
                or det.get("ignore", False)
                or "x" not in det
                or "y" not in det
            ):
                continue
            try:
                x = float(det.get("x", 0.0))
                y = float(det.get("y", 0.0))
                by_ts[msg_ts_ms].append((x, y))
            except Exception:
                continue
    return sorted(by_ts.keys()), dict(by_ts)


def _focal_point_from_detections(frames: Dict[int, List[Tuple[float, float]]]) -> Tuple[float, float]:
    all_xy = []
    for pts in frames.values():
        all_xy.extend(pts)
    if not all_xy:
        return (0.0, 0.0)
    sum_x = sum(p[0] for p in all_xy)
    sum_y = sum(p[1] for p in all_xy)
    return (sum_x / len(all_xy), sum_y / len(all_xy))


def _bounds_from_detections(
    frames: Dict[int, List[Tuple[float, float]]],
    focal: Tuple[float, float],
) -> Tuple[float, float, float, float]:
    all_rx = []
    all_ry = []
    for pts in frames.values():
        for (x, y) in pts:
            all_rx.append((x - focal[0]) * SCALE)
            all_ry.append((y - focal[1]) * SCALE)
    if not all_rx:
        return (-BOUNDS_EXTENT, BOUNDS_EXTENT, -BOUNDS_EXTENT, BOUNDS_EXTENT)
    min_rx, max_rx = min(all_rx), max(all_rx)
    min_ry, max_ry = min(all_ry), max(all_ry)
    pad_x = max(15.0, (max_rx - min_rx) * 0.15)
    pad_y = max(15.0, (max_ry - min_ry) * 0.15)
    return (min_rx - pad_x, max_rx + pad_x, min_ry - pad_y, max_ry + pad_y)


def _gaussian_kernel(sigma: float, half_size: int) -> np.ndarray:
    ax = np.arange(-half_size, half_size + 1, dtype=np.float64)
    gx = np.exp(-0.5 * (ax / sigma) ** 2)
    g = gx[:, None] * gx[None, :]
    return g / g.sum()


_cached_kernel: Optional[np.ndarray] = None
_cached_kernel_sigma: Optional[float] = None


def _get_cached_kernel(sigma: float) -> np.ndarray:
    global _cached_kernel, _cached_kernel_sigma
    if _cached_kernel is not None and _cached_kernel_sigma == sigma:
        return _cached_kernel
    half = max(2, int(sigma * 3))
    _cached_kernel = _gaussian_kernel(sigma, half)
    _cached_kernel_sigma = sigma
    return _cached_kernel


def _add_detections_to_grid(
    grid: np.ndarray,
    points: List[Tuple[float, float]],
    focal: Tuple[float, float],
    bounds: Tuple[float, float, float, float],
    add_scale: float,
    sigma: float,
) -> None:
    min_rx, max_rx, min_ry, max_ry = bounds
    span_x = max(max_rx - min_rx, 1.0)
    span_y = max(max_ry - min_ry, 1.0)
    w, h = grid.shape[0], grid.shape[1]
    kernel = _get_cached_kernel(sigma)
    kh, kw = kernel.shape
    for (x, y) in points:
        rx = (x - focal[0]) * SCALE
        ry = (y - focal[1]) * SCALE
        u = (rx - min_rx) / span_x
        v = (ry - min_ry) / span_y
        if u < 0 or u > 1 or v < 0 or v > 1:
            continue
        cx = int(u * (w - 1))
        cy = int(v * (h - 1))
        r0 = max(0, cy - kh // 2)
        r1 = min(h, cy + kh // 2 + 1)
        c0 = max(0, cx - kw // 2)
        c1 = min(w, cx + kw // 2 + 1)
        kr0 = r0 - (cy - kh // 2)
        kr1 = kr0 + (r1 - r0)
        kc0 = c0 - (cx - kw // 2)
        kc1 = kc0 + (c1 - c0)
        grid[r0:r1, c0:c1] += add_scale * kernel[kr0:kr1, kc0:kc1]


def _grid_to_display_colors(grid: np.ndarray) -> np.ndarray:
    """Convert density grid to RGB for displayColor primvar (vertex interpolation).

    Uses padded numpy arrays to average adjacent cell colors at each vertex,
    replacing the original O(vertices * 4) Python loop.
    """
    g = np.asarray(grid, dtype=np.float64)
    nw, nh = HEATMAP_GRID_W, HEATMAP_GRID_H
    nv = (nw + 1) * (nh + 1)
    bg = HEATMAP_BG_BRIGHTNESS

    if g.size == 0:
        rgb = np.empty((nv, 3), dtype=np.float32)
        rgb[:] = (0, 0, bg)
        return rgb

    gmax = float(np.max(g))
    if gmax <= 0:
        rgb = np.empty((nv, 3), dtype=np.float32)
        rgb[:] = (0, 0, bg)
        return rgb

    g = np.clip(g / gmax, 0, 1)
    g = np.power(g, HEATMAP_GAMMA)

    r = np.clip(np.where(g < 0.5, 4 * g - 1, 1), 0, 1)
    gr = np.clip(np.where(g < 0.25, 4 * g, np.where(g < 0.75, 1, 3 - 4 * g)), 0, 1)
    b = np.clip(np.where(g < 0.25, 1, np.where(g < 0.5, 2 - 4 * g, 0)), 0, 1)

    mask = g > 0.01
    r = np.where(mask, r, bg * 0.2)
    gr = np.where(mask, gr, bg * 0.2)
    b = np.where(mask, b, bg)

    cell_rgb = np.stack([r, gr, b], axis=-1).astype(np.float32)  # (nh, nw, 3)

    # Pad on both sides so slicing produces (nh+1, nw+1) vertices.
    # cell_rgb is (nh, nw, 3) -> padded is (nh+2, nw+2, 3)
    padded = np.zeros((nh + 2, nw + 2, 3), dtype=np.float32)
    padded[1:-1, 1:-1] = cell_rgb

    ones = np.zeros((nh + 2, nw + 2), dtype=np.float32)
    ones[1:-1, 1:-1] = 1.0

    # Vertex (r, c) averages the up-to-4 adjacent cells.
    # In padded coordinates those are (r, c), (r+1, c), (r, c+1), (r+1, c+1)
    # for r in [0..nh], c in [0..nw] — yielding (nh+1, nw+1) vertices.
    v_sum = (padded[:-1, :-1] + padded[1:, :-1] + padded[:-1, 1:] + padded[1:, 1:])
    v_cnt = (ones[:-1, :-1] + ones[1:, :-1] + ones[:-1, 1:] + ones[1:, 1:])

    v_cnt = np.maximum(v_cnt, 1)[:, :, None]
    vertex_rgb = v_sum / v_cnt  # (nh+1, nw+1, 3)

    # Fill border vertices that had zero valid neighbours with bg color
    zero_mask = (v_cnt[:, :, 0] == 0)
    if np.any(zero_mask):
        vertex_rgb[zero_mask] = [0, 0, bg]

    return vertex_rgb.reshape(nv, 3)


def _create_heatmap_grid_mesh(stage, mesh_path: str, existing_prim=None) -> UsdGeom.Mesh:
    """
    Create a subdivided grid mesh for heatmap. Replaces existing mesh geometry.
    Uses displayColor primvar (vertex interpolation) - no texture needed.
    """
    nw, nh = HEATMAP_GRID_W, HEATMAP_GRID_H
    nv = (nw + 1) * (nh + 1)
    nf = nw * nh
    points = []
    for row in range(nh + 1):
        for col in range(nw + 1):
            x = -PLANE_EXTENT + (col / nw) * 2 * PLANE_EXTENT
            z = -PLANE_EXTENT + (row / nh) * 2 * PLANE_EXTENT
            points.append(Gf.Vec3f(x, 0, z))
    face_vertex_counts = [4] * nf
    face_vertex_indices = []
    for row in range(nh):
        for col in range(nw):
            v0 = col + row * (nw + 1)
            v1 = v0 + 1
            v2 = v0 + (nw + 1) + 1
            v3 = v0 + (nw + 1)
            face_vertex_indices.extend([v0, v1, v2, v3])
    if existing_prim and existing_prim.IsValid():
        mesh = UsdGeom.Mesh(existing_prim)
    else:
        mesh = UsdGeom.Mesh.Define(stage, mesh_path)
    mesh.CreatePointsAttr(points)
    mesh.CreateFaceVertexCountsAttr(face_vertex_counts)
    mesh.CreateFaceVertexIndicesAttr(face_vertex_indices)
    mesh.CreateExtentAttr([Gf.Vec3f(-PLANE_EXTENT, 0, -PLANE_EXTENT), Gf.Vec3f(PLANE_EXTENT, 0, PLANE_EXTENT)])
    mesh.SetNormalsInterpolation(UsdGeom.Tokens.faceVarying)
    normals = []
    for _ in range(nf):
        normals.extend([(0, 1, 0)] * 4)
    mesh.CreateNormalsAttr(normals)
    display_color = UsdGeom.Primvar(mesh.CreateDisplayColorPrimvar(UsdGeom.Tokens.vertex))
    display_color.SetInterpolation(UsdGeom.Tokens.vertex)
    initial_colors = [(0, 0, HEATMAP_BG_BRIGHTNESS)] * nv
    display_color.Set(initial_colors)
    try:
        prim = stage.GetPrimAtPath(mesh_path)
        if prim and prim.HasAPI(UsdShade.MaterialBindingAPI):
            UsdShade.MaterialBindingAPI(prim).UnbindDirectBinding()
    except Exception:
        pass
    print(f"[Heatmap] Created grid mesh at {mesh_path}: {nw}x{nh} cells, {nv} vertices")
    return mesh


# -----------------------------
# State and playback
# -----------------------------
_heatmap_subscription = None
_heatmap_state = {
    "timestamps": [],
    "frames": {},
    "idx": 0,
    "accum": 0.0,
    "dt_target": 1.0 / HEATMAP_FPS,
    "grid": None,
    "focal_point": (0.0, 0.0),
    "bounds": (-BOUNDS_EXTENT, BOUNDS_EXTENT, -BOUNDS_EXTENT, BOUNDS_EXTENT),
    "playing": False,
    "camera_id": None,
    "heatmap_prim_path": None,
}


def start_heatmap(
    timestamps: List[int],
    frames: Dict[int, List[Tuple[float, float]]],
    camera_id: str = "cctv_1",
    heatmap_prim_path: Optional[str] = None,
    texture_dir: Optional[Path] = None,
) -> None:
    global _heatmap_subscription
    stage = omni.usd.get_context().get_stage()
    if not stage:
        raise RuntimeError("No USD stage.")
    hp = heatmap_prim_path or get_heatmap_prim_path(camera_id)
    prim = stage.GetPrimAtPath(hp)
    if not prim or not prim.IsValid():
        found = find_heatmap_prim_path(stage, camera_id)
        if found:
            hp = found
            prim = stage.GetPrimAtPath(hp)
            print(f"[Heatmap] Found heatmap mesh at {hp}")
    if not prim or not prim.IsValid():
        prim = stage.DefinePrim(hp, "Mesh")
        if not prim.IsValid():
            print(f"[Heatmap] WARNING: Could not create prim at {hp}")
    _create_heatmap_grid_mesh(stage, hp, prim)
    focal = _focal_point_from_detections(frames)
    bounds = _bounds_from_detections(frames, focal)
    _heatmap_state["timestamps"] = timestamps
    _heatmap_state["frames"] = frames
    _heatmap_state["idx"] = 0
    _heatmap_state["accum"] = 0.0
    _heatmap_state["grid"] = np.zeros((HEATMAP_GRID_H, HEATMAP_GRID_W), dtype=np.float64)
    _heatmap_state["focal_point"] = focal
    _heatmap_state["bounds"] = bounds
    _heatmap_state["playing"] = True
    _heatmap_state["camera_id"] = camera_id
    _heatmap_state["heatmap_prim_path"] = hp
    app = omni.kit.app.get_app()
    _heatmap_subscription = app.get_update_event_stream().create_subscription_to_pop(_heatmap_on_update, name="HeatmapPlayback")
    print(f"[Heatmap] Started: {len(timestamps)} frames, prim={hp} (displayColor primvar)")


def stop_heatmap() -> None:
    global _heatmap_subscription
    _heatmap_state["playing"] = False
    if _heatmap_subscription:
        _heatmap_subscription = None
    _heatmap_state["grid"] = None
    _heatmap_state["camera_id"] = None
    _heatmap_state["heatmap_prim_path"] = None
    print("[Heatmap] Stopped.")


def _heatmap_on_update(e) -> None:
    stage = omni.usd.get_context().get_stage()
    if not stage or not _heatmap_state["playing"]:
        return
    dt = float(getattr(e, "dt", 0.0)) if e else 0.0
    if dt <= 0:
        dt = 1.0 / 60.0
    _heatmap_state["accum"] += dt
    if _heatmap_state["accum"] < _heatmap_state["dt_target"]:
        return
    _heatmap_state["accum"] = 0.0
    timestamps = _heatmap_state["timestamps"]
    grid = _heatmap_state["grid"]
    focal = _heatmap_state["focal_point"]
    bounds = _heatmap_state["bounds"]

    # Process multiple data frames per visual tick to keep playback speed
    # consistent despite the lower visual refresh rate.
    for _ in range(FRAMES_PER_TICK):
        idx = _heatmap_state["idx"]
        if idx >= len(timestamps):
            idx = 0
            grid[:] = 0
        _heatmap_state["idx"] = idx + PLAY_EVERY_NTH
        t = timestamps[idx]
        grid *= HEATMAP_DECAY
        points = _heatmap_state["frames"].get(t, [])
        _add_detections_to_grid(grid, points, focal, bounds,
                                HEATMAP_ADD_SCALE, HEATMAP_GAUSSIAN_SIGMA)

    rgb = _grid_to_display_colors(grid)
    hp = _heatmap_state["heatmap_prim_path"]
    if hp:
        mesh = UsdGeom.Mesh(stage.GetPrimAtPath(hp))
        if mesh:
            display_color = mesh.GetDisplayColorPrimvar()
            if display_color:
                colors = [Gf.Vec3f(*c) for c in rgb.tolist()]
                display_color.Set(colors)


def main(
    camera_id: str = "cctv_1",
    data_source: Optional[List[Any]] = None,
    default_data_path: Optional[Path] = None,
    heatmap_prim_path: Optional[str] = None,
    texture_dir: Optional[Path] = None,
) -> None:
    """Entry point: load detections and start heatmap playback."""
    if data_source is not None:
        timestamps, frames = load_detection_frames_from_data(data_source)
    else:
        json_path = default_data_path or Path(__file__).resolve().parent.parent.parent / "data" / "mqtt_messages.json"
        json_path = Path(json_path)
        if not json_path.exists():
            print(f"[Heatmap] ERROR: JSON not found {json_path}")
            return
        timestamps, frames = load_detection_frames(str(json_path))
    if not timestamps:
        print("[Heatmap] No detection frames found.")
        return
    start_heatmap(
        timestamps,
        frames,
        camera_id=camera_id,
        heatmap_prim_path=heatmap_prim_path,
        texture_dir=texture_dir,
    )
