"""Post-bake NavMesh area list."""

from __future__ import annotations


def log_baked_navmesh_areas() -> None:
    """Print which area names the baked navmesh actually contains."""
    try:
        import omni.anim.navigation.core as nav_module

        inav = nav_module.acquire_interface()
        if not inav:
            return
        nm = inav.get_navmesh()
        if not nm:
            return
        count = nm.get_area_count()
        names = [nm.get_area_name(i) for i in range(count)]
        print(f"[BAKE_ORCH] Baked navmesh has {count} area(s): {names}")
    except Exception as exc:
        print(f"[BAKE_ORCH] navmesh area diagnostic failed: {exc}")
