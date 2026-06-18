"""
3D crowd density — UsdGeom.Points sampled from the same 64×64 grid + hull mask as the heatmap.

Points are placed only inside the camera footprint convex hull, per active grid cell,
with vertical layering (0–200 cm). Same data / timeline pipeline as floor heatmap.
"""

from pathlib import Path
from typing import Optional, List, Any, Dict, Tuple

import numpy as np

import omni.kit.app
import omni.usd
from pxr import Usd, UsdGeom, Sdf, Gf, Vt

from .heatmap_runner import (
    HEATMAP_GRID_W,
    HEATMAP_GRID_H,
    HEATMAP_FPS,
    HEATMAP_DECAY,
    HEATMAP_ADD_SCALE,
    HEATMAP_GAMMA,
    HEATMAP_BG_BRIGHTNESS,
    PLAY_EVERY_NTH,
    FRAMES_PER_TICK,
    load_detection_frames,
    load_detection_frames_from_data,
    _add_detections_to_grid,
    _build_hull_mask,
    _get_cached_kernel,
)

CLOUD_GRID_W = HEATMAP_GRID_W
CLOUD_GRID_H = HEATMAP_GRID_H
CLOUD_GAUSSIAN_SIGMA = 2.0
# Scene units are centimetres (sphere tracker uses Y_HEIGHT=50, radius=25).
CLOUD_BASE_OFFSET_CM = 6.0
CLOUD_MAX_HEIGHT_CM = 210.0
CLOUD_MIN_NORM = 0.02
CLOUD_BLUR_SIGMA = 0.55
CLOUD_MIN_POINTS_PER_CELL = 10
CLOUD_MAX_POINTS_PER_CELL = 80
CLOUD_CELL_RAW_MIN = 1e-9
CLOUD_CELL_CENTER_JITTER = 0.38
CLOUD_MAX_POINTS = 8000
CLOUD_POINT_WIDTH_MIN_CM = 5.0
CLOUD_POINT_WIDTH_MAX_CM = 20.0
CLOUD_Y_JITTER_CM = 20.0
CLOUD_Y_EXTRA_SPREAD_CM = 14.0
CLOUD_XZ_EDGE_SOFT_CM = 0.22
CLOUD_COLOR_GAMMA = 0.45
CLOUD_LAYER_COUNT = 12
CLOUD_LAYER_HEIGHTS_CM = tuple(
    float(h) for h in np.linspace(8.0, CLOUD_MAX_HEIGHT_CM, CLOUD_LAYER_COUNT)
)
# Bottom-heavy layers + high jitter → floor-hugging volume instead of a mid-air band.
CLOUD_LAYER_WEIGHTS = np.array(
    (1.00, 0.96, 0.90, 0.84, 0.76, 0.68, 0.60, 0.54, 0.48, 0.42, 0.38, 0.34),
    dtype=np.float64,
)
CLOUD_LAYER_WEIGHTS /= CLOUD_LAYER_WEIGHTS.sum()


def _grid_to_normalized_cells(grid: np.ndarray) -> Tuple[np.ndarray, float]:
    g = np.asarray(grid, dtype=np.float64)
    if g.size == 0:
        return np.zeros((CLOUD_GRID_H, CLOUD_GRID_W), dtype=np.float32), 0.0
    gmax = float(np.max(g))
    if gmax <= 0:
        return np.zeros((CLOUD_GRID_H, CLOUD_GRID_W), dtype=np.float32), 0.0
    norm = np.clip(g / gmax, 0.0, 1.0)
    norm = np.power(norm, HEATMAP_GAMMA).astype(np.float32)
    return norm, gmax


def _scalar_to_rgb(d: float) -> Tuple[float, float, float]:
    bg = HEATMAP_BG_BRIGHTNESS
    if d <= 0.01:
        return (bg * 0.2, bg * 0.2, bg)
    g = float(d)
    r = float(np.clip(4 * g - 1 if g < 0.5 else 1, 0, 1))
    gr = float(np.clip(4 * g if g < 0.25 else (1 if g < 0.75 else 3 - 4 * g), 0, 1))
    b = float(np.clip(1 if g < 0.25 else (2 - 4 * g if g < 0.5 else 0), 0, 1))
    return (r, gr, b)


def _blur_norm_field(norm: np.ndarray) -> np.ndarray:
    """Extra Gaussian blur for soft cloud edges (not blocky cells)."""
    try:
        from scipy.ndimage import gaussian_filter
        return gaussian_filter(norm.astype(np.float64), sigma=CLOUD_BLUR_SIGMA).astype(np.float32)
    except Exception:
        kernel = _get_cached_kernel(CLOUD_BLUR_SIGMA)
        kh, kw = kernel.shape
        pad_h, pad_w = kh // 2, kw // 2
        padded = np.pad(norm.astype(np.float64), ((pad_h, pad_h), (pad_w, pad_w)), mode="edge")
        out = np.zeros_like(norm, dtype=np.float64)
        h, w = norm.shape
        for row in range(h):
            for col in range(w):
                out[row, col] = float(np.sum(padded[row:row + kh, col:col + kw] * kernel))
        return np.clip(out, 0.0, 1.0).astype(np.float32)


def _sample_field_bilinear(
    field: np.ndarray,
    u: float,
    v: float,
    min_x: float,
    max_x: float,
    min_z: float,
    max_z: float,
) -> float:
    """Bilinear sample normalized density field at world XZ."""
    span_x = max(max_x - min_x, 1.0)
    span_z = max(max_z - min_z, 1.0)
    fu = (u - min_x) / span_x
    fv = (v - min_z) / span_z
    if fu < 0 or fu > 1 or fv < 0 or fv > 1:
        return 0.0
    nh, nw = field.shape
    gx = fu * (nw - 1)
    gz = fv * (nh - 1)
    c0 = int(np.floor(gx))
    r0 = int(np.floor(gz))
    c1 = min(c0 + 1, nw - 1)
    r1 = min(r0 + 1, nh - 1)
    tx = gx - c0
    tz = gz - r0
    v00 = float(field[r0, c0])
    v10 = float(field[r0, c1])
    v01 = float(field[r1, c0])
    v11 = float(field[r1, c1])
    return float(
        v00 * (1 - tx) * (1 - tz)
        + v10 * tx * (1 - tz)
        + v01 * (1 - tx) * tz
        + v11 * tx * tz
    )


def _cloud_color(local_d: float, edge_factor: float) -> Tuple[float, float, float]:
    """Heatmap ramp with contrast: pale cyan (sparse) → deep blue/purple/red (crowded)."""
    d = float(np.clip(local_d, 0.0, 1.0))
    d_vis = float(np.power(d, CLOUD_COLOR_GAMMA))
    base = _scalar_to_rgb(d_vis)
    r, g, b = base
    shade = 0.22 + 0.78 * (1.0 - d_vis)
    r = float(np.clip(r * shade, 0.0, 1.0))
    g = float(np.clip(g * shade, 0.0, 1.0))
    b = float(np.clip(b * (0.48 + 0.52 * (1.0 - d_vis)), 0.0, 1.0))
    edge = float(np.clip(edge_factor, 0.0, 1.0))
    lift = edge * (1.0 - d_vis) * 0.10
    r = float(np.clip(r + lift, 0.0, 1.0))
    g = float(np.clip(g + lift * 1.3, 0.0, 1.0))
    b = float(np.clip(b + lift * 1.6, 0.0, 1.0))
    return (r, g, b)


def _allocate_cell_point_counts(
    active_cells: List[Tuple[int, int, float]],
    budget: int,
) -> List[int]:
    """Spread points across footprint: floor per cell + sqrt-weighted extras, cap hotspot size."""
    n = len(active_cells)
    if n == 0 or budget <= 0:
        return []

    floor_each = min(CLOUD_MIN_POINTS_PER_CELL, max(1, budget // n))
    floors = [floor_each] * n
    floor_sum = floor_each * n
    if floor_sum > budget:
        base = budget // n
        rem = budget - base * n
        return [base + (1 if i < rem else 0) for i in range(n)]

    remain = budget - floor_sum
    sqrt_w = np.sqrt(np.array([max(c[2], 1e-4) for c in active_cells], dtype=np.float64))
    sqrt_w /= sqrt_w.sum()
    extras = np.floor(sqrt_w * remain).astype(int)
    counts = (floors + extras).tolist()

    for i, (_, _, d) in enumerate(active_cells):
        cap = CLOUD_MIN_POINTS_PER_CELL + int(
            round((CLOUD_MAX_POINTS_PER_CELL - CLOUD_MIN_POINTS_PER_CELL) * float(d))
        )
        counts[i] = min(counts[i], max(CLOUD_MIN_POINTS_PER_CELL, cap))

    total = sum(counts)
    if total > budget:
        scale = budget / total
        counts = [max(2, int(c * scale)) for c in counts]
        while sum(counts) > budget:
            i = int(np.argmax(counts))
            if counts[i] > 2:
                counts[i] -= 1
            else:
                break
    elif total < budget:
        diff = budget - total
        order = np.argsort(-sqrt_w)
        i = 0
        while diff > 0:
            idx = int(order[i % n])
            if counts[idx] < CLOUD_MAX_POINTS_PER_CELL:
                counts[idx] += 1
                diff -= 1
            i += 1
            if i > n * 4 and diff > 0:
                break

    return counts


def _sample_seed(grid: np.ndarray, playback_mode: str) -> int:
    if playback_mode == "timeline":
        lo = int(_cloud_state.get("selected_start_bin", 0))
        hi = int(_cloud_state.get("selected_end_bin", lo))
        return (lo * 100_003) ^ (hi * 1_009) ^ 0xC10D
    return int(_cloud_state.get("idx", 0)) ^ 0x51EE


def _jitter_from_cell_center(
    rng: np.random.Generator,
    cx: float,
    cz: float,
    cell_w: float,
    cell_d: float,
    hull_xz: List[Tuple[float, float]],
) -> Optional[Tuple[float, float]]:
    """Place near cell centre (heatmap grid anchor), small jitter, stay inside hull."""
    from .camera_footprint import point_in_convex_hull

    if not point_in_convex_hull(cx, cz, hull_xz):
        return None
    for scale in (CLOUD_CELL_CENTER_JITTER, CLOUD_CELL_CENTER_JITTER * 0.5, 0.0):
        wx = cx + float(rng.uniform(-cell_w * scale, cell_w * scale))
        wz = cz + float(rng.uniform(-cell_d * scale, cell_d * scale))
        if point_in_convex_hull(wx, wz, hull_xz):
            return wx, wz
    return cx, cz


def _append_cloud_point(
    positions: List[Gf.Vec3f],
    widths: List[float],
    colors: List[Gf.Vec3f],
    wx: float,
    wy: float,
    wz: float,
    local_d: float,
    edge: float,
) -> None:
    rgb = _cloud_color(local_d, edge)
    width = CLOUD_POINT_WIDTH_MIN_CM + local_d * (
        CLOUD_POINT_WIDTH_MAX_CM - CLOUD_POINT_WIDTH_MIN_CM
    )
    positions.append(Gf.Vec3f(wx, wy, wz))
    widths.append(float(width))
    colors.append(Gf.Vec3f(rgb[0], rgb[1], rgb[2]))


def _build_point_cloud_from_grid(
    grid: np.ndarray,
    bbox: Tuple[float, float, float, float],
    ground_y: float,
    hull_mask: Optional[np.ndarray],
    hull_xz: List[Tuple[float, float]],
    seed: int,
) -> Tuple[List[Gf.Vec3f], List[float], List[Gf.Vec3f], int]:
    """Point cloud from heatmap grid cells — footprint hull clipped, vertically layered."""
    norm, gmax = _grid_to_normalized_cells(grid)
    if gmax <= 0 or not hull_xz:
        return [], [], [], 0

    soft = _blur_norm_field(norm)
    raw = np.asarray(grid, dtype=np.float64)
    nw, nh = CLOUD_GRID_W, CLOUD_GRID_H
    min_x, max_x, min_z, max_z = bbox
    span_x = max(max_x - min_x, 1.0)
    span_z = max(max_z - min_z, 1.0)
    cell_w = span_x / nw
    cell_d = span_z / nh
    base_y = ground_y + CLOUD_BASE_OFFSET_CM

    from .camera_footprint import point_in_convex_hull

    active_cells: List[Tuple[int, int, float, float, float]] = []
    for row in range(nh):
        for col in range(nw):
            if float(raw[row, col]) <= CLOUD_CELL_RAW_MIN and float(soft[row, col]) <= 0.01:
                continue
            x0 = min_x + col * cell_w
            x1 = min_x + (col + 1) * cell_w
            z0 = min_z + row * cell_d
            z1 = min_z + (row + 1) * cell_d
            cx = (x0 + x1) * 0.5
            cz = (z0 + z1) * 0.5
            if not point_in_convex_hull(cx, cz, hull_xz):
                continue
            d = float(max(norm[row, col], soft[row, col]))
            if d < 0.004:
                d = float(np.clip(raw[row, col] / gmax, 0.004, 1.0))
            active_cells.append((row, col, d, cx, cz))

    if not active_cells:
        return [], [], [], 0

    budget = CLOUD_MAX_POINTS
    cell_weights = [(r, c, d) for r, c, d, _, _ in active_cells]
    cell_counts = _allocate_cell_point_counts(cell_weights, budget)
    max_per_cell = max(cell_counts) if cell_counts else 0

    rng = np.random.default_rng(seed)
    positions: List[Gf.Vec3f] = []
    widths: List[float] = []
    colors: List[Gf.Vec3f] = []

    for (row, col, density, cx, cz), n_cell in zip(active_cells, cell_counts):
        if n_cell <= 0:
            continue

        layer_counts = np.floor(CLOUD_LAYER_WEIGHTS * n_cell).astype(int)
        layer_rem = int(n_cell - layer_counts.sum())
        for li in np.argsort(-CLOUD_LAYER_WEIGHTS):
            if layer_rem <= 0:
                break
            layer_counts[li] += 1
            layer_rem -= 1

        for layer_idx, n_layer in enumerate(layer_counts):
            if n_layer <= 0:
                continue
            layer_y = base_y + CLOUD_LAYER_HEIGHTS_CM[layer_idx]
            for _ in range(int(n_layer)):
                xz = _jitter_from_cell_center(rng, cx, cz, cell_w, cell_d, hull_xz)
                if xz is None:
                    continue
                wx, wz = xz
                local_d = _sample_field_bilinear(norm, wx, wz, min_x, max_x, min_z, max_z)
                local_d = max(local_d, float(density) * 0.35)
                color_d = float(np.clip(max(local_d, float(density)), 0.0, 1.0))

                dist_x = abs(wx - cx) / max(cell_w * 0.5, 1.0)
                dist_z = abs(wz - cz) / max(cell_d * 0.5, 1.0)
                edge = float(np.clip(max(dist_x, dist_z) - (1.0 - CLOUD_XZ_EDGE_SOFT_CM), 0.0, 1.0))
                soft_d = _sample_field_bilinear(soft, wx, wz, min_x, max_x, min_z, max_z)
                edge = max(edge, float(np.clip(1.0 - soft_d / (density + 0.06), 0.0, 1.0)))

                wy = float(
                    layer_y
                    + rng.normal(0.0, CLOUD_Y_JITTER_CM)
                    + rng.uniform(-CLOUD_Y_EXTRA_SPREAD_CM, CLOUD_Y_EXTRA_SPREAD_CM)
                )
                wy = float(np.clip(wy, base_y, ground_y + CLOUD_MAX_HEIGHT_CM + CLOUD_BASE_OFFSET_CM))
                _append_cloud_point(positions, widths, colors, wx, wy, wz, color_d, edge)

    n_cells = len(active_cells)
    if positions and gmax > 0:
        xs = [p[0] for p in positions]
        zs = [p[2] for p in positions]
        print(
            f"[DensityCloud] Built {len(positions)} points in {n_cells} hull cells "
            f"(max {max_per_cell}/cell), xz_span=({max(xs)-min(xs):.0f},{max(zs)-min(zs):.0f})cm"
        )

    return positions, widths, colors, n_cells


def _remove_stale_heatmap_prim(stage, camera_id: str) -> None:
    hp = f"/World/{camera_id}_heatmap"
    prim = stage.GetPrimAtPath(hp)
    if prim and prim.IsValid():
        stage.RemovePrim(hp)
        print(f"[DensityCloud] Removed stale heatmap prim {hp}")


def _ensure_points_prim(stage, points_path: str) -> UsdGeom.Points:
    prim = stage.GetPrimAtPath(points_path)
    if not prim or not prim.IsValid():
        pts = UsdGeom.Points.Define(stage, points_path)
    else:
        pts = UsdGeom.Points(prim)

    p = pts.GetPrim()
    p.CreateAttribute("primvars:doNotCastShadows", Sdf.ValueTypeNames.Bool).Set(True)
    try:
        from pxr import UsdShade
        if p.HasAPI(UsdShade.MaterialBindingAPI):
            UsdShade.MaterialBindingAPI(p).UnbindDirectBinding()
    except Exception:
        pass

    return pts


def _update_point_cloud_prim(
    stage,
    points_path: str,
    grid: np.ndarray,
    bbox: Tuple[float, float, float, float],
    ground_y: float,
    hull_mask: Optional[np.ndarray],
) -> int:
    seed = _sample_seed(grid, _cloud_state.get("playback_mode", "loop"))
    hull_xz = _cloud_state.get("hull_xz") or []
    positions, widths, colors, n_cells = _build_point_cloud_from_grid(
        grid, bbox, ground_y, hull_mask, hull_xz, seed,
    )

    pts = _ensure_points_prim(stage, points_path)
    imageable = UsdGeom.Imageable(pts)

    if not positions:
        pts.GetPointsAttr().Set(Vt.Vec3fArray())
        pts.GetWidthsAttr().Set(Vt.FloatArray())
        pts.GetDisplayColorAttr().Set(Vt.Vec3fArray())
        imageable.GetVisibilityAttr().Set(UsdGeom.Tokens.invisible)
        return 0

    imageable.GetVisibilityAttr().Set(UsdGeom.Tokens.inherited)
    pts.GetPointsAttr().Set(Vt.Vec3fArray(positions))
    pts.GetWidthsAttr().Set(Vt.FloatArray(widths))
    pts.GetDisplayColorAttr().Set(Vt.Vec3fArray(colors))

    min_x, max_x, min_z, max_z = bbox
    ys = [p[1] for p in positions]
    pts.GetExtentAttr().Set([
        Gf.Vec3f(float(min_x), float(min(ys)), float(min_z)),
        Gf.Vec3f(float(max_x), float(max(ys)), float(max_z)),
    ])

    gmax = float(np.max(grid)) if grid.size else 0.0
    if gmax > 0 and positions:
        ys = [p[1] for p in positions]
        y_span = float(max(ys) - min(ys)) if ys else 0.0
        print(
            f"[DensityCloud] Point cloud updated: {len(positions)} points, "
            f"{n_cells} cells, grid_max={gmax:.2f}, y_span={y_span:.0f}cm"
        )
    return len(positions)


def _setup_density_cloud(
    camera_id: str,
    footprint: Dict,
) -> str:
    stage = omni.usd.get_context().get_stage()
    if not stage:
        raise RuntimeError("No USD stage.")
    if not footprint:
        raise RuntimeError("Footprint data required for density cloud.")

    bbox = footprint["bbox"]
    ground_y = footprint["ground_y"]
    hull_xz = footprint["hull_xz"]
    root_path = f"/World/{camera_id}_density_cloud"
    points_path = f"{root_path}/points"

    _remove_stale_heatmap_prim(stage, camera_id)

    prim = stage.GetPrimAtPath(root_path)
    if prim and prim.IsValid():
        stage.RemovePrim(root_path)

    UsdGeom.Xform.Define(stage, root_path)
    hull_mask = _build_hull_mask(hull_xz, bbox, CLOUD_GRID_W, CLOUD_GRID_H)
    _ensure_points_prim(stage, points_path)

    _cloud_state["bbox"] = bbox
    _cloud_state["ground_y"] = ground_y
    _cloud_state["hull_xz"] = hull_xz
    _cloud_state["camera_id"] = camera_id
    _cloud_state["cloud_root_path"] = root_path
    _cloud_state["points_path"] = points_path
    _cloud_state["hull_mask"] = hull_mask

    print(
        f"[DensityCloud] Point cloud prim at {points_path}: "
        f"max {CLOUD_MAX_POINTS} points, {CLOUD_LAYER_COUNT} layers, "
        f"height 0–{CLOUD_MAX_HEIGHT_CM:.0f}cm"
    )
    return root_path


def _render_grid_to_cloud(grid: np.ndarray) -> None:
    stage = omni.usd.get_context().get_stage()
    if not stage or grid is None:
        return

    points_path = _cloud_state.get("points_path")
    bbox = _cloud_state.get("bbox")
    ground_y = _cloud_state.get("ground_y")
    hull_mask = _cloud_state.get("hull_mask")
    if not points_path or bbox is None or ground_y is None:
        return

    _update_point_cloud_prim(stage, points_path, grid, bbox, ground_y, hull_mask)


_cloud_subscription = None
_cloud_state = {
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
    "points_path": None,
    "hull_mask": None,
    "hull_xz": None,
}


def _stop_cloud_subscription() -> None:
    global _cloud_subscription
    if _cloud_subscription:
        _cloud_subscription = None


def _start_cloud_subscription() -> None:
    global _cloud_subscription
    import carb.eventdispatcher
    ed = carb.eventdispatcher.get_eventdispatcher()
    _cloud_subscription = ed.observe_event(
        observer_name="younite.camera_data_visualization_extension/density_cloud/update",
        event_name=omni.kit.app.GLOBAL_EVENT_UPDATE,
        on_event=_cloud_on_update,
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

    _setup_density_cloud(camera_id, footprint)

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
            print("[DensityCloud] No timeline bins built.")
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
        _render_grid_to_cloud(grid)
        print(f"[DensityCloud] Timeline started: {len(bins)} bins, range=[{start_bin},{end_bin}]")
        return build_timeline_metadata(bins, start_bin, end_bin)

    _cloud_state["idx"] = 0
    _cloud_state["accum"] = 0.0
    _cloud_state["grid"] = np.zeros((CLOUD_GRID_H, CLOUD_GRID_W), dtype=np.float64)
    _start_cloud_subscription()
    print(
        f"[DensityCloud] Loop started: {len(timestamps)} frames, "
        f"detection_map={'yes' if detection_map else 'NO'}"
    )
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
    _render_grid_to_cloud(grid)
    return build_timeline_metadata(bins, lo, hi)


def stop_density_cloud() -> None:
    _cloud_state["playing"] = False
    _stop_cloud_subscription()

    root = _cloud_state.get("cloud_root_path")
    if root:
        try:
            stage = omni.usd.get_context().get_stage()
            if stage:
                prim = stage.GetPrimAtPath(root)
                if prim and prim.IsValid():
                    stage.RemovePrim(root)
                    print(f"[DensityCloud] Removed prim tree {root}")
        except Exception as e:
            print(f"[DensityCloud] Error removing prim: {e}")

    _cloud_state["grid"] = None
    _cloud_state["bbox"] = None
    _cloud_state["ground_y"] = None
    _cloud_state["detection_map"] = None
    _cloud_state["playback_mode"] = "loop"
    _cloud_state["timeline_bins"] = []
    _cloud_state["selected_start_bin"] = 0
    _cloud_state["selected_end_bin"] = 0
    _cloud_state["camera_id"] = None
    _cloud_state["cloud_root_path"] = None
    _cloud_state["points_path"] = None
    _cloud_state["hull_mask"] = None
    _cloud_state["hull_xz"] = None
    print("[DensityCloud] Stopped.")


def _cloud_on_update(e) -> None:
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

    _render_grid_to_cloud(grid)


def _load_detection_data(
    data_source: Optional[List[Any]],
    default_data_path: Optional[Path],
) -> Tuple[List[int], Dict[int, List[Tuple[float, float]]]]:
    if data_source is not None:
        return load_detection_frames_from_data(data_source)
    json_path = default_data_path or Path(__file__).resolve().parent.parent.parent / "data" / "mqtt_messages.json"
    json_path = Path(json_path)
    if not json_path.exists():
        print(f"[DensityCloud] ERROR: JSON not found {json_path}")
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
        print("[DensityCloud] No detection frames found.")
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
