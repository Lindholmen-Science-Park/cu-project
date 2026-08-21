"""Session-layer pick colliders and payload visibility."""
from __future__ import annotations

from typing import Optional, Tuple

def pick_collider_path(prim_path: str) -> str:
    path = str(prim_path or "").strip().rstrip("/")
    return f"{path}/Collider" if path else ""


def show_interaction_payload(prim_path: str, *, source: str) -> None:
    """Load and show a session-layer interaction anchor (payload subtree)."""
    path = str(prim_path or "").strip()
    if not path:
        return
    try:
        from younite.payload_orchestrator_core_extension import Priority, load_prim, show

        load_prim(path, Priority.HIGH, source=source)
        show(path, Priority.HIGH, source=source)
    except Exception as ex:
        print(f"[interactions] show payload skipped for {path}: {ex}")


def _session_edit(stage, session_layer):
    from pxr import Usd

    return Usd.EditContext(stage, Usd.EditTarget(session_layer))


def _apply_collision_schemas(cube_prim) -> None:
    """Apply full UsdPhysics + PhysX collision APIs (required for PhysX cooking)."""
    from pxr import PhysxSchema, Sdf, UsdPhysics

    collision = UsdPhysics.CollisionAPI(cube_prim)
    if not collision:
        collision = UsdPhysics.CollisionAPI.Apply(cube_prim)
    collision.CreateCollisionEnabledAttr().Set(True)

    if not PhysxSchema.PhysxCollisionAPI(cube_prim):
        PhysxSchema.PhysxCollisionAPI.Apply(cube_prim)

    # Approximation is authored as physics:approximation (not on PhysxCollisionAPI in this Kit).
    approx = cube_prim.GetAttribute("physics:approximation")
    if not approx or not approx.IsValid():
        approx = cube_prim.CreateAttribute("physics:approximation", Sdf.ValueTypeNames.Token)
    approx.Set("none")


def _apply_pick_collider_geometry(
    *,
    stage,
    session_layer,
    cube_prim,
    collider_translate: Tuple[float, float, float],
    collider_scale: Tuple[float, float, float],
) -> None:
    from pxr import Gf, UsdGeom

    with _session_edit(stage, session_layer):
        cube = UsdGeom.Cube(cube_prim)
        xf = UsdGeom.Xformable(cube_prim)
        xf.ClearXformOpOrder()
        xf.AddTranslateOp().Set(
            Gf.Vec3d(collider_translate[0], collider_translate[1], collider_translate[2])
        )
        xf.AddScaleOp().Set(
            Gf.Vec3f(collider_scale[0], collider_scale[1], collider_scale[2])
        )
        cube.CreateVisibilityAttr().Set(UsdGeom.Tokens.invisible)
        _apply_collision_schemas(cube_prim)


def remove_pick_collider(stage, session_layer, prim_path: str) -> None:
    """Delete ``{prim_path}/Collider`` from the session layer."""
    from pxr import Sdf

    collider_path = Sdf.Path(prim_path).AppendChild("Collider")
    with _session_edit(stage, session_layer):
        prim = stage.GetPrimAtPath(collider_path)
        if prim and prim.IsValid():
            stage.RemovePrim(collider_path)


def load_pick_collider_prim(anchor_path: str, *, source: str = "interactions_pick_collider") -> None:
    """Ensure the pick cube prim is loaded so PhysX can register it."""
    collider_path = pick_collider_path(anchor_path)
    if not collider_path:
        return
    try:
        from younite.payload_orchestrator_core_extension import Priority, load_prim

        load_prim(collider_path, Priority.HIGH, source=source)
    except Exception:
        pass


def ensure_pick_collider(
    *,
    stage,
    session_layer,
    prim_path: str,
    collider_translate: Tuple[float, float, float],
    collider_scale: Tuple[float, float, float],
) -> bool:
    """Create or update the session pick cube (geometry + full collision schemas)."""
    from pxr import Sdf, UsdGeom

    raw_path = str(prim_path or "").strip()
    if not raw_path:
        return False

    collider_path = Sdf.Path(raw_path).AppendChild("Collider")
    cube_prim = stage.GetPrimAtPath(collider_path)
    if cube_prim and cube_prim.IsValid() and not cube_prim.IsA(UsdGeom.Cube):
        remove_pick_collider(stage, session_layer, raw_path)
        cube_prim = None

    if cube_prim is None or not cube_prim.IsValid():
        spec = Sdf.CreatePrimInLayer(session_layer, collider_path)
        if spec is None:
            print(f"[interactions] pick collider: cannot create spec for {collider_path}")
            return False
        spec.specifier = Sdf.SpecifierDef
        spec.typeName = "Cube"
        with _session_edit(stage, session_layer):
            cube_prim = stage.GetPrimAtPath(collider_path)
            if not cube_prim or not cube_prim.IsValid():
                UsdGeom.Cube.Define(stage, str(collider_path))
                cube_prim = stage.GetPrimAtPath(collider_path)
        if not cube_prim or not cube_prim.IsValid():
            print(f"[interactions] pick collider: failed to define {collider_path}")
            return False

    _apply_pick_collider_geometry(
        stage=stage,
        session_layer=session_layer,
        cube_prim=cube_prim,
        collider_translate=collider_translate,
        collider_scale=collider_scale,
    )
    load_pick_collider_prim(raw_path)
    return True


def replace_pick_collider(
    *,
    stage,
    session_layer,
    prim_path: str,
    collider_translate: Tuple[float, float, float],
    collider_scale: Tuple[float, float, float],
) -> bool:
    """Hard replace — use when PhysX must drop stale handles."""
    remove_pick_collider(stage, session_layer, prim_path)
    return ensure_pick_collider(
        stage=stage,
        session_layer=session_layer,
        prim_path=prim_path,
        collider_translate=collider_translate,
        collider_scale=collider_scale,
    )


def attach_payload_reference(
    prim_path: str,
    asset_rel_path: str,
    *,
    data_root,
    purpose_label: str = "interaction",
) -> bool:
    """Session-layer payload on ``prim_path``. Returns False when the anchor or asset is missing."""
    try:
        import omni.usd
        from pxr import Sdf

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return False
        prim = stage.GetPrimAtPath(prim_path)
        if not prim or not prim.IsValid():
            print(f"[interactions] {purpose_label}: anchor missing {prim_path}")
            return False
        if not data_root:
            return False

        abs_asset = (data_root / asset_rel_path).resolve()
        if not abs_asset.is_file():
            print(
                f"[interactions] {purpose_label}: asset not found: {abs_asset} "
                f"(prim={prim_path})"
            )
            return False
        asset_str = str(abs_asset).replace("\\", "/")

        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return False

        path = Sdf.Path(str(prim_path).strip())
        if path.isEmpty:
            return False

        parent_spec = Sdf.CreatePrimInLayer(session_layer, path)
        if parent_spec is None:
            print(
                f"[interactions] {purpose_label}: cannot create primSpec on session layer "
                f"for {prim_path}"
            )
            return False

        existing_assets = {
            str(item.assetPath)
            for item in list(parent_spec.payloadList.prependedItems)
            + list(parent_spec.payloadList.appendedItems)
        }
        if asset_str not in existing_assets:
            parent_spec.payloadList.prependedItems.append(Sdf.Payload(asset_str))
        return True
    except Exception as ex:
        print(f"[interactions] {purpose_label}: payload attach failed for {prim_path}: {ex}")
        return False


def mount_interaction_payload_and_collider(
    prim_path: str,
    asset_rel_path: str,
    *,
    data_root,
    collider_translate: Tuple[float, float, float],
    collider_scale: Tuple[float, float, float],
    purpose_label: str = "interaction",
    collider_anchor_path: Optional[str] = None,
    attach_collider: bool = True,
) -> bool:
    """Attach payload and optionally ensure pick collider on an anchor."""
    try:
        import omni.usd

        stage = omni.usd.get_context().get_stage()
        if stage is None:
            return False
        session_layer = stage.GetSessionLayer()
        if session_layer is None:
            return False

        raw_path = str(prim_path or "").strip()
        if not raw_path.startswith("/"):
            return False

        if not attach_payload_reference(
            raw_path, asset_rel_path, data_root=data_root, purpose_label=purpose_label
        ):
            return False

        if attach_collider:
            collider_path = str(collider_anchor_path or raw_path).strip()
            if not ensure_pick_collider(
                stage=stage,
                session_layer=session_layer,
                prim_path=collider_path,
                collider_translate=collider_translate,
                collider_scale=collider_scale,
            ):
                return False
            show_interaction_payload(raw_path, source=f"interactions_{purpose_label}")
        return True
    except Exception as ex:
        print(
            f"[interactions] {purpose_label}: mount payload+collider failed for {prim_path}: {ex}"
        )
        return False
