"""RTX foyer capture with known poses. Not NuRec — screenshots + transforms.json."""

from __future__ import annotations

import asyncio
import ctypes
import io
from pathlib import Path
from typing import List, Optional, Tuple

from .poses import CapturePose, foyer_capture_poses
from .transforms import focals_from_fov, opengl_c2w_meters, write_frame_md, write_transforms_json

_LOG = "[splat_view_capture]"
_CAM_PATH = "/World/SplatCaptureCamera"
_HIDE_PATHS = (
    "/World/PlayerCharacter",
    "/World/Saga",
    "/World/Oliv",
    "/World/Vera",
    "/World/PeopleAgents",
)
_LOD_SETTING = "/younite/stadium/currentLod"
_HYDRA_FRAMES = 4
_MOVE_FRAMES = 2

_running = False


def default_output_dir() -> Path:
    lab = Path(r"D:\Dev\gaussian-splat-lab\input\foyer")
    if lab.parent.parent.exists():
        return lab
    return Path.home() / "goteverse_splat_capture" / "foyer"


def resolve_output_dir() -> Path:
    try:
        import carb

        raw = str(carb.settings.get_settings().get("/exts/younite.splat_view_capture_extension/output_dir") or "").strip()
        if raw:
            return Path(raw)
    except Exception:
        pass
    return default_output_dir()


def start_foyer_capture(output_dir: Optional[str] = None) -> bool:
    """Kick the async capture. Returns False if a job is already running."""
    global _running
    if _running:
        print(f"{_LOG} already running")
        return False
    _running = True
    asyncio.ensure_future(_run_capture(Path(output_dir) if output_dir else resolve_output_dir()))
    return True


async def _wait_frames(n: int) -> None:
    import omni.kit.app as kit_app

    app = kit_app.get_app()
    for _ in range(max(1, n)):
        await app.next_update_async()


async def _force_full_lod() -> None:
    import carb
    import carb.eventdispatcher

    settings = carb.settings.get_settings()
    current = str(settings.get(_LOD_SETTING) or "").strip().lower()
    if current == "full":
        await _wait_frames(_HYDRA_FRAMES)
        return
    try:
        carb.eventdispatcher.get_eventdispatcher().dispatch_event("stadiumLodToggle", {"lod": "full"})
    except Exception as exc:
        print(f"{_LOG} stadiumLodToggle failed: {exc}")
    deadline_frames = 180
    for _ in range(deadline_frames):
        await _wait_frames(1)
        if str(settings.get(_LOD_SETTING) or "").strip().lower() == "full":
            await _wait_frames(_HYDRA_FRAMES)
            return
    print(f"{_LOG} timed out waiting for lod=full (current={settings.get(_LOD_SETTING)!r})")
    await _wait_frames(_HYDRA_FRAMES)


def _hide_characters(visible: bool) -> None:
    from younite.payload_orchestrator_core_extension import Priority, show_hide

    for path in _HIDE_PATHS:
        show_hide(path, visible, Priority.HIGH, source="splat_view_capture")


def _write_camera_xform(prim, pose: CapturePose) -> None:
    from pxr import Gf, UsdGeom

    from .transforms import camera_basis_rows

    right, up, back = camera_basis_rows(pose.yaw_deg, pose.pitch_deg)
    matrix = Gf.Matrix4d(1.0)
    matrix.SetRow(0, Gf.Vec4d(right[0], right[1], right[2], 0.0))
    matrix.SetRow(1, Gf.Vec4d(up[0], up[1], up[2], 0.0))
    matrix.SetRow(2, Gf.Vec4d(back[0], back[1], back[2], 0.0))
    matrix.SetRow(3, Gf.Vec4d(pose.x, pose.y, pose.z, 1.0))
    xform = UsdGeom.Xformable(prim)
    xform.ClearXformOpOrder()
    xform.AddTransformOp().Set(matrix)


def _ensure_capture_camera(stage):
    from pxr import Usd, UsdGeom

    session = stage.GetSessionLayer()
    with Usd.EditContext(stage, session):
        if stage.GetPrimAtPath(_CAM_PATH):
            stage.RemovePrim(_CAM_PATH)
        cam = UsdGeom.Camera.Define(stage, _CAM_PATH)
        cam.CreateFocalLengthAttr(18.0)
        cam.CreateHorizontalApertureAttr(20.955)
        cam.CreateVerticalApertureAttr(15.2908)
        cam.CreateClippingRangeAttr((1, 100000))
        return cam.GetPrim()


def _fov_y_deg(prim) -> float:
    from pxr import Gf, Usd, UsdGeom

    gf_cam = UsdGeom.Camera(prim).GetCamera(Usd.TimeCode.Default())
    try:
        return float(gf_cam.GetFieldOfView(Gf.Camera.FOVVertical))
    except Exception:
        return 50.0


async def _capture_png() -> Tuple[bytes, int, int]:
    from omni.kit.viewport.utility import capture_viewport_to_buffer, get_active_viewport
    from PIL import Image

    viewport = get_active_viewport()
    if not viewport:
        raise RuntimeError("No active viewport")
    loop = asyncio.get_event_loop()
    future = loop.create_future()

    def _on_buffer(buffer, buffer_size, width, height, pixel_format):
        try:
            ctypes.pythonapi.PyCapsule_GetPointer.restype = ctypes.c_void_p
            ctypes.pythonapi.PyCapsule_GetPointer.argtypes = [ctypes.py_object, ctypes.c_char_p]
            ptr = ctypes.pythonapi.PyCapsule_GetPointer(buffer, None)
            raw = bytes((ctypes.c_ubyte * buffer_size).from_address(ptr))
            img = Image.frombytes("RGBA", (width, height), raw)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            future.set_result((buf.getvalue(), width, height))
        except Exception as exc:
            future.set_exception(exc)

    capture_viewport_to_buffer(viewport, _on_buffer)
    return await future


async def _run_capture(output_dir: Path) -> None:
    global _running
    restored_cam = None
    try:
        import omni.usd
        from omni.kit.viewport.utility import get_active_viewport

        print(f"{_LOG} starting → {output_dir}")
        images_dir = output_dir / "images"
        images_dir.mkdir(parents=True, exist_ok=True)

        await _force_full_lod()

        stage = omni.usd.get_context().get_stage()
        if not stage:
            raise RuntimeError("No USD stage")

        viewport = get_active_viewport()
        if viewport:
            restored_cam = str(getattr(viewport, "camera_path", "") or "")
        cam_prim = _ensure_capture_camera(stage)
        if viewport:
            viewport.set_active_camera(_CAM_PATH)
        await _wait_frames(_MOVE_FRAMES)

        _hide_characters(False)
        await _wait_frames(_HYDRA_FRAMES)

        poses: List[CapturePose] = foyer_capture_poses()
        frames = []
        width = height = 0
        fl_x = fl_y = 0.0
        fov_y = _fov_y_deg(cam_prim)

        for index, pose in enumerate(poses):
            _write_camera_xform(cam_prim, pose)
            await _wait_frames(_MOVE_FRAMES)
            png, w, h = await _capture_png()
            width, height = w, h
            if index == 0:
                fl_x, fl_y = focals_from_fov(h, fov_y)
            name = f"frame_{index:04d}.png"
            (images_dir / name).write_bytes(png)
            frames.append(
                {
                    "file_path": f"./images/{name}",
                    "transform_matrix": opengl_c2w_meters(pose.x, pose.y, pose.z, pose.yaw_deg, pose.pitch_deg),
                }
            )
            if index == 0 or (index + 1) % 10 == 0:
                print(f"{_LOG} {index + 1}/{len(poses)}")

        write_transforms_json(
            output_dir / "transforms.json",
            width=width,
            height=height,
            fl_x=fl_x,
            fl_y=fl_y,
            frames=frames,
        )
        write_frame_md(output_dir / "frame.md", output_dir=output_dir, pose_count=len(poses), width=width, height=height)
        print(f"{_LOG} done {len(frames)} views → {output_dir}")
    except Exception as exc:
        print(f"{_LOG} failed: {exc}")
    finally:
        try:
            _hide_characters(True)
            viewport = None
            try:
                from omni.kit.viewport.utility import get_active_viewport

                viewport = get_active_viewport()
            except Exception:
                viewport = None
            if viewport and restored_cam:
                viewport.set_active_camera(restored_cam)
            await _wait_frames(_MOVE_FRAMES)
        except Exception as restore_exc:
            print(f"{_LOG} restore failed: {restore_exc}")
        _running = False
