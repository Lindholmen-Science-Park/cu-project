"""Convert physical metres to USD stage units via ``metersPerUnit``.

Edit gizmos (sphere radii, arrow length/width) are authored in metres.
``stage.GetMetadata("metersPerUnit")`` is 1 on the live metre scene; on a
legacy centimetre stage it is 0.01 and the same physical size becomes 100×
larger in stage units.
"""


def get_stage_meters_per_unit(stage=None) -> float:
    if stage is None:
        from .edit_layer_manager import _get_stage
        stage = _get_stage()
    if not stage:
        return 1.0
    try:
        mpu = stage.GetMetadata("metersPerUnit")
        mpu = float(mpu) if mpu is not None else 1.0
        return mpu if mpu > 0 else 1.0
    except Exception:
        return 1.0


def metres_to_stage(metres: float, stage=None) -> float:
    """Physical metres → USD stage units (``metres / metersPerUnit``)."""
    mpu = get_stage_meters_per_unit(stage)
    return float(metres) / mpu
