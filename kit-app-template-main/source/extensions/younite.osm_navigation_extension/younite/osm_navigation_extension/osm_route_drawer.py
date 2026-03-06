"""Draw / clear an OSM route as a BasisCurves ribbon on the session layer."""

from pxr import Gf, Usd, UsdGeom

ROUTE_PRIM_PATH = "/World/OSM_Route"
ROUTE_COLOR = Gf.Vec3f(0.0, 0.95, 0.95)  # bright cyan
ROUTE_WIDTH = 250.0
ROUTE_FIXED_Y = 3000.0  # fixed height (30 m) — always above terrain for bird's-eye view


def draw_route(stage: Usd.Stage, coords: list[tuple[float, float, float]]) -> None:
    """Create (or replace) a single BasisCurves prim for the route."""
    clear_route(stage)

    if len(coords) < 2:
        return

    session = stage.GetSessionLayer()
    with Usd.EditContext(stage, session):
        curves = UsdGeom.BasisCurves.Define(stage, ROUTE_PRIM_PATH)
        curves.CreateTypeAttr("linear")
        curves.CreateCurveVertexCountsAttr([len(coords)])

        points = [Gf.Vec3f(x, ROUTE_FIXED_Y, z) for x, y, z in coords]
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
