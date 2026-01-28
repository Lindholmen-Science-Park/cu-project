"""
Minimal Human Playback (Omniverse) - Extension module.
- Reads mqtt_messages.json (default) or data from API in future.
- Uses payload JSON with fields: id, timestamp (ms), x, y, active
- Groups by timestamp and updates all spheres for that frame
- Stable random color per id
- No USD timeline binding
"""

import json
from pathlib import Path
from collections import defaultdict
from typing import Optional, List, Any

import omni.kit.app
import omni.usd
from pxr import UsdGeom, Gf, Usd

# -----------------------------
# CONFIG
# -----------------------------
ROOT_PATH_BASE = "/World/Humans"
SPHERE_RADIUS = 25.0

def get_camera_data_point_path(camera_id: str) -> str:
    """Get the USD path for the camera data point Xform based on camera_id."""
    return f"/World/{camera_id}"

def get_sphere_root_path(camera_id: str) -> str:
    """Get the USD path for spheres root based on camera_id."""
    return f"{ROOT_PATH_BASE}/{camera_id}"

SCALE = 1
Y_HEIGHT = 25.0
USE_Y_AS_Z = True
FPS = 20.0
PLAY_EVERY_NTH_TIMESTAMP = 1
LERP_SPEED = 0.15

# -----------------------------
# Helpers
# -----------------------------
def _stable_color_for_id(human_id: str):
    h = abs(hash(str(human_id)))
    r = ((h >>  0) & 255) / 255.0
    g = ((h >>  8) & 255) / 255.0
    b = ((h >> 16) & 255) / 255.0
    if max(r, g, b) < 0.35:
        r = min(1.0, r + 0.4)
        g = min(1.0, g + 0.4)
        b = min(1.0, b + 0.4)
    return (r, g, b)

def _ensure_xform_translate(prim):
    xform = UsdGeom.Xformable(prim)
    ops = xform.GetOrderedXformOps()
    for op in ops:
        if op.GetOpType() == UsdGeom.XformOp.TypeTranslate:
            return op
    xform.ClearXformOpOrder()
    return xform.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble)

def _set_visible(prim, visible: bool):
    img = UsdGeom.Imageable(prim)
    if visible:
        img.MakeVisible()
    else:
        vis = img.GetVisibilityAttr()
        if not vis:
            vis = img.CreateVisibilityAttr()
        vis.Set(UsdGeom.Tokens.invisible)

def _calculate_focal_point_from_data(rows):
    if not rows:
        return (0.0, 0.0)
    sum_x = sum(r["x"] for r in rows)
    sum_y = sum(r["y"] for r in rows)
    count = len(rows)
    if count == 0:
        return (0.0, 0.0)
    print(f"[Playback] Calculated focal point from tracker data: ({sum_x/count:.2f}, {sum_y/count:.2f}) from {count} detections")
    return (sum_x / count, sum_y / count)

def _get_camera_data_point_position(stage, camera_id: str):
    camera_path = get_camera_data_point_path(camera_id)
    prim = stage.GetPrimAtPath(camera_path)
    if not prim or not prim.IsValid():
        print(f"WARNING: Camera Xform not found at {camera_path}, using origin (0,0,0)")
        return Gf.Vec3d(0.0, 0.0, 0.0)
    xform = UsdGeom.Xformable(prim)
    time_code = Usd.TimeCode.Default()
    world_transform = xform.ComputeLocalToWorldTransform(time_code)
    world_pos = world_transform.ExtractTranslation()
    print(f"[Playback] Camera '{camera_id}' Xform found at: ({world_pos[0]:.2f}, {world_pos[1]:.2f}, {world_pos[2]:.2f})")
    return Gf.Vec3d(world_pos)

def _create_or_get_sphere(stage, human_id: str, camera_id: str):
    sphere_root = get_sphere_root_path(camera_id)
    prim_path = f"{sphere_root}/Human_{human_id}"
    prim = stage.GetPrimAtPath(prim_path)
    if prim and prim.IsValid():
        return prim
    UsdGeom.Xform.Define(stage, sphere_root)
    sphere = UsdGeom.Sphere.Define(stage, prim_path)
    sphere.CreateRadiusAttr(SPHERE_RADIUS)
    prim = stage.GetPrimAtPath(prim_path)
    gprim = UsdGeom.Gprim(prim)
    color = _stable_color_for_id(human_id)
    gprim.CreateDisplayColorAttr([Gf.Vec3f(*color)])
    _ensure_xform_translate(prim)
    return prim

def _payload_to_dict(payload):
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, str):
        payload = payload.strip()
        if not payload:
            return None
        try:
            return json.loads(payload)
        except Exception:
            return None
    return None

def load_tracker_rows(json_path: str) -> List[dict]:
    p = Path(json_path)
    print(f"[Playback] load_tracker_rows: reading {p}")
    with p.open("r", encoding="utf-8") as f:
        messages = json.load(f)
    print(f"[Playback] load_tracker_rows: file has {len(messages)} messages")
    rows = []
    for msg in messages:
        payload = _payload_to_dict(msg.get("payload"))
        if not payload or "id" not in payload or "timestamp" not in payload or "x" not in payload or "y" not in payload:
            continue
        try:
            ts = int(payload["timestamp"])
        except Exception:
            continue
        rows.append({
            "timestamp": ts,
            "id": str(payload["id"]),
            "x": float(payload.get("x", 0.0)),
            "y": float(payload.get("y", 0.0)),
            "active": bool(payload.get("active", True)),
        })
    rows.sort(key=lambda r: r["timestamp"])
    print(f"[Playback] load_tracker_rows: extracted {len(rows)} tracker rows (payload must have id, timestamp, x, y)")
    return rows

def load_tracker_rows_from_data(messages: List[Any]) -> List[dict]:
    rows = []
    for msg in messages:
        payload = _payload_to_dict(msg.get("payload"))
        if not payload or "id" not in payload or "timestamp" not in payload or "x" not in payload or "y" not in payload:
            continue
        try:
            ts = int(payload["timestamp"])
        except Exception:
            continue
        rows.append({
            "timestamp": ts,
            "id": str(payload["id"]),
            "x": float(payload.get("x", 0.0)),
            "y": float(payload.get("y", 0.0)),
            "active": bool(payload.get("active", True)),
        })
    rows.sort(key=lambda r: r["timestamp"])
    return rows

def group_by_timestamp(rows):
    grouped = defaultdict(list)
    for r in rows:
        grouped[r["timestamp"]].append(r)
    return sorted(grouped.keys()), grouped


# -----------------------------
# Playback state
# -----------------------------
_subscription = None
_state = {
    "timestamps": [],
    "grouped": {},
    "idx": 0,
    "accum": 0.0,
    "dt_target": 1.0 / FPS,
    "frame_skip": PLAY_EVERY_NTH_TIMESTAMP,
    "spheres": {},
    "sphere_positions": {},
    "sphere_targets": {},
    "center_offset": None,
    "focal_point": None,
    "playing": False,
    "loop": True,
    "camera_id": None,
}

def start_playback(rows: List[dict], camera_id: str = "camera_data_point"):
    global _subscription
    print(f"[Playback] start_playback() called: {len(rows)} rows, camera_id={camera_id}")
    stage = omni.usd.get_context().get_stage()
    if not stage:
        print("[Playback] ERROR: No USD stage. Open/create a scene first.")
        raise RuntimeError("No USD stage. Open/create a scene first.")
    print(f"[Playback] Stage: {stage.GetRootLayer().identifier if stage else 'none'}")
    timestamps, grouped = group_by_timestamp(rows)
    print(f"[Playback] Grouped into {len(timestamps)} unique timestamps")
    if not timestamps:
        print("[Playback] ERROR: No usable tracker rows found (id/timestamp/x/y).")
        raise RuntimeError("No usable tracker rows found (id/timestamp/x/y).")
    _state["camera_id"] = camera_id
    _state["focal_point"] = _calculate_focal_point_from_data(rows)
    _state["center_offset"] = _get_camera_data_point_position(stage, camera_id)
    _state["timestamps"] = timestamps
    _state["grouped"] = grouped
    _state["idx"] = 0
    _state["accum"] = 0.0
    _state["spheres"] = {}
    _state["sphere_positions"] = {}
    _state["sphere_targets"] = {}
    _state["playing"] = True
    _state["loop"] = True
    app = omni.kit.app.get_app()
    _subscription = app.get_update_event_stream().create_subscription_to_pop(_on_update, name="HumanPlayback")
    print(f"[Playback] Camera '{camera_id}': Loaded {len(rows)} rows, {len(timestamps)} unique timestamps.")
    print(f"[Playback] Playing at {FPS} fps, looping: {_state['loop']}")
    print("[Playback] Update subscription created - spheres will appear and animate over time")

def stop_playback():
    global _subscription
    _state["playing"] = False
    if _subscription:
        _subscription = None
    
    # Remove all spheres from the stage
    try:
        stage = omni.usd.get_context().get_stage()
        if stage and _state.get("camera_id"):
            camera_id = _state["camera_id"]
            sphere_root_path = get_sphere_root_path(camera_id)
            root_prim = stage.GetPrimAtPath(sphere_root_path)
            if root_prim and root_prim.IsValid():
                # Delete the entire root Xform (this removes all child spheres)
                stage.RemovePrim(sphere_root_path)
                print(f"[Playback] Removed all spheres for camera '{camera_id}' from {sphere_root_path}")
    except Exception as e:
        print(f"[Playback] Error removing spheres: {e}")
    
    # Clear state
    _state["spheres"] = {}
    _state["sphere_positions"] = {}
    _state["sphere_targets"] = {}
    _state["camera_id"] = None
    
    print("[Playback] Stopped.")

def _on_update(e):
    stage = omni.usd.get_context().get_stage()
    if not stage or not _state["playing"]:
        return
    dt = float(getattr(e, "dt", 0.0)) if e else 0.0
    if dt <= 0.0:
        dt = 1.0 / 60.0
    _state["accum"] += dt
    if _state["accum"] >= _state["dt_target"]:
        _state["accum"] = 0.0
        timestamps = _state["timestamps"]
        if _state["idx"] >= len(timestamps):
            if _state["loop"]:
                _state["idx"] = 0
                _state["accum"] = 0.0
                _state["sphere_targets"] = {}
                print("[Playback] Looping back to start...")
            else:
                print("[Playback] Done.")
                stop_playback()
                return
        t = timestamps[_state["idx"]]
        _state["idx"] += _state["frame_skip"]
        batch = _state["grouped"][t]
        by_id = {}
        for r in batch:
            by_id[r["id"]] = r
        camera_id = _state["camera_id"]
        for human_id, r in by_id.items():
            prim = _state["spheres"].get(human_id)
            if prim is None or not prim.IsValid():
                prim = _create_or_get_sphere(stage, human_id, camera_id)
                _state["spheres"][human_id] = prim
            if not r["active"]:
                _set_visible(prim, False)
                if human_id in _state["sphere_targets"]:
                    del _state["sphere_targets"][human_id]
                continue
            _set_visible(prim, True)
            focal = _state["focal_point"]
            relative_x = r["x"] - focal[0] if focal else r["x"]
            relative_y = r["y"] - focal[1] if focal else r["y"]
            target_sx = relative_x * SCALE
            target_sy = Y_HEIGHT
            target_sz = relative_y * SCALE if USE_Y_AS_Z else 0.0
            center = _state["center_offset"]
            if center is not None:
                target_sx += center[0]
                target_sy += center[1]
                target_sz += center[2]
            _state["sphere_targets"][human_id] = (target_sx, target_sy, target_sz)
    for human_id, prim in _state["spheres"].items():
        if not prim or not prim.IsValid():
            continue
        target_pos = _state["sphere_targets"].get(human_id)
        if target_pos is None:
            continue
        current_pos = _state["sphere_positions"].get(human_id)
        if current_pos is None:
            current_pos = target_pos
            _state["sphere_positions"][human_id] = current_pos
        else:
            cx, cy, cz = current_pos
            tx, ty, tz = target_pos
            new_x = cx + (tx - cx) * LERP_SPEED
            new_y = cy + (ty - cy) * LERP_SPEED
            new_z = cz + (tz - cz) * LERP_SPEED
            current_pos = (new_x, new_y, new_z)
            _state["sphere_positions"][human_id] = current_pos
        translate_op = _ensure_xform_translate(prim)
        translate_op.Set(Gf.Vec3d(current_pos[0], current_pos[1], current_pos[2]))


# -----------------------------
# Public API
# -----------------------------
def main(
    camera_id: str = "camera_data_point",
    data_source: Optional[List[Any]] = None,
    default_data_path: Optional[Path] = None,
):
    """
    Main entry point for camera data visualization.
    default_data_path: Path to mqtt_messages.json (e.g. extension data dir).
                      Used when data_source is None. In future, data can come from API.
    """
    print(f"[Playback] main() called: camera_id={camera_id}, data_source={'yes' if data_source else 'no'}, default_data_path={default_data_path}")
    try:
        if data_source is not None:
            print("[Playback] Loading rows from data_source")
            rows = load_tracker_rows_from_data(data_source)
            print(f"[Playback] Loaded {len(rows)} rows from data_source")
        else:
            json_path = default_data_path if default_data_path is not None else Path(__file__).parent / "data" / "mqtt_messages.json"
            json_path = Path(json_path)
            print(f"[Playback] Loading from JSON: {json_path}, exists={json_path.exists()}")
            if not json_path.exists():
                print(f"ERROR: JSON file not found: {json_path}")
                return
            rows = load_tracker_rows(str(json_path))
            print(f"[Playback] Loaded {len(rows)} rows from JSON")
        if not rows:
            print(f"ERROR: No tracker rows found for camera '{camera_id}'.")
            return
        print(f"[Playback] Calling start_playback(rows={len(rows)}, camera_id={camera_id})")
        start_playback(rows, camera_id=camera_id)
        print("[Playback] main() finished successfully")
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()
