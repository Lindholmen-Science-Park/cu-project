"""
Pre-aggregate detection frames into timeline bins for weighted heatmap display.
"""

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .heatmap_runner import (
    HEATMAP_ADD_SCALE,
    HEATMAP_GAUSSIAN_SIGMA,
    HEATMAP_GRID_H,
    HEATMAP_GRID_W,
    _add_detections_to_grid,
)

DEFAULT_BIN_COUNT = 20
MIN_BIN_COUNT = 4
FAUX_DAY_START_MINUTES = 8 * 60  # 08:00
FAUX_DAY_SPAN_MINUTES = 16 * 60  # 08:00 -> 00:00 (next day)


def format_faux_day_label(fraction_0_to_1: float) -> str:
    """Map clip position [0,1] to faux clock label 08:00 … 00:00."""
    f = max(0.0, min(1.0, float(fraction_0_to_1)))
    total_minutes = FAUX_DAY_START_MINUTES + int(round(f * FAUX_DAY_SPAN_MINUTES))
    if total_minutes >= 24 * 60:
        total_minutes = 0
    hours = total_minutes // 60
    minutes = total_minutes % 60
    return f"{hours:02d}:{minutes:02d}"


def _resolve_bin_count(timestamp_count: int, requested: int) -> int:
    if timestamp_count <= 0:
        return MIN_BIN_COUNT
    return max(MIN_BIN_COUNT, min(requested, timestamp_count))


def _smooth_grid(grid: np.ndarray, sigma: float = 0.8) -> np.ndarray:
    try:
        from scipy.ndimage import gaussian_filter
        return gaussian_filter(grid, sigma=sigma)
    except Exception:
        return grid


def build_timeline_bins(
    timestamps: List[int],
    frames: Dict[int, List[Tuple[float, float]]],
    bbox: Tuple[float, float, float, float],
    detection_map: Optional[Dict],
    n_bins: int = DEFAULT_BIN_COUNT,
) -> List[Dict[str, Any]]:
    """Split clip into equal-width time bins; each bin holds summed density grid."""
    if not timestamps:
        return []

    bin_count = _resolve_bin_count(len(timestamps), n_bins)
    min_ts = timestamps[0]
    max_ts = timestamps[-1]
    span = max(max_ts - min_ts, 1)

    bins: List[Dict[str, Any]] = []
    for i in range(bin_count):
        start_ms = min_ts + int((i / bin_count) * span)
        end_ms = min_ts + int(((i + 1) / bin_count) * span) if i < bin_count - 1 else max_ts + 1
        grid = np.zeros((HEATMAP_GRID_H, HEATMAP_GRID_W), dtype=np.float64)
        activity = 0
        for t in timestamps:
            if t < start_ms or t >= end_ms:
                continue
            points = frames.get(t, [])
            activity += len(points)
            if points:
                _add_detections_to_grid(
                    grid, points, bbox, detection_map,
                    HEATMAP_ADD_SCALE, HEATMAP_GAUSSIAN_SIGMA,
                )
        if activity > 0:
            grid = _smooth_grid(grid)
        fraction = i / max(bin_count - 1, 1)
        bins.append({
            "index": i,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "activity": activity,
            "grid": grid,
            "label": format_faux_day_label(fraction),
        })

    return bins


def aggregate_range(
    bins: List[Dict[str, Any]],
    start_bin: int,
    end_bin: int,
) -> np.ndarray:
    """Merge precomputed bin grids for [start_bin, end_bin] inclusive."""
    if not bins:
        return np.zeros((HEATMAP_GRID_H, HEATMAP_GRID_W), dtype=np.float64)
    lo = max(0, min(start_bin, end_bin))
    hi = min(len(bins) - 1, max(start_bin, end_bin))
    merged = np.zeros((HEATMAP_GRID_H, HEATMAP_GRID_W), dtype=np.float64)
    for i in range(lo, hi + 1):
        merged += bins[i]["grid"]
    if np.max(merged) > 0:
        merged = _smooth_grid(merged, sigma=0.5)
    return merged


def build_timeline_metadata(
    bins: List[Dict[str, Any]],
    selected_start_bin: int,
    selected_end_bin: int,
) -> Dict[str, Any]:
    """Serialize bin metadata for web UI (no grid arrays)."""
    full_activity = sum(b["activity"] for b in bins)
    return {
        "playback": "timeline",
        "binCount": len(bins),
        "bins": [
            {"index": b["index"], "activity": b["activity"], "label": b["label"]}
            for b in bins
        ],
        "fullClipActivity": full_activity,
        "selectedStartBin": selected_start_bin,
        "selectedEndBin": selected_end_bin,
    }
