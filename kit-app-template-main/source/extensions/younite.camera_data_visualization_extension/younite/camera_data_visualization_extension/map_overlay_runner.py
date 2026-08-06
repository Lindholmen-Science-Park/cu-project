"""
Venue-map sensory overlay — one-shot full-timeline crowd-density grid for the web UI.

v1: single camera (MAP_OVERLAY_CAMERA_ID). To add cameras, loop footprints and dispatch
either one payload with overlays[] or multiple cameraDataVisualizationMapOverlay events.
Sound areas can reuse the same uint8 grid contract with a different kind on the web side.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

# v1 target; extend to a list when more camera feeds are wired.
MAP_OVERLAY_CAMERA_ID = "camera_main_entrance_exit"

from .heatmap_runner import (
    HEATMAP_GRID_H,
    HEATMAP_GRID_W,
    _load_detection_data,
)

def _mask_grid_to_hull(
    grid: np.ndarray,
    bbox: Tuple[float, float, float, float],
    hull_xz: List[Tuple[float, float]],
) -> np.ndarray:
    from .camera_footprint import point_in_convex_hull

    masked = np.zeros_like(grid, dtype=np.uint8)
    min_x, max_x, min_z, max_z = bbox
    span_x = max(max_x - min_x, 1.0)
    span_z = max(max_z - min_z, 1.0)
    h, w = grid.shape
    for row in range(h):
        for col in range(w):
            wx = min_x + ((col + 0.5) / w) * span_x
            wz = min_z + ((row + 0.5) / h) * span_z
            if point_in_convex_hull(wx, wz, hull_xz):
                masked[row, col] = grid[row, col]
    return masked


def _build_full_timeline_grid(
    timestamps: List[int],
    frames: Dict[int, List[Tuple[float, float]]],
    bbox: Tuple[float, float, float, float],
    detection_map: Optional[Dict],
) -> np.ndarray:
    from .heatmap_aggregation import aggregate_range, build_timeline_bins
    from .density_cloud_runner import _build_display_field

    bins = build_timeline_bins(timestamps, frames, bbox, detection_map)
    if not bins:
        return np.zeros((HEATMAP_GRID_H, HEATMAP_GRID_W), dtype=np.float32)

    grid = aggregate_range(bins, 0, len(bins) - 1)
    display, gmax = _build_display_field(grid)
    if gmax <= 0:
        return np.zeros((HEATMAP_GRID_H, HEATMAP_GRID_W), dtype=np.float32)
    return np.clip(display, 0.0, 1.0).astype(np.float32)


def _dispatch_overlay(active: bool, payload: Optional[Dict[str, Any]] = None) -> None:
    from younite.messaging_core_extension.message_utils import dispatch_to_events2

    if active and payload is not None:
        dispatch_to_events2("cameraDataVisualizationMapOverlay", payload)
    else:
        dispatch_to_events2("cameraDataVisualizationMapOverlay", {"active": False})


def start_map_overlay(
    timestamps: List[int],
    frames: Dict[int, List[Tuple[float, float]]],
    camera_id: str,
    footprint: Dict[str, Any],
    detection_map: Optional[Dict],
) -> None:
    display = _build_full_timeline_grid(
        timestamps, frames, footprint["bbox"], detection_map,
    )
    grid_uint8 = np.round(display * 255.0).astype(np.uint8)

    hull_xz = footprint.get("hull_xz") or []
    if hull_xz:
        grid_uint8 = _mask_grid_to_hull(grid_uint8, footprint["bbox"], hull_xz)

    bbox = footprint["bbox"]
    payload = {
        "active": True,
        "cameraId": camera_id,
        "bbox": [float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])],
        "hullXz": [[float(x), float(z)] for x, z in hull_xz],
        "gridW": HEATMAP_GRID_W,
        "gridH": HEATMAP_GRID_H,
        "values": [int(v) for v in grid_uint8.reshape(-1)],
    }
    _dispatch_overlay(True, payload)


def stop_map_overlay() -> None:
    _dispatch_overlay(False)


def main(
    camera_id: str = MAP_OVERLAY_CAMERA_ID,
    data_source: Optional[List[Any]] = None,
    default_data_path: Optional[Path] = None,
    footprint: Optional[Dict] = None,
    detection_map: Optional[Dict] = None,
) -> None:
    timestamps, frames = _load_detection_data(data_source, default_data_path)
    if not timestamps or not footprint:
        return
    start_map_overlay(timestamps, frames, camera_id, footprint, detection_map)
