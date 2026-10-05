"""CCTV MQTT ingest API: Ubuntu POSTs batches; GET returns recent events.

Raw tracker messages and broker hourly aggregates are both folded into one
hourly summary per camera, topic family, and class. Raw events stay stored
so existing readers of `events` keep working.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal

try:
    import boto3
    from botocore.exceptions import ClientError
except ImportError:  # local unit tests without AWS SDK
    boto3 = None

    class ClientError(Exception):
        pass


TABLE_NAME = os.environ.get("TABLE_NAME", "")
CALENDAR_TABLE_NAME = os.environ.get("CALENDAR_TABLE_NAME", "")
ARCHIVE_BUCKET = os.environ.get("ARCHIVE_BUCKET", "")
ARCHIVE_RAW_BATCHES = os.environ.get("ARCHIVE_RAW_BATCHES", "false").lower() == "true"
INGEST_TOKEN = os.environ.get("INGEST_TOKEN", "")
READ_TOKEN = os.environ.get("READ_TOKEN", "")
TTL_SECONDS = int(os.environ.get("TTL_SECONDS", str(90 * 24 * 60 * 60)))
SAMPLE_TRACKER_SECONDS = int(os.environ.get("SAMPLE_TRACKER_SECONDS", "30"))
MAX_BATCH = 200
MAX_PAYLOAD_CHARS = 300_000
DEFAULT_LIMIT = 200
MAX_LIMIT = 1000
MAX_CALENDAR_GAMES = 100
HOUR_MS = 60 * 60 * 1000
HOURLY_KIND = "hourly_detection_summary"
AGGREGATE_TOPIC_PREFIX = "aggregate/hourly/"

dynamodb = boto3.resource("dynamodb") if boto3 is not None and TABLE_NAME else None
s3 = boto3.client("s3") if boto3 is not None and ARCHIVE_BUCKET else None

# Warm-container cache: skip Dynamo writes for the same tracker object in the same sample window.
_tracker_sample_bucket = {}


def handler(event, _context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    path = event.get("rawPath", "/")
    try:
        if method == "GET" and path == "/health":
            return _json(200, {"ok": True})
        if method == "POST" and path == "/ingest":
            _require_token(event, INGEST_TOKEN)
            return _json(200, ingest(_parse_json(event)))
        if method == "GET" and path == "/events":
            params = event.get("queryStringParameters") or {}
            return _json(200, query_events(params))
        if method == "GET" and path == "/calendar":
            params = event.get("queryStringParameters") or {}
            return _json(200, query_calendar(params))
        if method == "POST" and path == "/calendar/import":
            _require_token(event, INGEST_TOKEN)
            return _json(200, import_calendar(_parse_json(event)))
        if method == "GET" and path == "/venue/forecast":
            return _json(200, venue_forecast())
        return _json(404, {"message": "Not found"})
    except PermissionError:
        return _json(401, {"message": "unauthorized"})
    except ValueError as exc:
        return _json(400, {"message": str(exc)})
    except Exception as exc:
        print(f"cctv mqtt api error: {exc}")
        return _json(500, {"message": "Internal server error"})


def ingest(body):
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a non-empty list")
    if len(messages) > MAX_BATCH:
        raise ValueError(f"messages exceeds {MAX_BATCH}")
    now_ms = int(time.time() * 1000)
    expires_at = int(time.time()) + TTL_SECONDS
    kept = []
    for raw in messages:
        if not isinstance(raw, dict):
            raise ValueError("each message must be an object")
        if not _keep_message(raw, now_ms):
            continue
        kept.append(raw)
    raw_items = []
    observations = []
    for raw in kept:
        payload = _payload_dict(raw)
        topic = str(raw.get("topic") or "").strip()
        if _is_hourly_aggregate(topic, payload):
            observations.append(normalize_observation(raw, now_ms))
            continue
        raw_items.append(_to_item(raw, now_ms, expires_at))
        observations.append(normalize_observation(raw, now_ms))
    if ARCHIVE_RAW_BATCHES:
        _archive_batch(raw_items)
    if raw_items:
        _put_items(raw_items)
    if observations:
        _upsert_hourly(observations, expires_at, now_ms)
    return {"accepted": len(messages), "stored": len(kept)}


def _keep_message(raw, now_ms):
    """Drop high-rate tracker rows; keep path, sound, and other topics."""
    topic = str(raw.get("topic") or "")
    if SAMPLE_TRACKER_SECONDS <= 0 or not topic.startswith("dataq/tracker"):
        return True
    payload = raw.get("payload")
    if not isinstance(payload, dict):
        try:
            payload = json.loads(str(payload or ""))
        except (TypeError, json.JSONDecodeError):
            payload = {}
    if not isinstance(payload, dict):
        payload = {}
    serial = str(payload.get("serial") or "")
    if not serial:
        parts = topic.split("/")
        serial = parts[-1] if len(parts) >= 3 else topic
    object_id = str(payload.get("id") or "")
    ts = payload.get("timestamp") or raw.get("received_at_ms") or now_ms
    try:
        ts_ms = int(ts)
    except (TypeError, ValueError):
        ts_ms = now_ms
    bucket = (ts_ms // 1000) // SAMPLE_TRACKER_SECONDS
    key = f"{serial}#{object_id}"
    if _tracker_sample_bucket.get(key) == bucket:
        return False
    _tracker_sample_bucket[key] = bucket
    if len(_tracker_sample_bucket) > 8000:
        _tracker_sample_bucket.clear()
        _tracker_sample_bucket[key] = bucket
    return True


def _is_hourly_aggregate(topic, payload):
    if str(topic or "").startswith(AGGREGATE_TOPIC_PREFIX):
        return True
    return isinstance(payload, dict) and payload.get("aggregate_kind") == HOURLY_KIND


def _payload_dict(raw):
    payload = raw.get("payload") if isinstance(raw, dict) else None
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, str) and payload:
        try:
            parsed = json.loads(payload)
        except json.JSONDecodeError:
            return {}
        if isinstance(parsed, dict):
            return parsed
    return {}


def _soft_int(value):
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _soft_number(value):
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number.is_integer():
        return int(number)
    return number


def _min_present(left, right):
    if left is None:
        return right
    if right is None:
        return left
    return left if left <= right else right


def _max_present(left, right):
    if left is None:
        return right
    if right is None:
        return left
    return left if left >= right else right


def _hour_start_ms(ts_ms):
    return (int(ts_ms) // HOUR_MS) * HOUR_MS


def _serial_of(topic, payload):
    if isinstance(payload, dict):
        serial = payload.get("serial") or payload.get("hostname")
        if serial:
            return str(serial)
    parts = [part for part in str(topic or "").split("/") if part]
    if len(parts) >= 3 and parts[0] == "dataq":
        return parts[-1]
    if str(topic or "").startswith(AGGREGATE_TOPIC_PREFIX) and parts:
        return parts[-1]
    return ""


def _family_from_topic(topic, serial):
    text = str(topic or "")
    if serial and text.endswith("/" + serial):
        return text[: -(len(serial) + 1)]
    return text


def _family_from_aggregate(topic, payload, serial):
    family = payload.get("topic_family") if isinstance(payload, dict) else None
    if family:
        return str(family)
    rest = str(topic or "")
    if rest.startswith(AGGREGATE_TOPIC_PREFIX):
        rest = rest[len(AGGREGATE_TOPIC_PREFIX) :]
    return _family_from_topic(rest, serial)


def _event_time_ms(raw, payload, now_ms):
    stamp = _soft_int(payload.get("timestamp")) if isinstance(payload, dict) else None
    if stamp is None:
        stamp = _soft_int(raw.get("received_at_ms"))
    if stamp is None:
        return now_ms
    return stamp


def _latest_text(value):
    if value is None:
        return None
    if isinstance(value, str):
        text = value
    else:
        text = json.dumps(value, separators=(",", ":"))
    if len(text) > MAX_PAYLOAD_CHARS:
        return text[:MAX_PAYLOAD_CHARS]
    return text


def _parse_latest(value):
    if isinstance(value, str) and value:
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def normalize_observation(raw, now_ms):
    """Map one ingest message onto the shared hourly summary key."""
    topic = str(raw.get("topic") or "").strip()
    if not topic:
        raise ValueError("topic is required")
    payload = _payload_dict(raw)
    if _is_hourly_aggregate(topic, payload):
        return _observation_from_aggregate(raw, topic, payload, now_ms)
    return _observation_from_raw(raw, topic, payload, now_ms)


def _observation_from_aggregate(raw, topic, payload, now_ms):
    bucket = _soft_int(payload.get("bucket_start_ms"))
    if bucket is None:
        bucket = _event_time_ms(raw, payload, now_ms)
    hour_start = _hour_start_ms(bucket)
    serial = _serial_of(topic, payload)
    family = _family_from_aggregate(topic, payload, serial)
    class_name = str(payload.get("class") or "")
    source_id = str(payload.get("id") or raw.get("id") or uuid.uuid4())
    first_seen = _soft_int(payload.get("first_seen_ms"))
    last_seen = _soft_int(payload.get("last_seen_ms"))
    if first_seen is None:
        first_seen = hour_start
    if last_seen is None:
        last_seen = first_seen
    count = _soft_int(payload.get("count"))
    if payload.get("source_topic"):
        source_topic = str(payload.get("source_topic"))
    elif serial and family:
        source_topic = f"{family}/{serial}"
    else:
        source_topic = family
    return {
        "hourStartMs": hour_start,
        "serial": serial,
        "topicFamily": family,
        "class": class_name,
        "count": 0 if count is None else max(0, count),
        "sourceId": source_id,
        "firstSeenMs": first_seen,
        "lastSeenMs": last_seen,
        "maxConfidence": _soft_number(payload.get("max_confidence")),
        "latest": payload.get("latest"),
        "sourceTopic": source_topic,
        "topic": topic,
    }


def _observation_from_raw(raw, topic, payload, now_ms):
    event_ms = _event_time_ms(raw, payload, now_ms)
    hour_start = _hour_start_ms(event_ms)
    serial = _serial_of(topic, payload)
    family = _family_from_topic(topic, serial)
    class_name = str(payload.get("class") or "") if payload else ""
    source_id = str(raw.get("id") or uuid.uuid4())
    return {
        "hourStartMs": hour_start,
        "serial": serial,
        "topicFamily": family,
        "class": class_name,
        "count": 1,
        "sourceId": source_id,
        "firstSeenMs": event_ms,
        "lastSeenMs": event_ms,
        "maxConfidence": _soft_number(payload.get("confidence")) if payload else None,
        "latest": payload or None,
        "sourceTopic": topic,
        "topic": topic,
    }


def _sources_map(state):
    raw = (state or {}).get("sources") or {}
    if not isinstance(raw, dict):
        return {}
    sources = {}
    for key, value in raw.items():
        count = _soft_int(value)
        sources[str(key)] = 0 if count is None else max(0, count)
    return sources


def merge_hourly(state, observation):
    """Fold one observation into an hourly summary.

    The same aggregate or raw id replaces its previous contribution, so a
    replay or an updated hour does not add the count twice.
    """
    current = dict(state or {})
    sources = _sources_map(current)
    sources[str(observation["sourceId"])] = max(0, int(observation["count"]))
    last_seen = _max_present(_soft_int(current.get("lastSeenMs")), _soft_int(observation.get("lastSeenMs")))
    previous_latest_ms = _soft_int(current.get("latestSeenMs"))
    incoming_last = _soft_int(observation.get("lastSeenMs"))
    if previous_latest_ms is not None and (incoming_last is None or incoming_last < previous_latest_ms):
        latest = current.get("latest")
        latest_seen = previous_latest_ms
    else:
        latest = observation.get("latest")
        latest_seen = incoming_last if incoming_last is not None else previous_latest_ms
    current.update(
        {
            "hourStartMs": observation["hourStartMs"],
            "serial": observation.get("serial") or "",
            "topicFamily": observation.get("topicFamily") or "",
            "class": observation.get("class") or "",
            "sources": sources,
            "count": sum(sources.values()),
            "firstSeenMs": _min_present(_soft_int(current.get("firstSeenMs")), _soft_int(observation.get("firstSeenMs"))),
            "lastSeenMs": last_seen,
            "maxConfidence": _max_present(
                _soft_number(current.get("maxConfidence")),
                _soft_number(observation.get("maxConfidence")),
            ),
            "latest": latest,
            "latestSeenMs": latest_seen,
            "sourceTopic": observation.get("sourceTopic") or current.get("sourceTopic") or "",
            "topic": observation.get("topic") or current.get("topic") or "",
        }
    )
    return current


def _hourly_sk(serial, topic_family, class_name):
    def clean(value):
        return str(value or "").replace("#", "_")

    return f"hour#{clean(serial)}#{clean(topic_family)}#{clean(class_name)}"


def _state_from_item(item):
    if not item:
        return None
    return {
        "hourStartMs": _soft_int(item.get("hourStartMs")),
        "serial": item.get("serial") or "",
        "topicFamily": item.get("topicFamily") or "",
        "class": item.get("class") or "",
        "sources": _sources_map(item),
        "count": _soft_int(item.get("count")) or 0,
        "firstSeenMs": _soft_int(item.get("firstSeenMs")),
        "lastSeenMs": _soft_int(item.get("lastSeenMs")),
        "maxConfidence": _soft_number(item.get("maxConfidence")),
        "latest": _parse_latest(item.get("latest")),
        "latestSeenMs": _soft_int(item.get("latestSeenMs")),
        "sourceTopic": item.get("sourceTopic") or "",
        "topic": item.get("topic") or "",
        "version": _soft_int(item.get("version")) or 0,
    }


def _item_from_state(state, pk, sk, expires_at, now_ms):
    item = {
        "pk": pk,
        "sk": sk,
        "recordType": "hourly_summary",
        "schemaVersion": 1,
        "aggregateKind": HOURLY_KIND,
        "hourStartMs": state["hourStartMs"],
        "serial": state.get("serial") or "",
        "topicFamily": state.get("topicFamily") or "",
        "class": state.get("class") or "",
        "count": int(state.get("count") or 0),
        "sources": {str(key): int(value) for key, value in _sources_map(state).items()},
        "firstSeenMs": state.get("firstSeenMs"),
        "lastSeenMs": state.get("lastSeenMs"),
        "latestSeenMs": state.get("latestSeenMs"),
        "sourceTopic": state.get("sourceTopic") or "",
        "topic": state.get("topic") or "",
        "updatedAtMs": now_ms,
        "expiresAt": expires_at,
        "version": int(state.get("version") or 0),
    }
    if state.get("maxConfidence") is not None:
        item["maxConfidence"] = state["maxConfidence"]
    latest = _latest_text(state.get("latest"))
    if latest is not None:
        item["latest"] = latest
    return {key: value for key, value in item.items() if value is not None}


def _conditional_failed(exc):
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return False
    return response.get("Error", {}).get("Code") == "ConditionalCheckFailedException"


def _upsert_hourly(observations, expires_at, now_ms):
    grouped = {}
    for observation in observations:
        pk = _hour_pk(observation["hourStartMs"])
        sk = _hourly_sk(observation["serial"], observation["topicFamily"], observation["class"])
        grouped.setdefault((pk, sk), []).append(observation)
    table = _table()
    for (pk, sk), group in grouped.items():
        _upsert_hourly_key(table, pk, sk, group, expires_at, now_ms)


def _upsert_hourly_key(table, pk, sk, observations, expires_at, now_ms):
    for _attempt in range(5):
        existing = table.get_item(Key={"pk": pk, "sk": sk}).get("Item")
        state = _state_from_item(existing)
        for observation in observations:
            state = merge_hourly(state, observation)
        previous = 0 if not existing else (_soft_int(existing.get("version")) or 0)
        state["version"] = previous + 1
        item = _dynamo_safe(_item_from_state(state, pk, sk, expires_at, now_ms))
        try:
            if existing is None:
                table.put_item(Item=item, ConditionExpression="attribute_not_exists(pk)")
            else:
                table.put_item(
                    Item=item,
                    ConditionExpression="version = :v",
                    ExpressionAttributeValues={":v": item["version"] - 1},
                )
            return
        except ClientError as exc:
            if _conditional_failed(exc):
                continue
            raise
    raise RuntimeError("hourly merge conflict")


def _query_hourly(table, since_ms, until_ms, topic, serial, limit):
    collected = []
    hour_ms = HOUR_MS
    start = (since_ms // hour_ms) * hour_ms
    end = (until_ms // hour_ms) * hour_ms
    cursor = end
    hours = []
    while cursor >= start and len(hours) <= 48:
        hours.append(cursor)
        cursor -= hour_ms
    for hour in hours:
        if len(collected) >= limit:
            break
        response = table.query(
            KeyConditionExpression="pk = :pk AND begins_with(sk, :sk)",
            ExpressionAttributeValues={":pk": _hour_pk(hour), ":sk": "hour#"},
        )
        for item in response.get("Items") or []:
            if not str(item.get("sk") or "").startswith("hour#"):
                continue
            view = _hourly_view(item)
            if topic and topic not in {view.get("topic"), view.get("sourceTopic")}:
                continue
            if serial and view.get("serial") != serial:
                continue
            hour_start = view.get("hourStartMs") or 0
            if hour_start >= until_ms or hour_start + HOUR_MS <= since_ms:
                continue
            collected.append(view)
            if len(collected) >= limit:
                break
    collected.sort(key=lambda row: (-int(row.get("hourStartMs") or 0), row.get("serial") or "", row.get("class") or ""))
    return collected


def _hourly_view(item):
    max_confidence = _soft_number(item.get("maxConfidence"))
    view = {
        "hourStartMs": _soft_int(item.get("hourStartMs")) or 0,
        "serial": item.get("serial") or "",
        "topicFamily": item.get("topicFamily") or "",
        "class": item.get("class") or "",
        "count": _soft_int(item.get("count")) or 0,
        "firstSeenMs": _soft_int(item.get("firstSeenMs")),
        "lastSeenMs": _soft_int(item.get("lastSeenMs")),
        "latest": _parse_latest(item.get("latest")),
        "sourceTopic": item.get("sourceTopic") or "",
        "topic": item.get("topic") or "",
    }
    if max_confidence is not None:
        view["maxConfidence"] = max_confidence
    return view


_OCCUPANCY_FIELDS = {
    "Human": "human",
    "Car": "car",
    "Bike": "bike",
    "Bus": "bus",
    "Truck": "truck",
}


def _window_has_camera_counts(events):
    for event in events:
        topic = str(event.get("topic") or "")
        payload = event.get("payload") if isinstance(event.get("payload"), dict) else {}
        if topic.startswith("dataq/tracker/"):
            return True
        if topic.startswith("dataq/event/") and payload.get("scenarioType") == "OccupancyInArea":
            return True
    return False


def _is_live_window(since_ms, until_ms, now_ms):
    return until_ms >= now_ms - 120_000 and (until_ms - since_ms) <= 5 * 60_000


def _newest_hour(rows):
    if not rows:
        return []
    newest = max(int(row.get("hourStartMs") or 0) for row in rows)
    return [row for row in rows if int(row.get("hourStartMs") or 0) == newest]


def _hourly_rows_for_window(table, since_ms, until_ms, serial, limit, now_ms):
    """Hour overlapping the query, or the newest older hour for a live window."""
    rows = _newest_hour(_query_hourly(table, since_ms, until_ms, "", serial, limit))
    if rows or not _is_live_window(since_ms, until_ms, now_ms):
        return rows
    hour = _hour_start_ms(until_ms)
    for _step in range(48):
        rows = _query_hourly(table, hour, hour + HOUR_MS - 1, "", serial, limit)
        if rows:
            return rows
        hour -= HOUR_MS
    return []


def project_hourly_events(rows, received_at_ms):
    """Turn one hour of class counts into the occupancy events the reader already understands."""
    by_serial = {}
    for row in rows:
        source_topic = str(row.get("sourceTopic") or "")
        family = str(row.get("topicFamily") or "")
        if family != "dataq/tracker" and not source_topic.startswith("dataq/tracker/"):
            continue
        serial = str(row.get("serial") or "")
        if not serial:
            continue
        counts = by_serial.setdefault(serial, {})
        class_name = str(row.get("class") or "")
        counts[class_name] = counts.get(class_name, 0) + int(row.get("count") or 0)
    events = []
    for serial in sorted(by_serial):
        counts = by_serial[serial]
        payload = {"scenarioType": "OccupancyInArea", "serial": serial}
        for class_name, field in _OCCUPANCY_FIELDS.items():
            if class_name in counts:
                payload[field] = counts[class_name]
        if "human" not in payload and counts.get("Head"):
            payload["human"] = counts["Head"]
        if not any(field in payload for field in ("human", "car", "bike", "bus", "truck")):
            payload["human"] = 0
        events.append(
            {
                "id": f"hour-{serial}",
                "topic": "dataq/event/ScenarioANY",
                "payload": payload,
                "receivedAtMs": int(received_at_ms),
                "serial": serial,
                "truncated": False,
            }
        )
    return events


def query_events(params):
    table = _table()
    limit = _limit(params.get("limit"))
    since_ms = _int_param(params.get("since"), default=int(time.time() * 1000) - 3600_000)
    until_ms = _int_param(params.get("until"), default=int(time.time() * 1000) + 60_000)
    if until_ms < since_ms:
        raise ValueError("until must be >= since")
    topic = (params.get("topic") or "").strip()
    serial = (params.get("serial") or "").strip()
    items = []
    if topic:
        items = _query_topic(table, topic, since_ms, until_ms, limit * 4 if serial else limit)
    else:
        items = _query_hours(table, since_ms, until_ms, limit * 4 if serial else limit)
    events = []
    for item in items:
        if str(item.get("sk") or "").startswith("hour#") or item.get("recordType") == "hourly_summary":
            continue
        event = _from_item(item)
        if serial and event.get("serial") != serial:
            continue
        events.append(event)
        if len(events) >= limit:
            break
    if not topic and not _window_has_camera_counts(events):
        now_ms = int(time.time() * 1000)
        rows = _hourly_rows_for_window(table, since_ms, until_ms, serial, limit, now_ms)
        events = project_hourly_events(rows, until_ms) + events
        if len(events) > limit:
            events = events[:limit]
    return {"events": events, "count": len(events)}


def import_calendar(body):
    """Store a reviewed, normalized one-off schedule import."""
    games = body.get("games")
    if not isinstance(games, list) or not games:
        raise ValueError("games must be a non-empty list")
    if len(games) > MAX_CALENDAR_GAMES:
        raise ValueError(f"games exceeds {MAX_CALENDAR_GAMES}")
    imported_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    items = [_calendar_item(game, imported_at) for game in games]
    table = _calendar_table()
    with table.batch_writer(overwrite_by_pkeys=["pk", "sk"]) as batch:
        for item in items:
            batch.put_item(Item=_dynamo_safe(item))
    return {"imported": len(items), "importedAt": imported_at}


def query_calendar(params):
    table = _calendar_table()
    start = _iso_param(params.get("from"), "0000-01-01T00:00:00Z")
    end = _iso_param(params.get("until"), "9999-12-31T23:59:59Z")
    if end < start:
        raise ValueError("until must be >= from")
    response = table.query(
        KeyConditionExpression="pk = :pk AND sk BETWEEN :a AND :b",
        ExpressionAttributeValues={
            ":pk": "team#frolunda-home",
            ":a": f"game#{start}",
            ":b": f"game#{end}~",
        },
        ScanIndexForward=True,
    )
    competition = str(params.get("competition") or "").upper()
    games = []
    for item in response.get("Items") or []:
        game = {key: value for key, value in item.items() if key not in {"pk", "sk"}}
        if competition and game.get("competition") != competition:
            continue
        games.append(game)
    return {"games": games, "count": len(games)}


def venue_forecast():
    """Separate forecast contract; never substitutes live observations."""
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    upcoming = query_calendar({"from": now})["games"]
    return {
        "status": "insufficient_data",
        "generatedAt": now,
        "scope": "arena",
        "game": upcoming[0] if upcoming else None,
        "forecast": [],
        "reason": "historical_aggregates_not_available",
        "requirements": [
            "camera_zone_mapping",
            "anonymous_15_minute_history",
            "comparable_match_baseline",
        ],
    }


def _calendar_item(game, imported_at):
    if not isinstance(game, dict):
        raise ValueError("each game must be an object")
    required = ("id", "competition", "startsAt", "homeTeam", "awayTeam", "venue", "status")
    normalized = {}
    for field in required:
        value = str(game.get(field) or "").strip()
        if not value:
            raise ValueError(f"game {field} is required")
        normalized[field] = value
    normalized["startsAt"] = _iso_param(normalized["startsAt"], None)
    normalized["competition"] = normalized["competition"].upper()
    if normalized["competition"] not in {"SHL", "CHL"}:
        raise ValueError("competition must be SHL or CHL")
    if "sourceUrl" in game:
        normalized["sourceUrl"] = str(game["sourceUrl"])
    if isinstance(game.get("score"), dict):
        normalized["score"] = game["score"]
    normalized["importedAt"] = imported_at
    normalized["pk"] = "team#frolunda-home"
    normalized["sk"] = f"game#{normalized['startsAt']}#{normalized['competition']}#{normalized['id']}"
    return normalized


def _to_item(raw, now_ms, expires_at):
    topic = str(raw.get("topic") or "").strip()
    if not topic:
        raise ValueError("topic is required")
    payload = raw.get("payload")
    if payload is None:
        payload_text = ""
    elif isinstance(payload, (dict, list)):
        payload_text = json.dumps(payload, separators=(",", ":"))
    else:
        payload_text = str(payload)
    oversized = len(payload_text) > MAX_PAYLOAD_CHARS
    if oversized:
        payload_text = payload_text[:MAX_PAYLOAD_CHARS]
    received_ms = _int_param(raw.get("received_at_ms"), default=now_ms)
    msg_id = str(raw.get("id") or uuid.uuid4())
    serial = _extract_serial(topic, payload_text)
    hour_pk = _hour_pk(received_ms)
    sk = f"{received_ms:020d}#{msg_id}"
    item = {
        "pk": hour_pk,
        "sk": sk,
        "topicKey": f"t#{topic}",
        "topic": topic,
        "payload": payload_text,
        "receivedAtMs": received_ms,
        "id": msg_id,
        "expiresAt": expires_at,
        "truncated": oversized,
    }
    if serial:
        item["serial"] = serial
    return item


def _from_item(item):
    payload_text = item.get("payload") or ""
    parsed = None
    try:
        parsed = json.loads(payload_text)
    except (TypeError, json.JSONDecodeError):
        parsed = payload_text
    return {
        "id": item.get("id"),
        "topic": item.get("topic"),
        "payload": parsed,
        "receivedAtMs": int(item.get("receivedAtMs") or 0),
        "serial": item.get("serial"),
        "truncated": bool(item.get("truncated")),
    }


def _extract_serial(topic, payload_text):
    try:
        data = json.loads(payload_text)
    except (TypeError, json.JSONDecodeError):
        data = None
    if isinstance(data, dict):
        serial = data.get("serial") or data.get("hostname")
        if serial:
            return str(serial)
    parts = topic.split("/")
    if len(parts) >= 3 and parts[0] == "dataq":
        return parts[-1]
    return ""


def _hour_pk(received_ms):
    dt = datetime.fromtimestamp(received_ms / 1000, tz=timezone.utc)
    return f"h#{dt.strftime('%Y-%m-%dT%H')}"


def _query_topic(table, topic, since_ms, until_ms, limit):
    kwargs = {
        "IndexName": "topic-time",
        "KeyConditionExpression": "topicKey = :pk AND sk BETWEEN :a AND :b",
        "ExpressionAttributeValues": {
            ":pk": f"t#{topic}",
            ":a": f"{since_ms:020d}#",
            ":b": f"{until_ms:020d}#~",
        },
        "Limit": min(limit, MAX_LIMIT),
        "ScanIndexForward": False,
    }
    return table.query(**kwargs).get("Items") or []


def _query_hours(table, since_ms, until_ms, limit):
    collected = []
    hour_ms = 60 * 60 * 1000
    start = (since_ms // hour_ms) * hour_ms
    end = (until_ms // hour_ms) * hour_ms
    hours = []
    cursor = end
    while cursor >= start:
        hours.append(cursor)
        cursor -= hour_ms
        if len(hours) > 48:
            break
    for hour in hours:
        if len(collected) >= limit:
            break
        pk = _hour_pk(hour)
        resp = table.query(
            KeyConditionExpression="pk = :pk AND sk BETWEEN :a AND :b",
            ExpressionAttributeValues={
                ":pk": pk,
                ":a": f"{since_ms:020d}#",
                ":b": f"{until_ms:020d}#~",
            },
            Limit=min(limit - len(collected), MAX_LIMIT),
            ScanIndexForward=False,
        )
        collected.extend(resp.get("Items") or [])
    return collected


def _put_items(items):
    table = _table()
    with table.batch_writer() as batch:
        for item in items:
            batch.put_item(Item=_dynamo_safe(item))


def _archive_batch(items):
    if not ARCHIVE_BUCKET or s3 is None:
        return
    now = datetime.now(timezone.utc)
    key = f"ingest/{now:%Y/%m/%d/%H}/{uuid.uuid4().hex}.json"
    body = json.dumps({"messages": [_from_item(item) for item in items]}, separators=(",", ":"))
    try:
        s3.put_object(
            Bucket=ARCHIVE_BUCKET,
            Key=key,
            Body=body.encode("utf-8"),
            ContentType="application/json",
            ServerSideEncryption="AES256",
        )
    except ClientError as exc:
        print(f"archive put failed: {exc}")


def _dynamo_safe(item):
    return json.loads(json.dumps(item), parse_float=Decimal)


def _table():
    if dynamodb is None or not TABLE_NAME:
        raise RuntimeError("TABLE_NAME is not configured")
    return dynamodb.Table(TABLE_NAME)


def _calendar_table():
    if dynamodb is None or not CALENDAR_TABLE_NAME:
        raise RuntimeError("CALENDAR_TABLE_NAME is not configured")
    return dynamodb.Table(CALENDAR_TABLE_NAME)


def _require_token(event, expected):
    if not expected:
        raise PermissionError("token not configured")
    headers = {str(k).lower(): v for k, v in (event.get("headers") or {}).items()}
    provided = headers.get("x-api-key") or ""
    auth = headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        provided = auth[7:].strip()
    if not hmac.compare_digest(hashlib.sha256(provided.encode()).digest(), hashlib.sha256(expected.encode()).digest()):
        raise PermissionError("unauthorized")


def _parse_json(event):
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid json") from exc
    if not isinstance(data, dict):
        raise ValueError("invalid json")
    return data


def _limit(raw):
    if raw is None or raw == "":
        return DEFAULT_LIMIT
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid limit") from exc
    return max(1, min(value, MAX_LIMIT))


def _int_param(raw, default):
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid integer") from exc


def _iso_param(raw, default):
    if raw is None or raw == "":
        return default
    value = str(raw).strip()
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("invalid ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _json(status, body):
    return {
        "statusCode": status,
        "headers": {
            "content-type": "application/json",
            "cache-control": "no-store",
        },
        "body": json.dumps(body, default=_json_default),
    }


def _json_default(value):
    if isinstance(value, Decimal):
        if value % 1 == 0:
            return int(value)
        return float(value)
    raise TypeError(type(value))
