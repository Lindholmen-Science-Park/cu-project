"""
Minimal Human Playback (Omniverse)
- Reads mqtt_messages.json (list of messages)
- Uses payload JSON with fields: id, timestamp (ms), x, y, active
- Groups by timestamp and updates all spheres for that frame
- Stable random color per id
- No external helper modules, no USD timeline binding
"""

import json
import time
from pathlib import Path
from collections import defaultdict

import omni.kit.app
import omni.usd
from pxr import UsdGeom, Gf, Usd

# -----------------------------
# CONFIG
# -----------------------------
SCRIPT_DIR = Path(__file__).parent
JSON_PATH = SCRIPT_DIR / "mqtt_messages.json"  # Relative to script location (will be replaced by API calls)
ROOT_PATH_BASE = "/World/Humans"  # Base path for spheres, will be extended with camera_id
SPHERE_RADIUS = 25.0

def get_camera_data_point_path(camera_id: str) -> str:
    """Get the USD path for the camera data point Xform based on camera_id."""
    return f"/World/{camera_id}"

def get_sphere_root_path(camera_id: str) -> str:
    """Get the USD path for spheres root based on camera_id."""
    return f"{ROOT_PATH_BASE}/{camera_id}"

# Map pixel-ish coordinates to scene coords
# (Your data x,y are large ints; scale down so you can see movement nicely)
SCALE = 1     # 1 unit in data -> 0.01 meters in scene
Y_HEIGHT = 25.0     # spheres on ground plane
USE_Y_AS_Z = True  # map (x,y) -> (X,Z) so it moves on ground plane

# Playback
FPS = 20.0                 # how fast to step timestamps (visual playback)
PLAY_EVERY_NTH_TIMESTAMP = 1  # set to 2,3,5 if too many frames

# Smooth interpolation
LERP_SPEED = 0.15  # Interpolation speed (0.0-1.0). Higher = faster, smoother movement. 0.15 = smooth slide

# -----------------------------
# Helpers
# -----------------------------
def _stable_color_for_id(human_id: str):
    """Stable bright-ish RGB color in [0..1] based on id."""
    h = abs(hash(str(human_id)))
    # Simple deterministic channels
    r = ((h >>  0) & 255) / 255.0
    g = ((h >>  8) & 255) / 255.0
    b = ((h >> 16) & 255) / 255.0
    # Boost if too dark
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
    # Create translate op if missing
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
    """
    Calculate the focal point (centroid) of all tracker data.
    This represents the center of all detections - the camera's focal point.
    Returns (focal_x, focal_y) in data coordinates.
    """
    if not rows:
        return (0.0, 0.0)
    
    sum_x = 0.0
    sum_y = 0.0
    count = 0
    
    for r in rows:
        sum_x += r["x"]
        sum_y += r["y"]
        count += 1
    
    if count == 0:
        return (0.0, 0.0)
    
    focal_x = sum_x / count
    focal_y = sum_y / count
    
    print(f"[Playback] Calculated focal point from tracker data: ({focal_x:.2f}, {focal_y:.2f}) from {count} detections")
    return (focal_x, focal_y)

def _get_camera_data_point_position(stage, camera_id: str):
    """Get the world position of the camera data point Xform based on camera_id."""
    camera_path = get_camera_data_point_path(camera_id)
    prim = stage.GetPrimAtPath(camera_path)
    if not prim or not prim.IsValid():
        print(f"WARNING: Camera Xform not found at {camera_path}, using origin (0,0,0)")
        return Gf.Vec3d(0.0, 0.0, 0.0)
    
    xform = UsdGeom.Xformable(prim)
    # Get the local-to-world transform
    time_code = Usd.TimeCode.Default()
    world_transform = xform.ComputeLocalToWorldTransform(time_code)
    # Extract translation (position)
    world_pos = world_transform.ExtractTranslation()
    print(f"[Playback] Camera '{camera_id}' Xform found at: ({world_pos[0]:.2f}, {world_pos[1]:.2f}, {world_pos[2]:.2f})")
    return Gf.Vec3d(world_pos)

def _create_or_get_sphere(stage, human_id: str, camera_id: str):
    """Create or get a sphere for a human, scoped to a specific camera."""
    sphere_root = get_sphere_root_path(camera_id)
    prim_path = f"{sphere_root}/Human_{human_id}"
    prim = stage.GetPrimAtPath(prim_path)
    if prim and prim.IsValid():
        return prim

    # Ensure root
    UsdGeom.Xform.Define(stage, sphere_root)

    # Create sphere
    sphere = UsdGeom.Sphere.Define(stage, prim_path)
    sphere.CreateRadiusAttr(SPHERE_RADIUS)

    # Set color
    prim = stage.GetPrimAtPath(prim_path)
    gprim = UsdGeom.Gprim(prim)
    color = _stable_color_for_id(human_id)
    gprim.CreateDisplayColorAttr([Gf.Vec3f(*color)])

    # Ensure translate op exists
    _ensure_xform_translate(prim)

    return prim

def _payload_to_dict(payload):
    """Payload might be a dict or a JSON string."""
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

def load_tracker_rows(json_path: str):
    """
    Extract rows from mqtt_messages.json where payload has:
    id, timestamp (int ms), x, y, active (bool)
    """
    p = Path(json_path)
    with p.open("r", encoding="utf-8") as f:
        messages = json.load(f)

    rows = []
    for msg in messages:
        payload = _payload_to_dict(msg.get("payload"))
        if not payload:
            continue

        # We only want the tracker-style per-human updates
        if "id" not in payload or "timestamp" not in payload:
            continue
        if "x" not in payload or "y" not in payload:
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

    # Sort by numeric timestamp
    rows.sort(key=lambda r: r["timestamp"])
    return rows

def group_by_timestamp(rows):
    grouped = defaultdict(list)
    for r in rows:
        grouped[r["timestamp"]].append(r)
    timestamps = sorted(grouped.keys())
    return timestamps, grouped


# -----------------------------
# Playback runner (update event)
# -----------------------------
_subscription = None
_state = {
    "timestamps": [],
    "grouped": {},
    "idx": 0,
    "accum": 0.0,
    "dt_target": 1.0 / FPS,
    "frame_skip": PLAY_EVERY_NTH_TIMESTAMP,
    "spheres": {},  # id -> prim
    "sphere_positions": {},  # id -> (current_x, current_y, current_z) for smooth interpolation
    "sphere_targets": {},  # id -> (target_x, target_y, target_z) - target position from data
    "center_offset": None,  # World position of camera data point
    "focal_point": None,  # (focal_x, focal_y) - center of all tracker data
    "playing": False,  # Playback state - can be controlled via UI
    "loop": True,  # Whether to loop indefinitely
    "camera_id": None,  # Current active camera ID
}

def start_playback(rows, camera_id: str = "camera_data_point"):
    """
    Start playback visualization for a specific camera.
    
    Args:
        rows: List of tracker data rows
        camera_id: ID of the camera (corresponds to Xform path /World/{camera_id})
    """
    global _subscription

    stage = omni.usd.get_context().get_stage()
    if not stage:
        raise RuntimeError("No USD stage. Open/create a scene first.")

    timestamps, grouped = group_by_timestamp(rows)
    if not timestamps:
        raise RuntimeError("No usable tracker rows found (id/timestamp/x/y).")

    # Store camera ID
    _state["camera_id"] = camera_id

    # Calculate focal point from tracker data (centroid of all detections)
    _state["focal_point"] = _calculate_focal_point_from_data(rows)
    
    # Get the world position of camera data point in the scene
    _state["center_offset"] = _get_camera_data_point_position(stage, camera_id)

    _state["timestamps"] = timestamps
    _state["grouped"] = grouped
    _state["idx"] = 0
    _state["accum"] = 0.0
    _state["spheres"] = {}
    _state["sphere_positions"] = {}  # Initialize position tracking
    _state["sphere_targets"] = {}  # Initialize target tracking
    _state["playing"] = True  # Start playback
    _state["loop"] = True  # Loop indefinitely

    app = omni.kit.app.get_app()
    _subscription = app.get_update_event_stream().create_subscription_to_pop(_on_update, name="HumanPlayback")
    print(f"[Playback] Camera '{camera_id}': Loaded {len(rows)} rows, {len(timestamps)} unique timestamps.")
    print(f"[Playback] Playing at {FPS} fps, skipping factor={PLAY_EVERY_NTH_TIMESTAMP}.")
    print(f"[Playback] Looping: {'Enabled' if _state['loop'] else 'Disabled'}")

def stop_playback():
    """Stop the playback loop."""
    global _subscription
    _state["playing"] = False
    if _subscription:
        _subscription = None
    print("[Playback] Stopped.")

def pause_playback():
    """Pause playback (can be resumed by setting playing=True)."""
    _state["playing"] = False
    print("[Playback] Paused.")

def resume_playback():
    """Resume paused playback."""
    if _subscription is None:
        print("[Playback] ERROR: No active subscription. Call start_playback() first.")
        return
    _state["playing"] = True
    print("[Playback] Resumed.")

def _on_update(e):
    stage = omni.usd.get_context().get_stage()
    if not stage:
        return

    # Check if playback is active
    if not _state["playing"]:
        return

    # advance at FPS
    dt = float(getattr(e, "dt", 0.0)) if e else 0.0
    if dt <= 0.0:
        # fallback if dt not provided
        dt = 1.0 / 60.0

    # Update targets when new data arrives (at FPS rate)
    _state["accum"] += dt
    if _state["accum"] >= _state["dt_target"]:
        _state["accum"] = 0.0

        timestamps = _state["timestamps"]
        if _state["idx"] >= len(timestamps):
            if _state["loop"]:
                # Loop: reset to beginning
                _state["idx"] = 0
                _state["accum"] = 0.0
                # Clear targets to allow smooth transition from end to start
                _state["sphere_targets"] = {}
                print("[Playback] Looping back to start...")
            else:
                # No loop: stop playback
                print("[Playback] Done.")
                stop_playback()
                return

        # Jump by PLAY_EVERY_NTH_TIMESTAMP
        t = timestamps[_state["idx"]]
        _state["idx"] += _state["frame_skip"]

        batch = _state["grouped"][t]

        # Deduplicate by id within this timestamp (keep last)
        by_id = {}
        for r in batch:
            by_id[r["id"]] = r

        # Update target positions for spheres with new data
        camera_id = _state["camera_id"]
        for human_id, r in by_id.items():
            # Get or create sphere prim
            prim = _state["spheres"].get(human_id)
            if prim is None or not prim.IsValid():
                prim = _create_or_get_sphere(stage, human_id, camera_id)
                _state["spheres"][human_id] = prim

            # Handle active/inactive
            if not r["active"]:
                _set_visible(prim, False)
                # Remove target so sphere stops updating
                if human_id in _state["sphere_targets"]:
                    del _state["sphere_targets"][human_id]
                continue
            _set_visible(prim, True)

            # Map coords relative to focal point (camera center)
            focal = _state["focal_point"]
            if focal is not None:
                relative_x = r["x"] - focal[0]
                relative_y = r["y"] - focal[1]
            else:
                relative_x = r["x"]
                relative_y = r["y"]
            
            # Apply scale to get scene-relative coordinates
            target_sx = relative_x * SCALE
            target_sy = Y_HEIGHT
            target_sz = relative_y * SCALE if USE_Y_AS_Z else 0.0

            # Add center offset from camera_data_point
            center = _state["center_offset"]
            if center is not None:
                target_sx += center[0]
                target_sy += center[1]
                target_sz += center[2]

            # Store target position
            _state["sphere_targets"][human_id] = (target_sx, target_sy, target_sz)

    # Every frame: smoothly interpolate all active spheres toward their targets
    for human_id, prim in _state["spheres"].items():
        if not prim or not prim.IsValid():
            continue

        # Get target position (if exists)
        target_pos = _state["sphere_targets"].get(human_id)
        if target_pos is None:
            continue  # No target set yet, skip

        # Get current position
        current_pos = _state["sphere_positions"].get(human_id)
        if current_pos is None:
            # First time, use target directly
            current_pos = target_pos
            _state["sphere_positions"][human_id] = current_pos
        else:
            # Smoothly interpolate from current to target using lerp
            current_x, current_y, current_z = current_pos
            target_x, target_y, target_z = target_pos
            lerp_factor = LERP_SPEED
            
            # Linear interpolation: new = current + (target - current) * lerp_factor
            new_x = current_x + (target_x - current_x) * lerp_factor
            new_y = current_y + (target_y - current_y) * lerp_factor
            new_z = current_z + (target_z - current_z) * lerp_factor
            
            current_pos = (new_x, new_y, new_z)
            _state["sphere_positions"][human_id] = current_pos

        # Apply translate with interpolated position
        translate_op = _ensure_xform_translate(prim)
        translate_op.Set(Gf.Vec3d(current_pos[0], current_pos[1], current_pos[2]))


# -----------------------------
# Run
# -----------------------------
def main(camera_id: str = "camera_data_point", data_source=None):
    """
    Main entry point for starting camera data visualization.
    
    Args:
        camera_id: ID of the camera (corresponds to Xform path /World/{camera_id}).
                   Default: "camera_data_point" for backward compatibility.
        data_source: Optional data source. If None, uses JSON_PATH.
                    In future, this can be replaced with API calls.
                    Expected format: list of messages with payload containing id, timestamp, x, y, active.
    
    Example:
        # Use default camera and JSON file
        main()
        
        # Use specific camera
        main(camera_id="camera_1")
        
        # Use specific camera with custom data (future API integration)
        # data = fetch_camera_data_from_api(camera_id="camera_1")
        # main(camera_id="camera_1", data_source=data)
    """
    try:
        # Load data (for now from JSON, later from API)
        if data_source is None:
            json_path_str = str(JSON_PATH) if isinstance(JSON_PATH, Path) else JSON_PATH
            if not Path(json_path_str).exists():
                print(f"ERROR: JSON file not found: {json_path_str}")
                return
            
            rows = load_tracker_rows(json_path_str)
        else:
            # Future: process data from API
            # For now, assume same format as JSON
            rows = load_tracker_rows_from_data(data_source)
        
        if not rows:
            print(f"ERROR: No tracker rows found for camera '{camera_id}'.")
            return
        
        start_playback(rows, camera_id=camera_id)
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()

def load_tracker_rows_from_data(messages):
    """
    Extract rows from messages (for future API integration).
    Same format as load_tracker_rows but accepts data directly instead of file path.
    """
    rows = []
    for msg in messages:
        payload = _payload_to_dict(msg.get("payload"))
        if not payload:
            continue

        # We only want the tracker-style per-human updates
        if "id" not in payload or "timestamp" not in payload:
            continue
        if "x" not in payload or "y" not in payload:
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

    # Sort by numeric timestamp
    rows.sort(key=lambda r: r["timestamp"])
    return rows

# Run immediately when executed in Script Editor
if __name__ == "__main__":
    main()
