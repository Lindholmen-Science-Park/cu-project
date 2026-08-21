"""Dev overlay: visible wireframe boxes for CMS rich-media pick colliders."""
from __future__ import annotations

from typing import Dict, FrozenSet, Optional, Set, Tuple

from .config_loader.cms_normalize import CMS_PLACEMENTS_ROOT

_DEBUG_ROOT = "/World/_DevCmsPickColliderDebug"
_DEBUG_COLOR = (1.0, 0.2, 1.0)
_LOG = "[interactions:cms_pick_debug]"

# Legacy: icon anchor Xform under each root with a ``Collider`` child cube.
_PLACEMENT_COLLIDER_ROOTS = (CMS_PLACEMENTS_ROOT,)
# Split-layer layout: each child prim under these roots *is* the pick collider cube.
# Extend after CMS icon/collider runtime layers land (colleague fix).
_FLAT_COLLIDER_ROOTS: tuple[str, ...] = ()


def _safe_leaf(path: str) -> str:
    return str(path or "").rstrip("/").replace("/", "_").strip("_") or "Collider"


def _collider_world_xform(stage, collider_path: str):
    from pxr import Gf, Usd, UsdGeom

    prim = stage.GetPrimAtPath(collider_path)
    if not prim or not prim.IsValid():
        return None
    xf = UsdGeom.Xformable(prim)
    mat = xf.ComputeLocalToWorldTransform(Usd.TimeCode.Default())
    t = mat.ExtractTranslation()
    scale = Gf.Vec3d(1.0, 1.0, 1.0)
    for op in xf.GetOrderedXformOps():
        if op.GetOpType() != UsdGeom.XformOp.TypeScale:
            continue
        s = op.Get()
        if s is not None:
            scale = Gf.Vec3d(float(s[0]), float(s[1]), float(s[2]))
            break
    return (
        float(t[0]),
        float(t[1]),
        float(t[2]),
        abs(float(scale[0])),
        abs(float(scale[1])),
        abs(float(scale[2])),
    )


class CmsPickColliderDebugService:
    """Session-layer debug cubes aligned to ``{anchor}/Collider`` prims."""

    def __init__(self) -> None:
        self._visible = False
        self._tracked: Dict[str, str] = {}
        self._last_sync_sig: Optional[
            Tuple[int, FrozenSet[str], FrozenSet[str]]
        ] = None

    @property
    def visible(self) -> bool:
        return self._visible

    def set_visible(self, visible: bool) -> None:
        self._visible = bool(visible)
        self._last_sync_sig = None
        print(f"{_LOG} visible={self._visible}")
        self.sync()

    def sync(self, *, near_hidden: Optional[Set[str]] = None) -> None:
        try:
            import omni.usd
            from pxr import Gf, Sdf, Usd, UsdGeom

            stage = omni.usd.get_context().get_stage()
            if not stage:
                return
            session = stage.GetSessionLayer()
            if session is None:
                return

            if not self._visible:
                with Usd.EditContext(stage, session):
                    root = stage.GetPrimAtPath(_DEBUG_ROOT)
                    if root and root.IsValid():
                        stage.RemovePrim(_DEBUG_ROOT)
                self._tracked.clear()
                self._last_sync_sig = None
                return

            hidden = {str(p).strip() for p in (near_hidden or set()) if p}
            colliders = self._scan_cms_colliders(stage, near_hidden=hidden)
            sig = (
                len(colliders),
                frozenset(collider_path for _, collider_path in colliders),
                frozenset(hidden),
            )
            if sig == self._last_sync_sig:
                return
            self._last_sync_sig = sig

            with Usd.EditContext(stage, session):
                self._ensure_root(stage)
                wanted: Dict[str, str] = {}
                for anchor_path, collider_path in colliders:
                    leaf = _safe_leaf(anchor_path)
                    debug_path = f"{_DEBUG_ROOT}/{leaf}"
                    wanted[collider_path] = debug_path
                    world = _collider_world_xform(stage, collider_path)
                    if world is None:
                        continue
                    wx, wy, wz, sx, sy, sz = world
                    cube = UsdGeom.Cube.Define(stage, debug_path)
                    prim = cube.GetPrim()
                    xf = UsdGeom.Xformable(prim)
                    xf.ClearXformOpOrder()
                    xf.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble).Set(
                        Gf.Vec3d(wx, wy, wz)
                    )
                    xf.AddScaleOp().Set(Gf.Vec3f(sx, sy, sz))
                    cube.GetDisplayColorAttr().Set([Gf.Vec3f(*_DEBUG_COLOR)])
                    from pxr import Vt

                    opacity_attr = cube.GetDisplayOpacityAttr()
                    if not opacity_attr or not opacity_attr.IsValid():
                        opacity_attr = cube.CreateDisplayOpacityAttr()
                    opacity_attr.Set(Vt.FloatArray([0.35]))

                stale = [
                    path
                    for path, dbg in self._tracked.items()
                    if path not in wanted or wanted[path] != dbg
                ]
                for collider_path in stale:
                    dbg = self._tracked.get(collider_path)
                    if dbg:
                        prim = stage.GetPrimAtPath(dbg)
                        if prim and prim.IsValid():
                            stage.RemovePrim(dbg)
                self._tracked = wanted

            print(
                f"{_LOG} sync — {len(colliders)} pick-enabled collider(s)"
                f"{f', {len(hidden)} near-hidden' if hidden else ''}"
            )
        except Exception as ex:
            print(f"{_LOG} sync failed: {ex}")

    @staticmethod
    def _ensure_root(stage) -> None:
        from pxr import UsdGeom

        root = stage.GetPrimAtPath(_DEBUG_ROOT)
        if not root or not root.IsValid():
            UsdGeom.Xform.Define(stage, _DEBUG_ROOT)

    @staticmethod
    def _collider_pick_enabled(stage, collider_path: str) -> bool:
        """True when PhysX picking is active (not near-cull disabled)."""
        collider = stage.GetPrimAtPath(collider_path)
        if not collider or not collider.IsValid():
            return False
        try:
            from pxr import UsdPhysics

            api = UsdPhysics.CollisionAPI(collider)
            if not api:
                return True
            attr = api.GetCollisionEnabledAttr()
            if attr and attr.HasAuthoredOpinion() and not bool(attr.Get()):
                return False
        except Exception:
            pass
        return True

    @staticmethod
    def _scan_cms_colliders(
        stage,
        *,
        near_hidden: Optional[Set[str]] = None,
    ) -> list[Tuple[str, str]]:
        hidden = {str(p).strip().rstrip("/") for p in (near_hidden or set()) if p}
        out: list[Tuple[str, str]] = []
        seen: set[str] = set()
        for root_path in _PLACEMENT_COLLIDER_ROOTS:
            for anchor, collider_path in CmsPickColliderDebugService._scan_placement_colliders(
                stage, root_path=root_path, near_hidden=hidden
            ):
                if collider_path in seen:
                    continue
                seen.add(collider_path)
                out.append((anchor, collider_path))
        for root_path in _FLAT_COLLIDER_ROOTS:
            for anchor, collider_path in CmsPickColliderDebugService._scan_flat_collider_root(
                stage, root_path=root_path, near_hidden=hidden
            ):
                if collider_path in seen:
                    continue
                seen.add(collider_path)
                out.append((anchor, collider_path))
        return out

    @staticmethod
    def _scan_placement_colliders(
        stage,
        *,
        root_path: str,
        near_hidden: Set[str],
    ) -> list[Tuple[str, str]]:
        from pxr import Sdf

        out: list[Tuple[str, str]] = []
        root = stage.GetPrimAtPath(root_path)
        if not root or not root.IsValid():
            return out
        for child in root.GetChildren():
            anchor = str(child.GetPath()).rstrip("/")
            if anchor in near_hidden:
                continue
            collider_path = str(Sdf.Path(anchor).AppendChild("Collider"))
            collider = stage.GetPrimAtPath(collider_path)
            if not collider or not collider.IsValid():
                continue
            if not CmsPickColliderDebugService._collider_pick_enabled(stage, collider_path):
                continue
            out.append((anchor, collider_path))
        return out

    @staticmethod
    def _scan_flat_collider_root(
        stage,
        *,
        root_path: str,
        near_hidden: Set[str],
    ) -> list[Tuple[str, str]]:
        """Each child under ``root_path`` is treated as the pick collider prim."""
        out: list[Tuple[str, str]] = []
        root = stage.GetPrimAtPath(root_path)
        if not root or not root.IsValid():
            return out
        for child in root.GetChildren():
            collider_path = str(child.GetPath()).rstrip("/")
            if collider_path in near_hidden:
                continue
            if not child.IsValid():
                continue
            if not CmsPickColliderDebugService._collider_pick_enabled(stage, collider_path):
                continue
            out.append((collider_path, collider_path))
        return out
