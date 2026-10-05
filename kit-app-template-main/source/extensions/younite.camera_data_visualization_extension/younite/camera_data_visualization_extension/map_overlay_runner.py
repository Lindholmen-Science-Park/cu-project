"""
Venue-map sensory overlay — crowd and sound grids for the CU schematic.

Every /World camera with customData.deviceSerial adds layers from the Axis /
DataQ events store. Crowd: tracker feet mapped through that camera's frustum,
counted as people per square metre at one moment, drawn in 3 m patches.
Sound: the camera microphone's LEQ, painted over the floor that camera sees.
One cameraDataVisualizationMapOverlay event per layer.

Fetch helpers are plain HTTP and safe on a worker thread. Projection and
dispatch touch USD / PhysX and must run on the main thread.

Web Twin reads the same USDA serials on its own. This module does not call it.
"""

import json
import math
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# Prototype read API. Same host documented in infra/cctv-mqtt-bridge/docs/EVENTS_API.md.
# Each request returns at most 1000 rows, newest first.
CCTV_EVENTS_URL = "https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/events"
# Tracker rows are stored at most once per person per 30 s, so a few minutes is "now".
LIVE_WINDOW_MS = 5 * 60 * 1000
# Sound summaries arrive about once a minute per microphone.
LIVE_SOUND_WINDOW_MS = 10 * 60 * 1000
SOUND_TOPIC = "axis/{serial}/event/tns:axis/SoundPressureLevel/Summary/$source/AudioSource/AudioDevice0Input0"
_PAGE_LIMIT = 1000
_MAX_PAGES = 2
# A period piles each camera's own tracker topic, one page per day, same as before the chart.
# A busy camera stops at 1000 rows; paging further is what made a week take so long.
_PERIOD_TRACKER_PAGES = 1
# DataQ boxes are normalised to 0..1000 on both axes, whatever the sensor resolution.
_FRAME_UNITS = 1000.0
_MAX_HIT_M = 48.0
# Analysis cell. The colour is people in that square at one moment.
_CELL_M = 1.0
# Map patch. A queue of people in neighbouring metres fills one readable area.
_DISPLAY_CELL_M = 3.0
# Matches the store: at most one sample of each tracked person per 30 s.
OCCUPANCY_BUCKET_MS = 30_000
# A "Human" track that has never moved after this long is a static object (seen: 26 days idle).
_STATIC_TRACK_AGE_S = 600.0
_FETCH_TIMEOUT_S = 8.0

KIND_CROWD = "crowd"
KIND_SOUND = "sound"
_UNITS = {KIND_CROWD: "peoplePerM2", KIND_SOUND: "dB"}

_FOOTPRINT_CACHE: Dict[str, Dict[str, Any]] = {}

Sample = Tuple[int, str, float, float]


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
    if isinstance(topic, str):
        parts = topic.split("/")
        if parts[0] == "dataq" and len(parts) >= 3:
            return parts[2]
        if parts[0] == "axis" and len(parts) >= 2:
            return parts[1]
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


def _foot_point(payload: dict) -> Optional[Tuple[float, float]]:
    """Bottom centre of the box, where the person stands."""
    try:
        if payload.get("bx") is not None and payload.get("by") is not None:
            return float(payload["bx"]), float(payload["by"])
        return (
            float(payload["x"]) + float(payload.get("w") or 0.0) * 0.5,
            float(payload["y"]) + float(payload.get("h") or 0.0),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _is_static_track(payload: dict) -> bool:
    try:
        return float(payload.get("maxSpeed") or 0.0) <= 0.0 and float(payload.get("age") or 0.0) > _STATIC_TRACK_AGE_S
    except (TypeError, ValueError):
        return False


def tracker_frames_by_serial(events: List[Any]) -> Dict[str, List[Sample]]:
    """Human samples per camera: timestamp ms, tracker id, frame x, frame y (feet)."""
    grouped: Dict[str, List[Sample]] = {}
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
        if payload.get("active") is False or _is_static_track(payload):
            continue
        foot = _foot_point(payload)
        serial = _event_serial(event)
        if foot is None or not serial:
            continue
        try:
            timestamp = int(payload.get("timestamp", event.get("receivedAtMs")))
        except (TypeError, ValueError):
            continue
        px, py = foot
        grouped.setdefault(serial, []).append((timestamp, _person_id(payload, timestamp, px, py), px, py))
    return grouped


def sound_leq_by_serial(events: List[Any]) -> Dict[str, List[float]]:
    """LEQ readings (dB) per microphone."""
    grouped: Dict[str, List[float]] = {}
    for event in events:
        if not isinstance(event, dict):
            continue
        topic = event.get("topic")
        if not isinstance(topic, str) or "/SoundPressureLevel/" not in topic:
            continue
        payload = _as_dict(event.get("payload")) or {}
        data = _as_dict((_as_dict(payload.get("message")) or {}).get("data")) or {}
        try:
            leq = float(data.get("LEQ"))
        except (TypeError, ValueError):
            continue
        serial = _event_serial(event)
        if serial and math.isfinite(leq):
            grouped.setdefault(serial, []).append(leq)
    return grouped


def energy_mean_db(values: List[float]) -> Optional[float]:
    """Decibels average as sound energy, not as plain numbers."""
    if not values:
        return None
    mean_power = sum(10.0 ** (value / 10.0) for value in values) / len(values)
    return 10.0 * math.log10(mean_power)


# ── Grids ────────────────────────────────────────────────────────────────────


def peak_people_cells(hits: List[Sample]) -> Dict[Tuple[int, int], int]:
    """Peak people in each 1 m square. A tracker id counts once per 30 s bucket."""
    buckets: Dict[int, Dict[Tuple[int, int], Set[str]]] = defaultdict(lambda: defaultdict(set))
    for timestamp, person_id, hit_x, hit_z in hits:
        bucket = int(timestamp) // OCCUPANCY_BUCKET_MS
        cell = (math.floor(hit_x / _CELL_M), math.floor(hit_z / _CELL_M))
        buckets[bucket][cell].add(person_id)

    peak: Dict[Tuple[int, int], int] = {}
    for cells in buckets.values():
        for cell, people in cells.items():
            count = len(people)
            if count > peak.get(cell, 0):
                peak[cell] = count
    return peak


def metre_cells_to_patches(cells: Dict[Tuple[int, int], float]) -> Dict[Tuple[int, int], float]:
    """Each 3 m patch shows its busiest metre, so a queue reads as an area."""
    span = int(_DISPLAY_CELL_M / _CELL_M)
    patches: Dict[Tuple[int, int], float] = {}
    for (col, row), value in cells.items():
        patch = (math.floor(col / span), math.floor(row / span))
        if value > patches.get(patch, 0.0):
            patches[patch] = value
    return patches


def patch_grid(patches: Dict[Tuple[int, int], float], kind: str) -> Optional[Dict[str, Any]]:
    """Row-major grid over the patches' bounding box. Empty patches are 0."""
    patches = {cell: value for cell, value in patches.items() if value > 0}
    if not patches:
        return None
    cols = [col for col, _row in patches]
    rows = [row for _col, row in patches]
    min_c, max_c = min(cols), max(cols)
    min_r, max_r = min(rows), max(rows)
    grid_w = max_c - min_c + 1
    grid_h = max_r - min_r + 1
    values: List[float] = [0] * (grid_w * grid_h)
    for (col, row), value in patches.items():
        values[(row - min_r) * grid_w + (col - min_c)] = round(float(value), 1)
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
        "unit": _UNITS[kind],
    }


def peak_people_grid(hits: List[Sample]) -> Optional[Dict[str, Any]]:
    return patch_grid(metre_cells_to_patches(peak_people_cells(hits)), KIND_CROWD)


def sound_grid(hull_xz: List[Tuple[float, float]], level_db: float) -> Optional[Dict[str, Any]]:
    """One microphone level over every patch whose centre the camera sees."""
    from .camera_footprint import point_in_convex_hull

    if len(hull_xz) < 3:
        return None
    xs = [x for x, _z in hull_xz]
    zs = [z for _x, z in hull_xz]
    patches: Dict[Tuple[int, int], float] = {}
    for col in range(math.floor(min(xs) / _DISPLAY_CELL_M), math.floor(max(xs) / _DISPLAY_CELL_M) + 1):
        for row in range(math.floor(min(zs) / _DISPLAY_CELL_M), math.floor(max(zs) / _DISPLAY_CELL_M) + 1):
            cx = (col + 0.5) * _DISPLAY_CELL_M
            cz = (row + 0.5) * _DISPLAY_CELL_M
            if point_in_convex_hull(cx, cz, hull_xz):
                patches[(col, row)] = level_db
    return patch_grid(patches, KIND_SOUND)


def layer_payload(kind: str, camera_id: str, hull_xz: List[Tuple[float, float]], grid: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "layerId": f"{kind}:{camera_id}",
        "kind": kind,
        "cameraId": camera_id,
        "hullXz": [[float(x), float(z)] for x, z in hull_xz],
        **grid,
    }


# ── Fetch (worker thread) ────────────────────────────────────────────────────


def fetch_json(url: str) -> dict:
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "goteverse-camera-viz"})
    with urlopen(request, timeout=_FETCH_TIMEOUT_S) as response:
        body = json.loads(response.read().decode("utf-8"))
    return body if isinstance(body, dict) else {}


def fetch_window(topic: Optional[str], since_ms: int, until_ms: int, max_pages: int, label: str) -> List[dict]:
    """Rows in [since, until], newest first, paging back while pages are full."""
    until = until_ms
    collected: List[dict] = []
    for _page in range(max_pages):
        query = {"since": str(since_ms), "until": str(until), "limit": str(_PAGE_LIMIT)}
        if topic:
            query["topic"] = topic
        try:
            body = fetch_json(f"{CCTV_EVENTS_URL}?{urlencode(query)}")
        except Exception as exc:
            print(f"[camera_data_viz] events fetch failed for {label}: {exc}")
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
    return collected


def _fetch_per_serial(serials: List[str], fetch_one: Callable[[str], List[dict]]) -> List[dict]:
    unique = [serial for serial in dict.fromkeys(serials) if serial]
    if not unique:
        return []
    with ThreadPoolExecutor(max_workers=min(8, len(unique))) as pool:
        batches = list(pool.map(fetch_one, unique))
    return [event for batch in batches for event in batch]


def fetch_live_events(serials: List[str]) -> Tuple[List[dict], List[dict]]:
    """Recent tracker rows and sound summaries for each serial."""
    now_ms = int(time.time() * 1000)

    def tracker(serial: str) -> List[dict]:
        return fetch_window(
            f"dataq/tracker/{serial}", now_ms - LIVE_WINDOW_MS, now_ms + 60_000, _MAX_PAGES, f"…{serial[-4:]}"
        )

    def sound(serial: str) -> List[dict]:
        return fetch_window(
            SOUND_TOPIC.format(serial=serial), now_ms - LIVE_SOUND_WINDOW_MS, now_ms + 60_000, 1,
            f"sound …{serial[-4:]}",
        )

    return _fetch_per_serial(serials, tracker), _fetch_per_serial(serials, sound)


def fetch_period_events(
    serials: List[str], windows: List[Tuple[int, int]]
) -> Tuple[List[dict], List[dict]]:
    """Tracker rows for each day, plus one sound page for the whole span.

    Sound is one colour across the camera's floor, so a week does not need a
    page per day. Tracker stays one page per day, which is what the map used
    before the hourly chart.
    """
    if not windows:
        return [], []
    span_since = min(since for since, _until in windows)
    span_until = max(until for _since, until in windows)

    def one(serial: str) -> Tuple[List[dict], List[dict]]:
        tracker: List[dict] = []
        for since_ms, until_ms in windows:
            tracker.extend(
                fetch_window(
                    f"dataq/tracker/{serial}", since_ms, until_ms, _PERIOD_TRACKER_PAGES, f"…{serial[-4:]}"
                )
            )
        sound = fetch_window(
            SOUND_TOPIC.format(serial=serial), span_since, span_until, 1, f"sound …{serial[-4:]}"
        )
        return tracker, sound

    unique = [serial for serial in dict.fromkeys(serials) if serial]
    if not unique:
        return [], []
    with ThreadPoolExecutor(max_workers=min(8, len(unique))) as pool:
        batches = list(pool.map(one, unique))
    tracker = [event for rows, _sound in batches for event in rows]
    sound = [event for _rows, rows in batches for event in rows]
    return tracker, sound


# ── Projection + dispatch (main thread) ──────────────────────────────────────


def discover_cctv_cameras() -> List[Tuple[str, str, str]]:
    """(camera id, prim path, deviceSerial) for every /World camera wired to a real device."""
    import omni.usd

    stage = omni.usd.get_context().get_stage()
    if not stage:
        return []
    world = stage.GetPrimAtPath("/World")
    if not world or not world.IsValid():
        return []
    found: List[Tuple[str, str, str]] = []
    for prim in world.GetChildren():
        if prim.GetTypeName() != "Camera":
            continue
        serial = prim.GetCustomDataByKey("deviceSerial")
        serial_text = str(serial).strip() if serial is not None else ""
        if not serial_text:
            continue
        found.append((prim.GetName(), str(prim.GetPath()), serial_text))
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


GroundProjector = Tuple[Callable[[List[Sample]], List[Sample]], List[Tuple[float, float]]]


def ground_projector(prim_path: str) -> Optional[GroundProjector]:
    """Map frame feet to floor XZ for one camera, kept only inside its footprint."""
    import omni.usd
    from pxr import Gf

    from .camera_footprint import _get_camera_intrinsics, point_in_convex_hull

    stage = omni.usd.get_context().get_stage()
    intrinsics = _get_camera_intrinsics(stage, prim_path) if stage else None
    footprint = _cached_footprint(prim_path)
    hull = (footprint or {}).get("hull_xz") or []
    if not intrinsics or len(hull) < 3:
        return None
    cam_pos, rot_mtx, half_h, half_v = intrinsics
    plane_y = float(footprint["ground_y"])
    cam_x, cam_y, cam_z = float(cam_pos[0]), float(cam_pos[1]), float(cam_pos[2])

    def project(samples: List[Sample]) -> List[Sample]:
        kept: List[Sample] = []
        for timestamp, person_id, px, py in samples:
            if px < 0 or py < 0 or px > _FRAME_UNITS or py > _FRAME_UNITS:
                continue
            u = (px / _FRAME_UNITS - 0.5) * 2.0
            v = (0.5 - py / _FRAME_UNITS) * 2.0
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
            # The floor plane continues across the rink; keep the floor this camera sees.
            if point_in_convex_hull(hit_x, hit_z, hull):
                kept.append((timestamp, person_id, hit_x, hit_z))
        return kept

    return project, hull


def build_live_layers(
    cameras: List[Tuple[str, str, str]],
    tracker_events: List[dict],
    sound_events: List[dict],
) -> List[Dict[str, Any]]:
    frames = tracker_frames_by_serial(tracker_events)
    leq = sound_leq_by_serial(sound_events)
    layers: List[Dict[str, Any]] = []
    for camera_id, prim_path, serial in cameras:
        projector = ground_projector(prim_path)
        if not projector:
            continue
        project, hull = projector
        crowd = peak_people_grid(project(frames.get(serial, [])))
        if crowd:
            layers.append(layer_payload(KIND_CROWD, camera_id, hull, crowd))
        level = energy_mean_db(leq.get(serial, []))
        sound = sound_grid(hull, level) if level is not None else None
        if sound:
            layers.append(layer_payload(KIND_SOUND, camera_id, hull, sound))
    return layers


def _dispatch(payload: Dict[str, Any]) -> None:
    from younite.messaging_core_extension.message_utils import dispatch_to_events2

    dispatch_to_events2("cameraDataVisualizationMapOverlay", payload)


def dispatch_layers(layers: List[Dict[str, Any]], meta: Dict[str, Any]) -> None:
    """One flat message per layer; the first replaces what the map shows.

    A nested overlays[] blob is large enough that the livestream drops it.
    """
    if not layers:
        _dispatch({"active": True, "reset": True, "empty": True, **meta})
        return
    for index, layer in enumerate(layers):
        payload = {"active": True, **meta, **layer}
        if index == 0:
            payload["reset"] = True
        _dispatch(payload)
    crowd = sum(1 for layer in layers if layer["kind"] == KIND_CROWD)
    print(
        f"[camera_data_viz] map overlay {meta.get('window')} hour={meta.get('hour')}: "
        f"{crowd} crowd, {len(layers) - crowd} sound layers"
    )


def stop_map_overlay() -> None:
    _dispatch({"active": False})
