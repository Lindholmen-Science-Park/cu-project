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
from pxr import UsdGeom, Gf

# -----------------------------
# CONFIG
# -----------------------------
SCRIPT_DIR = Path(__file__).parent
JSON_PATH = SCRIPT_DIR / "mqtt_messages.json"  # Relative to script location
ROOT_PATH = "/World/Humans"
SPHERE_RADIUS = 25.0

# Map pixel-ish coordinates to scene coords
# (Your data x,y are large ints; scale down so you can see movement nicely)
SCALE = 1     # 1 unit in data -> 0.01 meters in scene
Y_HEIGHT = 50.0     # spheres on ground plane
USE_Y_AS_Z = True  # map (x,y) -> (X,Z) so it moves on ground plane

# Playback
FPS = 10.0                 # how fast to step timestamps (visual playback)
PLAY_EVERY_NTH_TIMESTAMP = 1  # set to 2,3,5 if too many frames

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

def _create_or_get_sphere(stage, human_id: str):
    prim_path = f"{ROOT_PATH}/Human_{human_id}"
    prim = stage.GetPrimAtPath(prim_path)
    if prim and prim.IsValid():
        return prim

    # Ensure root
    UsdGeom.Xform.Define(stage, ROOT_PATH)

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
}

def start_playback(rows):
    global _subscription

    stage = omni.usd.get_context().get_stage()
    if not stage:
        raise RuntimeError("No USD stage. Open/create a scene first.")

    timestamps, grouped = group_by_timestamp(rows)
    if not timestamps:
        raise RuntimeError("No usable tracker rows found (id/timestamp/x/y).")

    _state["timestamps"] = timestamps
    _state["grouped"] = grouped
    _state["idx"] = 0
    _state["accum"] = 0.0
    _state["spheres"] = {}

    app = omni.kit.app.get_app()
    _subscription = app.get_update_event_stream().create_subscription_to_pop(_on_update, name="HumanPlayback")
    print(f"[Playback] Loaded {len(rows)} rows, {len(timestamps)} unique timestamps.")
    print(f"[Playback] Playing at {FPS} fps, skipping factor={PLAY_EVERY_NTH_TIMESTAMP}.")

def stop_playback():
    global _subscription
    _subscription = None
    print("[Playback] Stopped.")

def _on_update(e):
    stage = omni.usd.get_context().get_stage()
    if not stage:
        return

    # advance at FPS
    dt = float(getattr(e, "dt", 0.0)) if e else 0.0
    if dt <= 0.0:
        # fallback if dt not provided
        dt = 1.0 / 60.0

    _state["accum"] += dt
    if _state["accum"] < _state["dt_target"]:
        return
    _state["accum"] = 0.0

    timestamps = _state["timestamps"]
    if _state["idx"] >= len(timestamps):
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

    for human_id, r in by_id.items():
        prim = _state["spheres"].get(human_id)
        if prim is None or not prim.IsValid():
            prim = _create_or_get_sphere(stage, human_id)
            _state["spheres"][human_id] = prim

        # Handle active
        if not r["active"]:
            _set_visible(prim, False)
            continue
        _set_visible(prim, True)

        # Map coords
        sx = r["x"] * SCALE
        sy = Y_HEIGHT
        sz = r["y"] * SCALE if USE_Y_AS_Z else 0.0

        # Apply translate
        translate_op = _ensure_xform_translate(prim)
        translate_op.Set(Gf.Vec3d(sx, sy, sz))


# -----------------------------
# Run
# -----------------------------
def main():
    try:
        json_path_str = str(JSON_PATH) if isinstance(JSON_PATH, Path) else JSON_PATH
        if not Path(json_path_str).exists():
            print(f"ERROR: JSON file not found: {json_path_str}")
            return
        
        rows = load_tracker_rows(json_path_str)
        if not rows:
            print("ERROR: No tracker rows found in JSON file.")
            return
        
        start_playback(rows)
    except Exception as e:
        print(f"ERROR: {e}")
        import traceback
        traceback.print_exc()

# Run immediately when executed in Script Editor
if __name__ == "__main__":
    main()
