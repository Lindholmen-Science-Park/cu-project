"""
Venue-map sensory overlay — crowd-density grids for the CU schematic.

Placed CCTV cameras (camera_cctv_* with customData.deviceSerial) each add a
layer from recent Axis tracker pixels, mapped through that camera's frustum.
The recorded test-camera clip is not part of this overlay.
One cameraDataVisualizationMapOverlay event carries overlays[].

Web Twin reads the same USDA serials on its own. This module does not call it.
Sound areas can reuse the same uint8 grid contract with a different kind.
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# Recorded clip target. Heatmap / density cloud / sphere tracker stay on this camera.
MAP_OVERLAY_CAMERA_ID = "camera_main_entrance_exit"

# Prototype read API. Same host documented in infra/cctv-mqtt-bridge/docs/EVENTS_API.md.
# Tracker rows are stored about once per object per 30s. The venue map piles the last day.
# Each request returns at most 1000 rows, newest first. Two pages keep the toggle
# from blocking on a full day of samples; quiet cameras still reach back 24 hours.
CCTV_EVENTS_URL = "https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/events"
LIVE_WINDOW_MS = 24 * 60 * 60 * 1000
_PAGE_LIMIT = 1000
_MAX_PAGES = 2
# Axis P3285-LVE max frame. Pixel x,y are in this image, not a crop of whoever was seen.
_FRAME_W = 1920.0
_FRAME_H = 1080.0
_MAX_HIT_M = 48.0
_MAP_GRID = 32
CCTV_NAME_PREFIX = "camera_cctv_"
_FETCH_TIMEOUT_S = 8.0

_FOOTPRINT_CACHE: Dict[str, Dict[str, Any]] = {}


def _heatmap_grid_size() -> Tuple[int, int]:
    from .heatmap_runner import HEATMAP_GRID_H, HEATMAP_GRID_W

    return HEATMAP_GRID_W, HEATMAP_GRID_H


def _load_detection_data(data_source, default_data_path):
    from .heatmap_runner import _load_detection_data as load_frames

    return load_frames(data_source, default_data_path)


def _as_dict(value: Any) -> Optional[dict]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError, json.JSONDecodeError):
            return None
        return parsed if isinstance(parsed, dict) else None
    return None


def _event_serial(event: dict) -> str:
    serial = event.get("serial")
    if isinstance(serial, str) and serial.strip():
        return serial.strip()
    topic = event.get("topic")
    if isinstance(topic, str) and topic.startswith("dataq/tracker/"):
        suffix = topic.rstrip("/").split("/")[-1]
        if suffix:
            return suffix
    payload = _as_dict(event.get("payload"))
    nested = payload.get("serial") if payload else None
    if isinstance(nested, str) and nested.strip():
        return nested.strip()
    return ""


def _detection_bounds(xs: List[float], ys: List[float]) -> Tuple[float, float, float, float]:
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    pad_x = max(1.0, (max_x - min_x) * 0.05)
    pad_y = max(1.0, (max_y - min_y) * 0.05)
    return (min_x - pad_x, max_x + pad_x, min_y - pad_y, max_y + pad_y)


def tracker_frames_by_serial(
    events: List[Any],
) -> Dict[str, Tuple[List[int], Dict[int, List[Tuple[float, float]]], Tuple[float, float, float, float]]]:
    """Group Human tracker pixels by camera serial. Skips ids, colours, and paths."""
    grouped: Dict[str, Dict[int, List[Tuple[float, float]]]] = {}
    for event in events:
        if not isinstance(event, dict):
            continue
        topic = event.get("topic")
        if isinstance(topic, str) and not topic.startswith("dataq/tracker/"):
            continue
        payload = _as_dict(event.get("payload"))
        if not payload:
            continue
        if payload.get("class") != "Human" or payload.get("ignore") is True:
            continue
        if payload.get("active") is False:
            continue
        if "x" not in payload or "y" not in payload:
            continue
        serial = _event_serial(event)
        if not serial:
            continue
        try:
            point = (float(payload["x"]), float(payload["y"]))
            timestamp = int(payload.get("timestamp", event.get("receivedAtMs")))
        except (TypeError, ValueError):
            continue
        grouped.setdefault(serial, {}).setdefault(timestamp, []).append(point)

    packed: Dict[str, Tuple[List[int], Dict[int, List[Tuple[float, float]]], Tuple[float, float, float, float]]] = {}
    for serial, by_ts in grouped.items():
        xs = [point[0] for points in by_ts.values() for point in points]
        ys = [point[1] for points in by_ts.values() for point in points]
        if not xs:
            continue
        packed[serial] = (sorted(by_ts), dict(by_ts), _detection_bounds(xs, ys))
    return packed


def _fetch_json(url: str) -> dict:
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "goteverse-camera-viz"})
    with urlopen(request, timeout=_FETCH_TIMEOUT_S) as response:
        body = json.loads(response.read().decode("utf-8"))
    return body if isinstance(body, dict) else {}


def fetch_tracker_events(serials: List[str]) -> List[dict]:
    since = int(time.time() * 1000) - LIVE_WINDOW_MS

    def one(serial: str) -> List[dict]:
        until = int(time.time() * 1000) + 60_000
        collected: List[dict] = []
        for page in range(_MAX_PAGES):
            query = urlencode({
                "topic": f"dataq/tracker/{serial}",
                "since": str(since),
                "until": str(until),
                "limit": str(_PAGE_LIMIT),
            })
            try:
                body = _fetch_json(f"{CCTV_EVENTS_URL}?{query}")
            except Exception as exc:
                print(f"[camera_data_viz] tracker fetch failed for …{serial[-4:]}: {exc}")
                break
            raw = body.get("events")
            events = [event for event in raw if isinstance(event, dict)] if isinstance(raw, list) else []
            if not events:
                break
            collected.extend(events)
            if len(events) < _PAGE_LIMIT:
                break
            stamps = [
                int(event["receivedAtMs"])
                for event in events
                if isinstance(event.get("receivedAtMs"), (int, float))
            ]
            if not stamps:
                break
            oldest = min(stamps)
            if oldest <= since or oldest >= until:
                break
            until = oldest - 1
            if page == _MAX_PAGES - 1:
                print(f"[camera_data_viz] tracker window truncated for …{serial[-4:]}")
        return collected

    unique = [serial for serial in dict.fromkeys(serials) if serial]
    if not unique:
        return []
    with ThreadPoolExecutor(max_workers=min(8, len(unique))) as pool:
        batches = list(pool.map(one, unique))
    merged: List[dict] = []
    for batch in batches:
        merged.extend(batch)
    return merged


def discover_cctv_cameras() -> List[Tuple[str, str, str]]:
    """(camera id, prim path, deviceSerial) for metre-stage CCTV presets under /World."""
    import omni.usd

    stage = omni.usd.get_context().get_stage()
    if not stage:
        return []
    world = stage.GetPrimAtPath("/World")
    if not world or not world.IsValid():
        return []
    found: List[Tuple[str, str, str]] = []
    for prim in world.GetChildren():
        name = prim.GetName()
        if not name.startswith(CCTV_NAME_PREFIX) or prim.GetTypeName() != "Camera":
            continue
        serial = prim.GetCustomDataByKey("deviceSerial")
        if serial is None:
            continue
        serial_text = str(serial).strip()
        if not serial_text:
            continue
        found.append((name, str(prim.GetPath()), serial_text))
    found.sort(key=lambda item: item[0])
    return found


def _cached_footprint(prim_path: str) -> Optional[Dict[str, Any]]:
    cached = _FOOTPRINT_CACHE.get(prim_path)
    if cached is not None:
        return cached
    from .camera_footprint import compute_camera_footprint

    footprint = compute_camera_footprint(prim_path)
    if footprint:
        _FOOTPRINT_CACHE[prim_path] = footprint
    return footprint


def _mask_grid_to_hull(grid, bbox: Tuple[float, float, float, float], hull_xz: List[Tuple[float, float]]):
    import numpy as np
    from .camera_footprint import point_in_convex_hull

    masked = np.zeros_like(grid, dtype=np.uint8)
    min_x, max_x, min_z, max_z = bbox
    span_x = max(max_x - min_x, 1.0)
    span_z = max(max_z - min_z, 1.0)
    height, width = grid.shape
    for row in range(height):
        for col in range(width):
            wx = min_x + ((col + 0.5) / width) * span_x
            wz = min_z + ((row + 0.5) / height) * span_z
            if point_in_convex_hull(wx, wz, hull_xz):
                masked[row, col] = grid[row, col]
    return masked


def _build_full_timeline_grid(timestamps, frames, bbox, detection_map):
    import numpy as np
    from .density_cloud_runner import _build_display_field
    from .heatmap_aggregation import aggregate_range, build_timeline_bins
    from .heatmap_runner import HEATMAP_GRID_H, HEATMAP_GRID_W

    bins = build_timeline_bins(timestamps, frames, bbox, detection_map)
    if not bins:
        return np.zeros((HEATMAP_GRID_H, HEATMAP_GRID_W), dtype=np.float32)

    grid = aggregate_range(bins, 0, len(bins) - 1)
    display, gmax = _build_display_field(grid)
    if gmax <= 0:
        return np.zeros((HEATMAP_GRID_H, HEATMAP_GRID_W), dtype=np.float32)
    return np.clip(display, 0.0, 1.0).astype(np.float32)


def build_overlay_fields(
    timestamps: List[int],
    frames: Dict[int, List[Tuple[float, float]]],
    camera_id: str,
    footprint: Dict[str, Any],
    detection_map: Optional[Dict],
) -> Optional[Dict[str, Any]]:
    import numpy as np

    if not timestamps or not footprint:
        return None
    display = _build_full_timeline_grid(timestamps, frames, footprint["bbox"], detection_map)
    grid_uint8 = np.round(display * 255.0).astype(np.uint8)
    hull_xz = footprint.get("hull_xz") or []
    if hull_xz:
        grid_uint8 = _mask_grid_to_hull(grid_uint8, footprint["bbox"], hull_xz)
    grid_w, grid_h = _heatmap_grid_size()
    bbox = footprint["bbox"]
    return {
        "cameraId": camera_id,
        "bbox": [float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])],
        "hullXz": [[float(x), float(z)] for x, z in hull_xz],
        "gridW": grid_w,
        "gridH": grid_h,
        "values": [int(value) for value in grid_uint8.reshape(-1)],
    }


def _dispatch_overlay(active: bool, payload: Optional[Dict[str, Any]] = None) -> None:
    from younite.messaging_core_extension.message_utils import dispatch_to_events2

    if active and payload is not None:
        dispatch_to_events2("cameraDataVisualizationMapOverlay", payload)
    else:
        dispatch_to_events2("cameraDataVisualizationMapOverlay", {"active": False})


def start_map_overlay(
    timestamps: List[int],
    frames: Dict[int, List[Tuple[float, float]]],
    camera_id: str,
    footprint: Dict[str, Any],
    detection_map: Optional[Dict],
) -> None:
    fields = build_overlay_fields(timestamps, frames, camera_id, footprint, detection_map)
    if not fields:
        return
    _dispatch_overlay(True, {"active": True, **fields})


def stop_map_overlay() -> None:
    _dispatch_overlay(False)


def _overlay_from_pixels(
    prim_path: str,
    camera_id: str,
    frames: Dict[int, List[Tuple[float, float]]],
) -> Optional[Dict[str, Any]]:
    """Place tracker pixels on the ground the camera can see."""
    import omni.usd
    from pxr import Gf

    from .camera_footprint import (
        HUMAN_HEIGHT_M,
        _find_ground_y,
        _get_camera_intrinsics,
        _get_physx_sqi,
    )

    stage = omni.usd.get_context().get_stage()
    intrinsics = _get_camera_intrinsics(stage, prim_path) if stage else None
    sqi = _get_physx_sqi()
    if not intrinsics or not sqi:
        return None
    cam_pos, rot_mtx, half_h, half_v = intrinsics
    ground_y = _find_ground_y(sqi, cam_pos)
    if ground_y is None:
        return None
    plane_y = float(ground_y) + HUMAN_HEIGHT_M
    cam_x, cam_y, cam_z = float(cam_pos[0]), float(cam_pos[1]), float(cam_pos[2])

    kept: List[Tuple[float, float]] = []
    for points in frames.values():
        for px, py in points:
            if px < 0 or py < 0 or px > _FRAME_W or py > _FRAME_H:
                continue
            u = (px / _FRAME_W - 0.5) * 2.0
            v = (0.5 - py / _FRAME_H) * 2.0
            local_dir = Gf.Vec3d(u * half_h, v * half_v, -1.0).GetNormalized()
            world_dir = rot_mtx.TransformDir(local_dir).GetNormalized()
            dir_y = float(world_dir[1])
            if dir_y >= -1e-4:
                continue
            travel = (plane_y - cam_y) / dir_y
            if travel <= 0.0 or travel > _MAX_HIT_M:
                continue
            hit_x = cam_x + float(world_dir[0]) * travel
            hit_z = cam_z + float(world_dir[2]) * travel
            kept.append((hit_x, hit_z))

    # The ground plane continues across the rink. Keep only hits on the floor
    # this camera can actually see. One cached footprint, not a ray per person.
    footprint = _cached_footprint(prim_path)
    hull = (footprint or {}).get("hull_xz") or []
    if len(hull) < 3:
        return None
    from .camera_footprint import point_in_convex_hull
    kept = [hit for hit in kept if point_in_convex_hull(hit[0], hit[1], hull)]

    if len(kept) < 1:
        return None

    min_x = min(x for x, _ in kept)
    max_x = max(x for x, _ in kept)
    min_z = min(z for _, z in kept)
    max_z = max(z for _, z in kept)
    pad = 1.0
    min_x -= pad
    max_x += pad
    min_z -= pad
    max_z += pad
    span_x = max(max_x - min_x, 2.0)
    span_z = max(max_z - min_z, 2.0)
    max_x = min_x + span_x
    max_z = min_z + span_z

    counts = [0] * (_MAP_GRID * _MAP_GRID)
    for hit_x, hit_z in kept:
        col = min(_MAP_GRID - 1, max(0, int((hit_x - min_x) / span_x * _MAP_GRID)))
        row = min(_MAP_GRID - 1, max(0, int((hit_z - min_z) / span_z * _MAP_GRID)))
        counts[row * _MAP_GRID + col] += 1
    peak = max(counts)
    if peak <= 0:
        return None
    values = [int(round(count * 255.0 / peak)) for count in counts]
    return {
        "cameraId": camera_id,
        "bbox": [float(min_x), float(max_x), float(min_z), float(max_z)],
        "hullXz": [[float(x), float(z)] for x, z in hull],
        "gridW": _MAP_GRID,
        "gridH": _MAP_GRID,
        "values": values,
    }


def start_venue_map_overlays() -> None:
    """Dispatch one layer per CCTV camera that saw people in the live window."""
    overlays: List[Dict[str, Any]] = []
    cameras = discover_cctv_cameras()
    frames_by_serial = tracker_frames_by_serial(
        fetch_tracker_events([serial for _camera_id, _prim_path, serial in cameras])
    ) if cameras else {}

    for camera_id, prim_path, serial in cameras:
        packed = frames_by_serial.get(serial)
        if not packed:
            print(f"[camera_data_viz] no recent people for {camera_id}")
            continue
        _timestamps, frames, _bounds = packed
        fields = _overlay_from_pixels(prim_path, camera_id, frames)
        if fields:
            overlays.append(fields)
            print(
                f"[camera_data_viz] map overlay {camera_id}: "
                f"{sum(len(points) for points in frames.values())} samples, "
                f"{sum(1 for value in fields['values'] if value)} cells"
            )

    if not overlays:
        print("[camera_data_viz] map overlay: no layers")
        _dispatch_overlay(False)
        return
    # One flat message per camera. A nested overlays[] blob is large enough that the
    # livestream drops it, which also hid the original test-camera splat.
    for index, fields in enumerate(overlays):
        payload = {"active": True, **fields}
        if index == 0:
            payload["reset"] = True
        _dispatch_overlay(True, payload)
    print(f"[camera_data_viz] map overlay: {len(overlays)} layers")


def main(
    camera_id: str = MAP_OVERLAY_CAMERA_ID,
    data_source: Optional[List[Any]] = None,
    default_data_path: Optional[Path] = None,
    footprint: Optional[Dict] = None,
    detection_map: Optional[Dict] = None,
) -> None:
    timestamps, frames = _load_detection_data(data_source, default_data_path)
    if not timestamps or not footprint:
        return
    start_map_overlay(timestamps, frames, camera_id, footprint, detection_map)
