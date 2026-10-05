"""
Hourly sensory estimates for the venue map — a typical day from recent days.

Busy cameras log more than a page (1000 rows) per hour, so each Stockholm hour
is represented by one short all-camera slice (SAMPLE_MS at SAMPLE_OFFSET_MS).
Past slices never change and stay cached for the session.

Profile per hour, averaged over the days that had data:
- people: average people in view across all cameras (tracker rows / 30 s buckets)
- soundDb: energy mean of every microphone LEQ in that slice

Not game-specific. Match-day estimates belong to /venue/forecast once there are
past home games with camera data.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from . import map_overlay_runner as overlay

FIRST_HOUR = 8
LAST_HOUR = 23
LIVE_ESTIMATE_DAYS = 7
HISTORY_MAX_AGE_DAYS = 90
HISTORY_MAX_SPAN_DAYS = 7
SAMPLE_OFFSET_MS = 27 * 60_000
SAMPLE_MS = 3 * 60_000
_PROFILE_TTL_S = 10 * 60
_FETCH_WORKERS = 8

_SLICE_CACHE: Dict[int, List[dict]] = {}
_PROFILE_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}

Slice = Tuple[date, int, int, int]


def _last_sunday(year: int, month: int) -> date:
    last = date(year, month, 31)
    return last - timedelta(days=(last.weekday() + 1) % 7)


def _stockholm_daytime_offset(civil: date) -> timedelta:
    """CET or CEST between 08 and 24. Kit Python has no tzdata, so this is the EU rule."""
    if _last_sunday(civil.year, 3) <= civil < _last_sunday(civil.year, 10):
        return timedelta(hours=2)
    return timedelta(hours=1)


def stockholm_now() -> datetime:
    now_utc = datetime.now(timezone.utc)
    spring = _last_sunday(now_utc.year, 3)
    autumn = _last_sunday(now_utc.year, 10)
    dst_start = datetime(spring.year, spring.month, spring.day, 1, tzinfo=timezone.utc)
    dst_end = datetime(autumn.year, autumn.month, autumn.day, 1, tzinfo=timezone.utc)
    offset = timedelta(hours=2) if dst_start <= now_utc < dst_end else timedelta(hours=1)
    return now_utc.astimezone(timezone(offset))


def clamp_hour(hour: int) -> int:
    return max(FIRST_HOUR, min(LAST_HOUR, int(hour)))


def _parse_civil(value: Optional[str]) -> Optional[date]:
    try:
        return datetime.strptime(value or "", "%Y-%m-%d").date()
    except ValueError:
        print(f"[camera_data_viz] estimate ignored date {value!r}")
        return None


def resolve_days(window: str, day: Optional[str], end: Optional[str]) -> Optional[List[date]]:
    """Live: the last week including today. Range: each chosen Stockholm date, at most a week."""
    today = stockholm_now().date()
    if window not in ("day", "range"):
        return [today - timedelta(days=offset) for offset in range(LIVE_ESTIMATE_DAYS - 1, -1, -1)]
    start = _parse_civil(day)
    finish = _parse_civil(end) if window == "range" and end else start
    if start is None or finish is None:
        return None
    if finish < start:
        print(f"[camera_data_viz] estimate period {start}…{finish} is reversed")
        return None
    span = (finish - start).days + 1
    if span > HISTORY_MAX_SPAN_DAYS:
        print(f"[camera_data_viz] estimate period is {span} days; max is {HISTORY_MAX_SPAN_DAYS}")
        return None
    oldest = today - timedelta(days=HISTORY_MAX_AGE_DAYS)
    if start < oldest or finish > today:
        print(f"[camera_data_viz] estimate period {start}…{finish} is outside {oldest}…{today}")
        return None
    return [start + timedelta(days=offset) for offset in range(span)]


def _stockholm_midnight_offset(civil: date) -> timedelta:
    """CET or CEST at local midnight. Kit Python has no tzdata, so this is the EU rule."""
    if _last_sunday(civil.year, 3) < civil <= _last_sunday(civil.year, 10):
        return timedelta(hours=2)
    return timedelta(hours=1)


def period_windows(days: List[date]) -> List[Tuple[int, int]]:
    """Each chosen date as a full Stockholm day, [start, end] ms."""
    windows: List[Tuple[int, int]] = []
    for civil in days:
        start = datetime(
            civil.year, civil.month, civil.day, tzinfo=timezone(_stockholm_midnight_offset(civil))
        )
        nxt = civil + timedelta(days=1)
        end = datetime(nxt.year, nxt.month, nxt.day, tzinfo=timezone(_stockholm_midnight_offset(nxt)))
        windows.append((int(start.timestamp() * 1000), int(end.timestamp() * 1000) - 1))
    return windows


def _slices(days: List[date], hours: List[int]) -> List[Slice]:
    """(day, hour, since, until) for every slice that has already ended."""
    now_ms = int(time.time() * 1000)
    out: List[Slice] = []
    for civil in days:
        tz = timezone(_stockholm_daytime_offset(civil))
        for hour in hours:
            hour_start = datetime(civil.year, civil.month, civil.day, hour, tzinfo=tz)
            since = int(hour_start.timestamp() * 1000) + SAMPLE_OFFSET_MS
            until = since + SAMPLE_MS
            if until <= now_ms:
                out.append((civil, hour, since, until))
    return out


def _fetch_slice(item: Slice) -> List[dict]:
    _civil, hour, since, until = item
    cached = _SLICE_CACHE.get(since)
    if cached is not None:
        return cached
    events = overlay.fetch_window(None, since, until, 1, f"{_civil} {hour:02d}:00")
    _SLICE_CACHE[since] = events
    return events


def fetch_slices(days: List[date], hours: List[int]) -> Dict[Tuple[date, int], Tuple[int, List[dict]]]:
    """Worker thread. (day, hour) → (slice end ms, events)."""
    items = _slices(days, hours)
    if not items:
        return {}
    with ThreadPoolExecutor(max_workers=min(_FETCH_WORKERS, len(items))) as pool:
        batches = list(pool.map(_fetch_slice, items))
    return {(civil, hour): (until, events) for (civil, hour, _since, until), events in zip(items, batches)}


def _covered_ms(events: List[dict], until_ms: int) -> int:
    """A full page is cut short at its oldest row; otherwise the whole slice counts."""
    if len(events) < overlay._PAGE_LIMIT:
        return SAMPLE_MS
    stamps = [int(e["receivedAtMs"]) for e in events if isinstance(e.get("receivedAtMs"), (int, float))]
    return max(overlay.OCCUPANCY_BUCKET_MS, until_ms - min(stamps)) if stamps else SAMPLE_MS


def _people_in_view(events: List[dict], until_ms: int, serials: List[str]) -> float:
    """Average people at once: each tracker id counts once per 30 s bucket."""
    frames = overlay.tracker_frames_by_serial(events)
    buckets = max(1.0, _covered_ms(events, until_ms) / overlay.OCCUPANCY_BUCKET_MS)
    seen = {
        (serial, timestamp // overlay.OCCUPANCY_BUCKET_MS, person_id)
        for serial in serials
        for timestamp, person_id, _x, _y in frames.get(serial, [])
    }
    return len(seen) / buckets


def summarize_profile(
    slices: Dict[Tuple[date, int], Tuple[int, List[dict]]],
    serials: List[str],
    days: List[date],
) -> Dict[str, Any]:
    hours: List[Dict[str, Any]] = []
    for hour in range(FIRST_HOUR, LAST_HOUR + 1):
        people: List[float] = []
        leq: List[float] = []
        for civil in days:
            entry = slices.get((civil, hour))
            if not entry or not entry[1]:
                continue
            until_ms, events = entry
            people.append(_people_in_view(events, until_ms, serials))
            for serial, values in overlay.sound_leq_by_serial(events).items():
                if serial in serials:
                    leq.extend(values)
        level = overlay.energy_mean_db(leq)
        hours.append({
            "hour": hour,
            "people": round(sum(people) / len(people), 1) if people else None,
            "soundDb": round(level, 1) if level is not None else None,
            "days": len(people),
        })
    return {
        "firstHour": FIRST_HOUR,
        "lastHour": LAST_HOUR,
        "from": days[0].isoformat(),
        "to": days[-1].isoformat(),
        "hours": hours,
    }


def profile_for(key: str, days: List[date], serials: List[str], live: bool) -> Dict[str, Any]:
    """Worker thread. Live profiles refresh every few minutes because today keeps growing."""
    cached = _PROFILE_CACHE.get(key)
    if cached and (not live or time.time() - cached[0] < _PROFILE_TTL_S):
        return cached[1]
    started = time.time()
    profile = summarize_profile(fetch_slices(days, list(range(FIRST_HOUR, LAST_HOUR + 1))), serials, days)
    _PROFILE_CACHE[key] = (time.time(), profile)
    print(f"[camera_data_viz] estimate {key}: {len(days)} days in {time.time() - started:.1f}s")
    return profile


def build_hour_layers(
    cameras: List[Tuple[str, str, str]],
    slices: Dict[Tuple[date, int], Tuple[int, List[dict]]],
) -> List[Dict[str, Any]]:
    """Main thread. Crowd: busiest moment in each metre across the slices. Sound: loudest LEQ."""
    day_events = [events for _until, events in slices.values() if events]
    if not day_events:
        return []
    frames_by_day = [overlay.tracker_frames_by_serial(events) for events in day_events]
    leq_by_day = [overlay.sound_leq_by_serial(events) for events in day_events]
    layers: List[Dict[str, Any]] = []
    for camera_id, prim_path, serial in cameras:
        projector = overlay.ground_projector(prim_path)
        if not projector:
            continue
        project, hull = projector
        peak: Dict[Tuple[int, int], float] = {}
        for frames in frames_by_day:
            for cell, count in overlay.peak_people_cells(project(frames.get(serial, []))).items():
                if count > peak.get(cell, 0.0):
                    peak[cell] = float(count)
        crowd = overlay.patch_grid(overlay.metre_cells_to_patches(peak), overlay.KIND_CROWD)
        if crowd:
            layers.append(overlay.layer_payload(overlay.KIND_CROWD, camera_id, hull, crowd))
        readings = [value for leq in leq_by_day for value in leq.get(serial, [])]
        level = max(readings) if readings else None
        sound = overlay.sound_grid(hull, level) if level is not None else None
        if sound:
            layers.append(overlay.layer_payload(overlay.KIND_SOUND, camera_id, hull, sound))
    return layers
