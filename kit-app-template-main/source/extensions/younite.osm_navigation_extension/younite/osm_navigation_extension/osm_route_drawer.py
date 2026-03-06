"""Draw / clear an OSM route as a BasisCurves ribbon on the session layer."""

import math
from pxr import Gf, Usd, UsdGeom

ROUTE_PRIM_PATH = "/World/OSM_Route"
ROUTE_COLOR = Gf.Vec3f(0.0, 0.95, 0.95)  # bright cyan
ROUTE_WIDTH = 250.0

ROUTE_HOVER = 200.0        # 2 m above terrain surface
RAYCAST_START_Y = 10000.0  # start ray from 100 m up
RAYCAST_MAX_DIST = 15000.0
FALLBACK_Y = 3000.0        # used when raycast misses (water, map edge)
SUBDIVIDE_MAX_CM = 1000.0  # max 10 m between points — subdivide longer segments


def _terrain_y(x: float, z: float) -> float:
    """Raycast straight down to find terrain height at (x, z)."""
    try:
        import omni.physx
        import carb._carb as _carb_c

        sqi = omni.physx.get_physx_scene_query_interface()
        if not sqi:
            return FALLBACK_Y

        origin = _carb_c.Float3(float(x), RAYCAST_START_Y, float(z))
        direction = _carb_c.Float3(0.0, -1.0, 0.0)
        hit = sqi.raycast_closest(origin, direction, RAYCAST_MAX_DIST, True)

        if hit and hit.get("hit", False):
            pos = hit.get("position")
            if pos is not None and hasattr(pos, "__getitem__") and len(pos) >= 2:
                return float(pos[1]) + ROUTE_HOVER
    except Exception:
        pass
    return FALLBACK_Y


def _subdivide(coords: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    """Insert intermediate points so no segment exceeds SUBDIVIDE_MAX_CM."""
    if len(coords) < 2:
        return list(coords)

    result: list[tuple[float, float, float]] = [coords[0]]
    for i in range(1, len(coords)):
        ax, ay, az = coords[i - 1]
        bx, by, bz = coords[i]
        dx, dz = bx - ax, bz - az
        seg_len = math.hypot(dx, dz)

        if seg_len > SUBDIVIDE_MAX_CM:
            steps = int(math.ceil(seg_len / SUBDIVIDE_MAX_CM))
            for s in range(1, steps):
                t = s / steps
                result.append((ax + dx * t, 0.0, az + dz * t))

        result.append((bx, by, bz))
    return result


def draw_route(stage: Usd.Stage, coords: list[tuple[float, float, float]]) -> None:
    """Create (or replace) a single BasisCurves prim for the route."""
    clear_route(stage)

    if len(coords) < 2:
        return

    dense = _subdivide(coords)

    session = stage.GetSessionLayer()
    with Usd.EditContext(stage, session):
        curves = UsdGeom.BasisCurves.Define(stage, ROUTE_PRIM_PATH)
        curves.CreateTypeAttr("linear")
        curves.CreateCurveVertexCountsAttr([len(dense)])

        points = [Gf.Vec3f(x, _terrain_y(x, z), z) for x, _, z in dense]
        curves.CreatePointsAttr(points)
        curves.CreateWidthsAttr([ROUTE_WIDTH] * len(points))
        curves.GetDisplayColorAttr().Set([ROUTE_COLOR])


def clear_route(stage: Usd.Stage) -> None:
    """Remove the route prim if it exists."""
    prim = stage.GetPrimAtPath(ROUTE_PRIM_PATH)
    if prim and prim.IsValid():
        session = stage.GetSessionLayer()
        with Usd.EditContext(stage, session):
            stage.RemovePrim(ROUTE_PRIM_PATH)
