"""CCTV MQTT ingest API: Ubuntu POSTs batches; GET returns recent events."""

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
    stored = []
    for raw in messages:
        if not isinstance(raw, dict):
            raise ValueError("each message must be an object")
        if not _keep_message(raw, now_ms):
            continue
        stored.append(_to_item(raw, now_ms, expires_at))
    if ARCHIVE_RAW_BATCHES:
        _archive_batch(stored)
    if stored:
        _put_items(stored)
    return {"accepted": len(messages), "stored": len(stored)}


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
        event = _from_item(item)
        if serial and event.get("serial") != serial:
            continue
        events.append(event)
        if len(events) >= limit:
            break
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
