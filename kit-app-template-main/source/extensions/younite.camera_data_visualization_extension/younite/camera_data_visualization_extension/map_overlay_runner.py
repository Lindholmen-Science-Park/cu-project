"""
Venue-map sensory overlay — crowd-density grids for the CU schematic.

Placed CCTV cameras (camera_cctv_* with customData.deviceSerial) each add a
layer from recent Axis tracker pixels, mapped through that camera's frustum.
The recorded test-camera clip is not part of this overlay.
One cameraDataVisualizationMapOverlay event per camera. Counts are people per
square metre at one moment. The map draws those counts in 3 m patches.

Web Twin reads the same USDA serials on its own. This module does not call it.
Sound areas can reuse the grid contract with a different kind.
"""

import json
import math
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# Recorded clip target. Heatmap / density cloud / sphere tracker stay on this camera.
MAP_OVERLAY_CAMERA_ID = "camera_main_entrance_exit"

# Prototype read API. Same host documented in infra/cctv-mqtt-bridge/docs/EVENTS_API.md.
# Tracker rows are stored about once per object per 30s. The venue map piles the last day.
# Each request returns at most 1000 rows, newest first. Two pages keep the toggle
# from blocking on a full day of samples; quiet cameras still reach back 24 hours.
CCTV_EVENTS_URL = "https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/events"
# Tracker rows are stored at most once per person per 30 s, so a few minutes is "now".
LIVE_WINDOW_MS = 5 * 60 * 1000
HISTORY_MAX_AGE_DAYS = 90
HISTORY_MAX_SPAN_DAYS = 7
_PAGE_LIMIT = 1000
_MAX_PAGES = 2
_RANGE_PAGES = 1
# Axis P3285-LVE max frame. Pixel x,y are in this image, not a crop of whoever was seen.
_FRAME_W = 1920.0
_FRAME_H = 1080.0
_MAX_HIT_M = 48.0
# Analysis cell. The colour is people in that square at one moment.
_CELL_M = 1.0
# Map patch. A queue of people in neighbouring metres fills one readable area.
_DISPLAY_CELL_M = 3.0
# Matches the store: at most one sample of each tracked person per 30 s.
_OCCUPANCY_BUCKET_MS = 30_000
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


def _person_id(payload: dict, timestamp: int, px: float, py: float) -> str:
    raw = payload.get("id")
    if raw is not None and str(raw).strip():
        return str(raw).strip()
    return f"{timestamp}:{px}:{py}"


def tracker_frames_by_serial(
    events: List[Any],
) -> Dict[str, List[Tuple[int, str, float, float]]]:
    """Human samples per camera: timestamp ms, tracker id, pixel x, pixel y."""
    grouped: Dict[str, List[Tuple[int, str, float, float]]] = {}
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
            px = float(payload["x"])
            py = float(payload["y"])
            timestamp = int(payload.get("timestamp", event.get("receivedAtMs")))
        except (TypeError, ValueError):
            continue
        grouped.setdefault(serial, []).append((timestamp, _person_id(payload, timestamp, px, py), px, py))
    return grouped


def _display_cell(metre_x: int, metre_z: int) -> Tuple[int, int]:
    """Group 1 m analysis cells into the larger patch drawn on the map."""
    span = int(_DISPLAY_CELL_M / _CELL_M)
    return (math.floor(metre_x / span), math.floor(metre_z / span))


def peak_people_grid(
    hits: List[Tuple[int, str, float, float]],
) -> Optional[Dict[str, Any]]:
    """Peak people in each 1 m square, drawn as the busiest metre in each 3 m patch.

    A tracker id counts once per 30 s bucket, so someone waiting in line does not
    pile up a sample every half-minute. Neighbouring metres share one map patch,
    so a queue reads as an area. The patch colour is still that busiest metre.
    """
    buckets: Dict[int, Dict[Tuple[int, int], Set[str]]] = defaultdict(lambda: defaultdict(set))
    for timestamp, person_id, hit_x, hit_z in hits:
        bucket = int(timestamp) // _OCCUPANCY_BUCKET_MS
        cell = (math.floor(hit_x / _CELL_M), math.floor(hit_z / _CELL_M))
        buckets[bucket][cell].add(person_id)

    peak: Dict[Tuple[int, int], int] = {}
    for cells in buckets.values():
        for cell, people in cells.items():
            count = len(people)
            if count > peak.get(cell, 0):
                peak[cell] = count
    if not peak:
        return None

    display: Dict[Tuple[int, int], int] = {}
    for (col, row), count in peak.items():
        patch = _display_cell(col, row)
        if count > display.get(patch, 0):
            display[patch] = count

    cols = [col for col, _row in display]
    rows = [row for _col, row in display]
    min_c, max_c = min(cols), max(cols)
    min_r, max_r = min(rows), max(rows)
    grid_w = max_c - min_c + 1
    grid_h = max_r - min_r + 1
    values = [0] * (grid_w * grid_h)
    for (col, row), count in display.items():
        values[(row - min_r) * grid_w + (col - min_c)] = count
    return {
        "bbox": [
            float(min_c * _DISPLAY_CELL_M),
            float((max_c + 1) * _DISPLAY_CELL_M),
            float(min_r * _DISPLAY_CELL_M),
            float((max_r + 1) * _DISPLAY_CELL_M),
        ],
        "gridW": grid_w,
        "gridH": grid_h,
        "values": values,
        "unit": "peoplePerM2",
    }


def _fetch_json(url: str) -> dict:
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "goteverse-camera-viz"})
    with urlopen(request, timeout=_FETCH_TIMEOUT_S) as response:
        body = json.loads(response.read().decode("utf-8"))
    return body if isinstance(body, dict) else {}


def _last_sunday(year: int, month: int) -> date:
    last = date(year, month, 31)
    return last - timedelta(days=(last.weekday() + 1) % 7)


def _stockholm_offset(civil: date) -> timedelta:
    """CET or CEST at local midnight. Kit Python has no tzdata, so this is the EU rule."""
    if _last_sunday(civil.year, 3) < civil <= _last_sunday(civil.year, 10):
        return timedelta(hours=2)
    return timedelta(hours=1)


def _stockholm_today() -> date:
    now_utc = datetime.now(timezone.utc)
    spring = _last_sunday(now_utc.year, 3)
    autumn = _last_sunday(now_utc.year, 10)
    dst_start = datetime(spring.year, spring.month, spring.day, 1, tzinfo=timezone.utc)
    dst_end = datetime(autumn.year, autumn.month, autumn.day, 1, tzinfo=timezone.utc)
    offset = timedelta(hours=2) if dst_start <= now_utc < dst_end else timedelta(hours=1)
    return now_utc.astimezone(timezone(offset)).date()


def _civil_bounds(picked: date) -> Tuple[int, int]:
    start = datetime(
        picked.year, picked.month, picked.day, tzinfo=timezone(_stockholm_offset(picked))
    )
    next_day = picked + timedelta(days=1)
    end = datetime(
        next_day.year, next_day.month, next_day.day, tzinfo=timezone(_stockholm_offset(next_day))
    )
    return int(start.timestamp() * 1000), int(end.timestamp() * 1000) - 1


def _parse_civil(value: Optional[str]) -> Optional[date]:
    try:
        return datetime.strptime(value or "", "%Y-%m-%d").date()
    except ValueError:
        print(f"[camera_data_viz] map overlay ignored date {value!r}")
        return None


def resolve_tracker_windows(
    window: str, day: Optional[str], end: Optional[str] = None
) -> Optional[List[Tuple[int, int]]]:
    """Live is one short window. A period is one Stockholm day per selected date, at most a week."""
    if window in ("day", "range"):
        start = _parse_civil(day)
        if start is None:
            return None
        finish = _parse_civil(end) if window == "range" and end else start
        if finish is None:
            return None
        if finish < start:
            print(f"[camera_data_viz] map overlay period {start}…{finish} is reversed")
            return None
        span = (finish - start).days + 1
        if span > HISTORY_MAX_SPAN_DAYS:
            print(f"[camera_data_viz] map overlay period is {span} days; max is {HISTORY_MAX_SPAN_DAYS}")
            return None
        today = _stockholm_today()
        oldest = today - timedelta(days=HISTORY_MAX_AGE_DAYS)
        if start < oldest or finish > today:
            print(f"[camera_data_viz] map overlay period {start}…{finish} is outside {oldest}…{today}")
            return None
        windows: List[Tuple[int, int]] = []
        cursor = start
        while cursor <= finish:
            windows.append(_civil_bounds(cursor))
            cursor += timedelta(days=1)
        return windows
    now_ms = int(time.time() * 1000)
    return [(now_ms - LIVE_WINDOW_MS, now_ms + 60_000)]


def _fetch_serial_window(serial: str, since_ms: int, until_ms: int, max_pages: int) -> List[dict]:
    until = until_ms
    collected: List[dict] = []
    for page in range(max_pages):
        query = urlencode({
            "topic": f"dataq/tracker/{serial}",
            "since": str(since_ms),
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
        if oldest <= since_ms or oldest >= until:
            break
        until = oldest - 1
        if page == max_pages - 1:
            print(f"[camera_data_viz] tracker window truncated for …{serial[-4:]}")
    return collected


def fetch_tracker_events(
    serials: List[str],
    windows: List[Tuple[int, int]],
    max_pages: int,
) -> List[dict]:
    def one(serial: str) -> List[dict]:
        collected: List[dict] = []
        for since_ms, until_ms in windows:
            collected.extend(_fetch_serial_window(serial, since_ms, until_ms, max_pages))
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
    samples: List[Tuple[int, str, float, float]],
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

    kept: List[Tuple[int, str, float, float]] = []
    for timestamp, person_id, px, py in samples:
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
        kept.append((timestamp, person_id, hit_x, hit_z))

    # The ground plane continues across the rink. Keep only hits on the floor
    # this camera can actually see. One cached footprint, not a ray per person.
    footprint = _cached_footprint(prim_path)
    hull = (footprint or {}).get("hull_xz") or []
    if len(hull) < 3:
        return None
    from .camera_footprint import point_in_convex_hull
    kept = [hit for hit in kept if point_in_convex_hull(hit[2], hit[3], hull)]
    grid = peak_people_grid(kept)
    if not grid:
        return None
    return {
        "cameraId": camera_id,
        "hullXz": [[float(x), float(z)] for x, z in hull],
        **grid,
    }


def start_venue_map_overlays(
    window: str = "live", day: Optional[str] = None, end: Optional[str] = None
) -> bool:
    """Dispatch one layer per CCTV camera. Returns false when the requested window is rejected."""
    windows = resolve_tracker_windows(window, day, end)
    if not windows:
        _dispatch_overlay(False)
        return False
    max_pages = _RANGE_PAGES if window in ("day", "range") else _MAX_PAGES
    overlays: List[Dict[str, Any]] = []
    cameras = discover_cctv_cameras()
    frames_by_serial = tracker_frames_by_serial(
        fetch_tracker_events(
            [serial for _camera_id, _prim_path, serial in cameras],
            windows,
            max_pages,
        )
    ) if cameras else {}

    for camera_id, prim_path, serial in cameras:
        samples = frames_by_serial.get(serial)
        if not samples:
            print(f"[camera_data_viz] no recent people for {camera_id}")
            continue
        fields = _overlay_from_pixels(prim_path, camera_id, samples)
        if fields:
            overlays.append(fields)
            busiest = max(fields["values"])
            print(
                f"[camera_data_viz] map overlay {camera_id}: "
                f"{len(samples)} samples, "
                f"{sum(1 for value in fields['values'] if value)} cells, "
                f"busiest {busiest}/m²"
            )

    if not overlays:
        print("[camera_data_viz] map overlay: no layers")
        _dispatch_overlay(False)
        return True
    # One flat message per camera. A nested overlays[] blob is large enough that the
    # livestream drops it, which also hid the original test-camera splat.
    for index, fields in enumerate(overlays):
        payload = {"active": True, **fields}
        if index == 0:
            payload["reset"] = True
        _dispatch_overlay(True, payload)
    print(f"[camera_data_viz] map overlay: {len(overlays)} layers")
    return True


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
