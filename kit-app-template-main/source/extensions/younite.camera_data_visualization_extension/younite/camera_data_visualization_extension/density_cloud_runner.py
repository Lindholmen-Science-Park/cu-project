"""
Crowd density visualization — UsdGeom.PointInstancer with three teal sphere prototypes.

Samples instances from the same 64×64 detection grid and timeline pipeline as the floor
heatmap, clipped to the camera footprint convex hull (~6–210 cm above ground).
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

import omni.kit.app
import omni.usd
from pxr import Gf, Sdf, UsdGeom, Vt

from .heatmap_runner import (
    FRAMES_PER_TICK,
    HEATMAP_ADD_SCALE,
    HEATMAP_DECAY,
    HEATMAP_FPS,
    HEATMAP_GAMMA,
    HEATMAP_GRID_H,
    HEATMAP_GRID_W,
    PLAY_EVERY_NTH,
    _add_detections_to_grid,
    _get_cached_kernel,
    load_detection_frames,
    load_detection_frames_from_data,
)

# --- Grid / scene (centimetres) ------------------------------------------------

CLOUD_GRID_W = HEATMAP_GRID_W
CLOUD_GRID_H = HEATMAP_GRID_H
CLOUD_GAUSSIAN_SIGMA = 2.0
CLOUD_BASE_OFFSET_CM = 6.0
CLOUD_MAX_HEIGHT_CM = 210.0
CLOUD_DISPLAY_BLUR_SIGMA = 1.15
CLOUD_SPHERE_RADIUS_CM = 0.016

# --- Instance budget -----------------------------------------------------------

CLOUD_MAX_INSTANCES = 40_000
CLOUD_ALLOC_POWER = 1.15
CLOUD_MAX_INSTANCES_PER_CELL = 180
CLOUD_MIN_INSTANCES_PER_CELL = 2

# --- Field thresholds ----------------------------------------------------------

CLOUD_FIELD_FLOOR_FRAC = 0.38
CLOUD_FIELD_ACTIVE_MIN = 0.028
CLOUD_FIELD_ACTIVE_MEAN_FRAC = 0.32

# --- Placement -----------------------------------------------------------------

CLOUD_CELL_CENTER_JITTER = 0.42
CLOUD_CELL_CENTER_JITTER_HOT = 0.72
CLOUD_Y_JITTER_CM = 14.0
CLOUD_HEIGHT_BETA_A = 2.2
CLOUD_HEIGHT_BETA_B = 2.8
CLOUD_COLOR_GAMMA = 0.90

# --- Prototype colours (low → mid → high density) ------------------------------

CLOUD_PROTO_COLORS: Tuple[Tuple[float, float, float], ...] = (
    (0.52, 0.72, 0.66),
    (0.18, 0.50, 0.44),
    (0.03, 0.16, 0.13),
)

# display weight, intensity, cell centre X, cell centre Z
CloudCell = Tuple[float, float, float, float]

_cloud_subscription = None
_cloud_state: Dict[str, Any] = {
    "timestamps": [],
    "frames": {},
    "idx": 0,
    "accum": 0.0,
    "dt_target": 1.0 / HEATMAP_FPS,
    "grid": None,
    "bbox": None,
    "ground_y": None,
    "detection_map": None,
    "playing": False,
    "playback_mode": "loop",
    "timeline_bins": [],
    "selected_start_bin": 0,
    "selected_end_bin": 0,
    "camera_id": None,
    "cloud_root_path": None,
    "instancer_path": None,
    "hull_xz": None,
}


# --- Activity field ------------------------------------------------------------


def _normalize_grid(grid: np.ndarray) -> Tuple[np.ndarray, float]:
    g = np.asarray(grid, dtype=np.float64)
    if g.size == 0:
        return np.zeros((CLOUD_GRID_H, CLOUD_GRID_W), dtype=np.float32), 0.0
    gmax = float(np.max(g))
    if gmax <= 0:
        return np.zeros((CLOUD_GRID_H, CLOUD_GRID_W), dtype=np.float32), 0.0
    norm = np.clip(g / gmax, 0.0, 1.0)
    return np.power(norm, HEATMAP_GAMMA).astype(np.float32), gmax


def _blur_field(norm: np.ndarray) -> np.ndarray:
    try:
        from scipy.ndimage import gaussian_filter
        return gaussian_filter(norm.astype(np.float64), sigma=CLOUD_DISPLAY_BLUR_SIGMA).astype(np.float32)
    except Exception:
        kernel = _get_cached_kernel(CLOUD_DISPLAY_BLUR_SIGMA)
        kh, kw = kernel.shape
        pad_h, pad_w = kh // 2, kw // 2
        padded = np.pad(norm.astype(np.float64), ((pad_h, pad_h), (pad_w, pad_w)), mode="edge")
        out = np.zeros_like(norm, dtype=np.float64)
        for row in range(norm.shape[0]):
            for col in range(norm.shape[1]):
                out[row, col] = float(np.sum(padded[row:row + kh, col:col + kw] * kernel))
        return np.clip(out, 0.0, 1.0).astype(np.float32)


def _build_display_field(grid: np.ndarray) -> Tuple[np.ndarray, float]:
    norm, gmax = _normalize_grid(grid)
    if gmax <= 0:
        return np.zeros((CLOUD_GRID_H, CLOUD_GRID_W), dtype=np.float32), 0.0
    return _blur_field(norm), gmax


def _grid_cell_size(bbox: Tuple[float, float, float, float]) -> Tuple[float, float]:
    min_x, max_x, min_z, max_z = bbox
    return (
        max(max_x - min_x, 1.0) / CLOUD_GRID_W,
        max(max_z - min_z, 1.0) / CLOUD_GRID_H,
    )


def _field_baseline(
    display: np.ndarray,
    bbox: Tuple[float, float, float, float],
    hull_xz: List[Tuple[float, float]],
) -> Tuple[float, float]:
    from .camera_footprint import point_in_convex_hull

    min_x, _, min_z, _ = bbox
    cell_w, cell_d = _grid_cell_size(bbox)
    samples: List[float] = []
    for row in range(CLOUD_GRID_H):
        for col in range(CLOUD_GRID_W):
            cx = min_x + (col + 0.5) * cell_w
            cz = min_z + (row + 0.5) * cell_d
            if point_in_convex_hull(cx, cz, hull_xz):
                samples.append(float(display[row, col]))
    if not samples:
        return 0.0, 1.0
    arr = np.asarray(samples, dtype=np.float64)
    mean = float(arr.mean())
    p90 = float(np.percentile(arr, 90))
    return mean, max(p90, mean + 1e-4)


def _intensity_from_display(value: float, mean: float, p90: float) -> float:
    floor = mean * CLOUD_FIELD_FLOOR_FRAC
    return float(np.clip((value - floor) / max(p90 - floor, 1e-4), 0.0, 1.0))


def _intensity_to_proto_index(intensity: float) -> int:
    t = float(np.power(np.clip(intensity, 0.0, 1.0), CLOUD_COLOR_GAMMA))
    if t < 1.0 / 3.0:
        return 0
    if t < 2.0 / 3.0:
        return 1
    return 2


# --- Cell selection and instance budget ----------------------------------------


def _per_cell_cap(intensity: float) -> int:
    cap = CLOUD_MIN_INSTANCES_PER_CELL + int(
        round((CLOUD_MAX_INSTANCES_PER_CELL - CLOUD_MIN_INSTANCES_PER_CELL) * intensity)
    )
    return int(np.clip(cap, CLOUD_MIN_INSTANCES_PER_CELL, CLOUD_MAX_INSTANCES_PER_CELL))


def _collect_cloud_cells(
    display: np.ndarray,
    field_mean: float,
    field_p90: float,
    bbox: Tuple[float, float, float, float],
    hull_xz: List[Tuple[float, float]],
) -> List[CloudCell]:
    from .camera_footprint import point_in_convex_hull

    min_x, _, min_z, _ = bbox
    cell_w, cell_d = _grid_cell_size(bbox)
    active_min = max(CLOUD_FIELD_ACTIVE_MIN, field_mean * CLOUD_FIELD_ACTIVE_MEAN_FRAC)
    cells: List[CloudCell] = []
    for row in range(CLOUD_GRID_H):
        for col in range(CLOUD_GRID_W):
            display_w = float(display[row, col])
            if display_w < active_min:
                continue
            cx = min_x + (col + 0.5) * cell_w
            cz = min_z + (row + 0.5) * cell_d
            if not point_in_convex_hull(cx, cz, hull_xz):
                continue
            intensity = _intensity_from_display(display_w, field_mean, field_p90)
            cells.append((display_w, intensity, cx, cz))
    return cells


def _allocate_instance_counts(cells: List[CloudCell], budget: int) -> List[int]:
    n = len(cells)
    if n == 0 or budget <= 0:
        return []

    weights = np.array([max(c[0], 1e-6) ** CLOUD_ALLOC_POWER for c in cells], dtype=np.float64)
    weights /= weights.sum()
    counts = np.floor(weights * budget).astype(int).tolist()

    for i, cell in enumerate(cells):
        counts[i] = min(counts[i], _per_cell_cap(cell[1]))

    total = sum(counts)
    if total > budget:
        scale = budget / total
        counts = [max(CLOUD_MIN_INSTANCES_PER_CELL, int(c * scale)) for c in counts]
        while sum(counts) > budget:
            idx = int(np.argmax(counts))
            if counts[idx] > CLOUD_MIN_INSTANCES_PER_CELL:
                counts[idx] -= 1
            else:
                break
    elif total < budget:
        remainder = budget - total
        order = np.argsort(-weights)
        i = 0
        while remainder > 0:
            idx = int(order[i % n])
            cap = _per_cell_cap(cells[idx][1])
            if counts[idx] < cap:
                counts[idx] += 1
                remainder -= 1
            i += 1
            if i > n * 4 and remainder > 0:
                break

    return counts


def _sample_seed() -> int:
    if _cloud_state.get("playback_mode") == "timeline":
        lo = int(_cloud_state.get("selected_start_bin", 0))
        hi = int(_cloud_state.get("selected_end_bin", lo))
        return (lo * 100_003) ^ (hi * 1_009) ^ 0xC10D
    return int(_cloud_state.get("idx", 0)) ^ 0x51EE


def _jitter_world_xz(
    rng: np.random.Generator,
    cx: float,
    cz: float,
    cell_w: float,
    cell_d: float,
    intensity: float,
    hull_xz: List[Tuple[float, float]],
) -> Optional[Tuple[float, float]]:
    from .camera_footprint import point_in_convex_hull

    jitter = CLOUD_CELL_CENTER_JITTER_HOT if intensity > 0.66 else CLOUD_CELL_CENTER_JITTER
    for scale in (jitter, jitter * 0.5, 0.0):
        wx = cx + float(rng.uniform(-cell_w * scale, cell_w * scale))
        wz = cz + float(rng.uniform(-cell_d * scale, cell_d * scale))
        if point_in_convex_hull(wx, wz, hull_xz):
            return wx, wz
    return (cx, cz) if point_in_convex_hull(cx, cz, hull_xz) else None


def _sample_instance_y(rng: np.random.Generator, ground_y: float) -> float:
    base_y = ground_y + CLOUD_BASE_OFFSET_CM
    max_y = ground_y + CLOUD_MAX_HEIGHT_CM
    span = max_y - base_y
    t = float(rng.beta(CLOUD_HEIGHT_BETA_A, CLOUD_HEIGHT_BETA_B))
    y = base_y + t * span + float(rng.uniform(-CLOUD_Y_JITTER_CM, CLOUD_Y_JITTER_CM))
    return float(np.clip(y, base_y, max_y))


def _build_instances_from_grid(
    grid: np.ndarray,
    bbox: Tuple[float, float, float, float],
    ground_y: float,
    hull_xz: List[Tuple[float, float]],
    seed: int,
) -> Tuple[List[Gf.Vec3f], List[int], int]:
    display, gmax = _build_display_field(grid)
    if gmax <= 0 or not hull_xz:
        return [], [], 0

    field_mean, field_p90 = _field_baseline(display, bbox, hull_xz)
    cells = _collect_cloud_cells(display, field_mean, field_p90, bbox, hull_xz)
    if not cells:
        return [], [], 0

    cell_w, cell_d = _grid_cell_size(bbox)
    counts = _allocate_instance_counts(cells, CLOUD_MAX_INSTANCES)
    rng = np.random.default_rng(seed)

    positions: List[Gf.Vec3f] = []
    proto_indices: List[int] = []

    for (_, intensity, cx, cz), n_cell in zip(cells, counts):
        if n_cell <= 0:
            continue
        proto_idx = _intensity_to_proto_index(intensity)
        for _ in range(n_cell):
            xz = _jitter_world_xz(rng, cx, cz, cell_w, cell_d, intensity, hull_xz)
            if xz is None:
                continue
            wx, wz = xz
            wy = _sample_instance_y(rng, ground_y)
            positions.append(Gf.Vec3f(wx, wy, wz))
            proto_indices.append(proto_idx)

    return positions, proto_indices, len(cells)


# --- USD scene -----------------------------------------------------------------


def _remove_stale_heatmap_prim(stage, camera_id: str) -> None:
    path = f"/World/{camera_id}_heatmap"
    prim = stage.GetPrimAtPath(path)
    if prim and prim.IsValid():
        stage.RemovePrim(path)


def _create_sphere_prototype(stage, proto_path: str, rgb: Tuple[float, float, float]) -> str:
    sphere = UsdGeom.Sphere.Define(stage, proto_path)
    sphere.GetRadiusAttr().Set(float(CLOUD_SPHERE_RADIUS_CM))
    sphere.GetDisplayColorAttr().Set(Vt.Vec3fArray([Gf.Vec3f(rgb[0], rgb[1], rgb[2])]))
    prim = sphere.GetPrim()
    prim.CreateAttribute("primvars:doNotCastShadows", Sdf.ValueTypeNames.Bool).Set(True)
    return proto_path


def _ensure_instancer(stage, root_path: str) -> UsdGeom.PointInstancer:
    protos_root = f"{root_path}/Prototypes"
    proto_paths: List[str] = []
    UsdGeom.Scope.Define(stage, protos_root)
    for idx, rgb in enumerate(CLOUD_PROTO_COLORS):
        path = f"{protos_root}/proto_{idx}"
        proto_paths.append(_create_sphere_prototype(stage, path, rgb))

    instancer_path = f"{root_path}/instancer"
    prim = stage.GetPrimAtPath(instancer_path)
    if not prim or not prim.IsValid():
        instancer = UsdGeom.PointInstancer.Define(stage, instancer_path)
    else:
        instancer = UsdGeom.PointInstancer(prim)

    p = instancer.GetPrim()
    p.CreateAttribute("primvars:doNotCastShadows", Sdf.ValueTypeNames.Bool).Set(True)
    instancer.CreatePrototypesRel().SetTargets(proto_paths)
    return instancer


def _setup_instancer_scene(camera_id: str, footprint: Dict) -> str:
    stage = omni.usd.get_context().get_stage()
    if not stage:
        raise RuntimeError("No USD stage.")
    if not footprint:
        raise RuntimeError("Footprint data required for density cloud.")

    bbox = footprint["bbox"]
    ground_y = footprint["ground_y"]
    hull_xz = footprint["hull_xz"]
    root_path = f"/World/{camera_id}_density_cloud"
    instancer_path = f"{root_path}/instancer"

    _remove_stale_heatmap_prim(stage, camera_id)

    prim = stage.GetPrimAtPath(root_path)
    if prim and prim.IsValid():
        stage.RemovePrim(root_path)

    UsdGeom.Xform.Define(stage, root_path)
    _ensure_instancer(stage, root_path)

    _cloud_state["bbox"] = bbox
    _cloud_state["ground_y"] = ground_y
    _cloud_state["hull_xz"] = hull_xz
    _cloud_state["camera_id"] = camera_id
    _cloud_state["cloud_root_path"] = root_path
    _cloud_state["instancer_path"] = instancer_path

    return root_path


def _sync_instancer(
    stage,
    instancer_path: str,
    grid: np.ndarray,
    bbox: Tuple[float, float, float, float],
    ground_y: float,
) -> int:
    hull_xz = _cloud_state.get("hull_xz") or []
    positions, proto_indices, _ = _build_instances_from_grid(
        grid, bbox, ground_y, hull_xz, _sample_seed(),
    )

    prim = stage.GetPrimAtPath(instancer_path)
    if not prim or not prim.IsValid():
        return 0
    instancer = UsdGeom.PointInstancer(prim)
    imageable = UsdGeom.Imageable(instancer)

    if not positions:
        instancer.GetPositionsAttr().Set(Vt.Vec3fArray())
        instancer.GetProtoIndicesAttr().Set(Vt.IntArray())
        imageable.GetVisibilityAttr().Set(UsdGeom.Tokens.invisible)
        return 0

    imageable.GetVisibilityAttr().Set(UsdGeom.Tokens.inherited)
    instancer.GetPositionsAttr().Set(Vt.Vec3fArray(positions))
    instancer.GetProtoIndicesAttr().Set(Vt.IntArray(proto_indices))

    min_x, max_x, min_z, max_z = bbox
    ys = [p[1] for p in positions]
    instancer.GetExtentAttr().Set([
        Gf.Vec3f(float(min_x), float(min(ys)), float(min_z)),
        Gf.Vec3f(float(max_x), float(max(ys)), float(max_z)),
    ])

    return len(positions)


def _render_grid(grid: np.ndarray) -> None:
    stage = omni.usd.get_context().get_stage()
    if not stage or grid is None:
        return

    instancer_path = _cloud_state.get("instancer_path")
    bbox = _cloud_state.get("bbox")
    ground_y = _cloud_state.get("ground_y")
    if not instancer_path or bbox is None or ground_y is None:
        return

    _sync_instancer(stage, instancer_path, grid, bbox, ground_y)


# --- Playback lifecycle --------------------------------------------------------


def _stop_subscription() -> None:
    global _cloud_subscription
    if _cloud_subscription:
        _cloud_subscription = None


def _start_subscription() -> None:
    global _cloud_subscription
    import carb.eventdispatcher
    ed = carb.eventdispatcher.get_eventdispatcher()
    _cloud_subscription = ed.observe_event(
        observer_name="younite.camera_data_visualization_extension/density_cloud/update",
        event_name=omni.kit.app.GLOBAL_EVENT_UPDATE,
        on_event=_on_update,
        order=0,
    )


def start_density_cloud(
    timestamps: List[int],
    frames: Dict[int, List[Tuple[float, float]]],
    camera_id: str = "camera_main_entrance_exit",
    footprint: Optional[Dict] = None,
    detection_map: Optional[Dict] = None,
    playback: str = "loop",
    timeline_start_bin: Optional[int] = None,
    timeline_end_bin: Optional[int] = None,
) -> Optional[Dict]:
    _cloud_state["detection_map"] = detection_map
    _cloud_state["timestamps"] = timestamps
    _cloud_state["frames"] = frames
    _cloud_state["playing"] = True
    _cloud_state["playback_mode"] = playback if playback in ("loop", "timeline") else "loop"
    _cloud_state["timeline_bins"] = []

    _setup_instancer_scene(camera_id, footprint)

    if _cloud_state["playback_mode"] == "timeline":
        from .heatmap_aggregation import (
            aggregate_range,
            build_timeline_bins,
            build_timeline_metadata,
        )
        bins = build_timeline_bins(
            timestamps, frames, _cloud_state["bbox"], detection_map,
        )
        if not bins:
            return None
        _cloud_state["timeline_bins"] = bins
        start_bin = timeline_start_bin if timeline_start_bin is not None else 0
        end_bin = timeline_end_bin if timeline_end_bin is not None else start_bin
        start_bin = max(0, min(start_bin, len(bins) - 1))
        end_bin = max(start_bin, min(end_bin, len(bins) - 1))
        _cloud_state["selected_start_bin"] = start_bin
        _cloud_state["selected_end_bin"] = end_bin
        grid = aggregate_range(bins, start_bin, end_bin)
        _cloud_state["grid"] = grid
        _render_grid(grid)
        return build_timeline_metadata(bins, start_bin, end_bin)

    _cloud_state["idx"] = 0
    _cloud_state["accum"] = 0.0
    _cloud_state["grid"] = np.zeros((CLOUD_GRID_H, CLOUD_GRID_W), dtype=np.float64)
    _start_subscription()
    return None


def scrub_density_cloud_timeline(start_bin: int, end_bin: int) -> Optional[Dict]:
    if _cloud_state.get("playback_mode") != "timeline":
        return None
    bins = _cloud_state.get("timeline_bins") or []
    if not bins:
        return None
    from .heatmap_aggregation import aggregate_range, build_timeline_metadata

    lo = max(0, min(start_bin, len(bins) - 1))
    hi = max(lo, min(end_bin, len(bins) - 1))
    _cloud_state["selected_start_bin"] = lo
    _cloud_state["selected_end_bin"] = hi
    grid = aggregate_range(bins, lo, hi)
    _cloud_state["grid"] = grid
    _render_grid(grid)
    return build_timeline_metadata(bins, lo, hi)


def stop_density_cloud() -> None:
    _cloud_state["playing"] = False
    _stop_subscription()

    root = _cloud_state.get("cloud_root_path")
    if root:
        try:
            stage = omni.usd.get_context().get_stage()
            if stage:
                prim = stage.GetPrimAtPath(root)
                if prim and prim.IsValid():
                    stage.RemovePrim(root)
        except Exception:
            pass

    _cloud_state.update({
        "grid": None,
        "bbox": None,
        "ground_y": None,
        "detection_map": None,
        "playback_mode": "loop",
        "timeline_bins": [],
        "selected_start_bin": 0,
        "selected_end_bin": 0,
        "camera_id": None,
        "cloud_root_path": None,
        "instancer_path": None,
        "hull_xz": None,
    })


def _on_update(e) -> None:
    stage = omni.usd.get_context().get_stage()
    if not stage or not _cloud_state["playing"]:
        return
    if _cloud_state.get("playback_mode") == "timeline":
        return

    dt = 0.0
    try:
        payload = getattr(e, "payload", None) or {}
        if isinstance(payload, dict):
            dt = float(payload.get("dt", 0.0))
    except Exception:
        dt = 0.0
    if dt <= 0:
        dt = 1.0 / 60.0

    _cloud_state["accum"] += dt
    if _cloud_state["accum"] < _cloud_state["dt_target"]:
        return
    _cloud_state["accum"] = 0.0

    timestamps = _cloud_state["timestamps"]
    grid = _cloud_state["grid"]
    bbox = _cloud_state["bbox"]
    detection_map = _cloud_state["detection_map"]

    for _ in range(FRAMES_PER_TICK):
        idx = _cloud_state["idx"]
        if idx >= len(timestamps):
            idx = 0
            grid[:] = 0
        _cloud_state["idx"] = idx + PLAY_EVERY_NTH
        t = timestamps[idx]
        grid *= HEATMAP_DECAY
        points = _cloud_state["frames"].get(t, [])
        _add_detections_to_grid(
            grid, points, bbox, detection_map,
            HEATMAP_ADD_SCALE, CLOUD_GAUSSIAN_SIGMA,
        )

    _render_grid(grid)


def _load_detection_data(
    data_source: Optional[List[Any]],
    default_data_path: Optional[Path],
) -> Tuple[List[int], Dict[int, List[Tuple[float, float]]]]:
    if data_source is not None:
        return load_detection_frames_from_data(data_source)
    json_path = default_data_path or Path(__file__).resolve().parent.parent.parent / "data" / "mqtt_messages.json"
    json_path = Path(json_path)
    if not json_path.exists():
        return [], {}
    return load_detection_frames(str(json_path))


def main(
    camera_id: str = "camera_main_entrance_exit",
    data_source: Optional[List[Any]] = None,
    default_data_path: Optional[Path] = None,
    footprint: Optional[Dict] = None,
    detection_map: Optional[Dict] = None,
    playback: str = "loop",
    timeline_start_bin: Optional[int] = None,
    timeline_end_bin: Optional[int] = None,
) -> Optional[Dict]:
    timestamps, frames = _load_detection_data(data_source, default_data_path)
    if not timestamps:
        return None
    return start_density_cloud(
        timestamps,
        frames,
        camera_id=camera_id,
        footprint=footprint,
        detection_map=detection_map,
        playback=playback,
        timeline_start_bin=timeline_start_bin,
        timeline_end_bin=timeline_end_bin,
    )
