"""Copy selected cm-stage sublayers to sublayers/ and rebase world translates.

Old city tiles used scale 100 + translate T. Default main_scene is metres with
tiles at identity:

    P_new_m = (P_old_cm - T_cm) / 100

Does not write nucleus/ or the obsolete cm set (sublayers_cm_obsolete/,
main_scene_old.usda).
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "source" / "data" / "scenes" / "sublayers_cm_obsolete"
DST = ROOT / "source" / "data" / "scenes" / "sublayers"

# main_scene_old.usda /World/CU_DT_8km2_Project_Scene translate (cm).
T_CM = (-426145.64630092634, 1699.8588867187814, -221340.6800121309)

# Old /World/Skandinavium xform — used only for stadium-local shells (Horse Show).
S_OLD_CM = (227.10403880764898, 711.8000106064842, 664.6782980643238)
# MASTERPARENT_Skandi after rotateX -90 and cm→m (tile-space metres).
S_NEW_M = (4263.51, 4.1035, 2219.83)

TRANSLATE_RE = re.compile(
    r"^(\s*)((?:double|float)3 xformOp:translate) = \("
    r"\s*([^,\s]+)\s*,\s*([^,\s]+)\s*,\s*([^,\s]+)\s*\)",
    re.MULTILINE,
)

REBASE_ALL = (
    "avatars_layer.usda",
    "player_spawnpoints_layer.usda",
    "nav_waypoints_layer.usda",
    "nav_shortcuts_layer.usda",
    "environmental_sounds_layer.usda",
    "sound_location_layer.usda",
    "camera_layer.usda",
    "sensor_layer.usda",
    "maintenance_bot_layer.usda",
)

COPY_UNCHANGED = (
    "coins_layer.usda",
    "heatmap_layer.usda",
    "camera_tracker_layer.usda",
    "iot_air_quality_layer.usda",
    "iot_bike_share_layer.usda",
    "iot_osm_pois_layer.usda",
    "user_edits_layer.usda",
)


def _fmt(n: float) -> str:
    return f"{n:.12g}"


def city_frame(x: float, y: float, z: float) -> tuple[float, float, float]:
    return ((x - T_CM[0]) / 100.0, (y - T_CM[1]) / 100.0, (z - T_CM[2]) / 100.0)


def stadium_local(x: float, y: float, z: float) -> tuple[float, float, float]:
    return (
        S_NEW_M[0] + (x - S_OLD_CM[0]) / 100.0,
        S_NEW_M[1] + (y - S_OLD_CM[1]) / 100.0,
        S_NEW_M[2] + (z - S_OLD_CM[2]) / 100.0,
    )


def rebase_text(text: str, transform) -> tuple[str, int]:
    count = 0

    def _sub(match: re.Match[str]) -> str:
        nonlocal count
        x, y, z = float(match.group(3)), float(match.group(4)), float(match.group(5))
        nx, ny, nz = transform(x, y, z)
        count += 1
        return (
            f"{match.group(1)}{match.group(2)} = "
            f"({_fmt(nx)}, {_fmt(ny)}, {_fmt(nz)})"
        )

    return TRANSLATE_RE.sub(_sub, text), count


def rebase_environment_only(text: str) -> tuple[str, int]:
    """First World-child Environment translate only (skip nested sky axes)."""
    count = 0
    pattern = re.compile(
        r"(def Xform \"Environment\"\s*\{.*?xformOp:translate = \()"
        r"\s*([^,\s]+)\s*,\s*([^,\s]+)\s*,\s*([^,\s]+)\s*\)",
        re.DOTALL,
    )

    def _sub(match: re.Match[str]) -> str:
        nonlocal count
        x, y, z = float(match.group(2)), float(match.group(3)), float(match.group(4))
        nx, nz = city_frame(x, y, z)[0], city_frame(x, y, z)[2]
        count += 1
        return f"{match.group(1)}{_fmt(nx)}, 0, {_fmt(nz)})"

    return pattern.sub(_sub, text, count=1), count


def main() -> None:
    DST.mkdir(parents=True, exist_ok=True)

    for name in REBASE_ALL:
        src = SRC / name
        text = src.read_text(encoding="utf-8")
        new_text, n = rebase_text(text, city_frame)
        (DST / name).write_text(new_text, encoding="utf-8", newline="\n")
        print(f"{name}: {n} translates")

    sky = SRC / "dynamic_sky_layer.usda"
    sky_text, n = rebase_environment_only(sky.read_text(encoding="utf-8"))
    # SkySphere stays 10000. Do not bump to 1e6 (GPU device-lost on streaming vGPU).
    (DST / sky.name).write_text(sky_text, encoding="utf-8", newline="\n")
    print(f"dynamic_sky_layer.usda: {n} Environment translate (Y kept 0)")

    horse = SRC / "event_gothenburg_horseshow.usda"
    horse_text, n = rebase_text(horse.read_text(encoding="utf-8"), stadium_local)
    (DST / horse.name).write_text(horse_text, encoding="utf-8", newline="\n")
    print(f"event_gothenburg_horseshow.usda: {n} stadium-local translates")

    (DST / "symbolic_buildings_layer.usda").write_text(
        """#usda 1.0

over "World"
{
    def "Symbolbyggnader" (
        displayName = "Symbolbyggnader"
        prepend payload = @../../nucleus/symbolic_buildings/Symbolbyggnader.usd@
    )
    {
        token visibility = "inherited"
        float3 xformOp:rotateXYZ = (0, 0, 0)
        float3 xformOp:scale = (1, 1, 1)
        double3 xformOp:scale:unitsResolve = (0.01, 0.01, 0.01)
        double3 xformOp:translate = (0, 0, 0)
        uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ", "xformOp:scale", "xformOp:scale:unitsResolve"]
    }
}
""",
        encoding="utf-8",
        newline="\n",
    )
    print("symbolic_buildings_layer.usda: identity + scale 0.01 (file is mpu=0.01, same frame as tiles)")
    print("deactivation_layer.usda: authored separately (city/symbol hides; no old stadium)")
    print("navigation_layer.usda: authored separately (volume + excludes; no SC_* areas)")

    for name in COPY_UNCHANGED:
        shutil.copy2(SRC / name, DST / name)
        print(f"{name}: copied unchanged")


if __name__ == "__main__":
    main()
