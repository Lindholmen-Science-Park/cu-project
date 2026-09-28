#!/usr/bin/env python3
"""Subscribe to the on-prem MQTT broker, persist locally, POST batches to AWS."""

from __future__ import annotations

import json
import os
import queue
import sqlite3
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path



MQTT_HOST = os.environ.get("MQTT_HOST", "10.2.201.10")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
MQTT_USER = os.environ.get("MQTT_USER", "")
MQTT_PASSWORD = os.environ.get("MQTT_PASSWORD", "")
MQTT_TOPIC = os.environ.get("MQTT_TOPIC", "#")
MQTT_CLIENT_ID = os.environ.get("MQTT_CLIENT_ID", "goteverse-cctv-forwarder")
INGEST_URL = os.environ.get("INGEST_URL", "")
INGEST_TOKEN = os.environ.get("INGEST_TOKEN", "")
DATA_DIR = Path(os.environ.get("DATA_DIR", "/var/lib/goteverse-mqtt-forwarder"))
FLUSH_SECONDS = float(os.environ.get("FLUSH_SECONDS", "5"))
FLUSH_BATCH = int(os.environ.get("FLUSH_BATCH", "50"))
KEEP_DAYS = int(os.environ.get("KEEP_DAYS", "14"))
INCOMING = queue.Queue(maxsize=20_000)


def db_path() -> Path:
    return DATA_DIR / "outbox.sqlite"


def archive_path() -> Path:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return DATA_DIR / "archive" / f"{day}.jsonl"


def connect_db() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "archive").mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path(), timeout=30, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS outbox (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            msg_id TEXT NOT NULL,
            received_at_ms INTEGER NOT NULL,
            topic TEXT NOT NULL,
            payload TEXT NOT NULL,
            sent INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_outbox_sent ON outbox(sent, id)")
    return conn


def decode_payload(raw: bytes | bytearray) -> object:
    text = bytes(raw).decode("utf-8", errors="replace")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def persist(conn: sqlite3.Connection, topic: str, payload_obj: object, received_at_ms: int) -> None:
    msg_id = str(uuid.uuid4())
    payload_text = json.dumps(payload_obj, separators=(",", ":")) if not isinstance(payload_obj, str) else payload_obj
    conn.execute(
        "INSERT INTO outbox(msg_id, received_at_ms, topic, payload, sent) VALUES (?, ?, ?, ?, 0)",
        (msg_id, received_at_ms, topic, payload_text),
    )
    row = {
        "id": msg_id,
        "received_at_ms": received_at_ms,
        "topic": topic,
        "payload": payload_obj,
    }
    with archive_path().open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, separators=(",", ":")) + "\n")


def pending_rows(conn: sqlite3.Connection, limit: int) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return list(
        conn.execute(
            "SELECT id, msg_id, received_at_ms, topic, payload FROM outbox WHERE sent = 0 ORDER BY id LIMIT ?",
            (limit,),
        )
    )


def mark_sent(conn: sqlite3.Connection, ids: list[int]) -> None:
    if not ids:
        return
    conn.executemany("UPDATE outbox SET sent = 1 WHERE id = ?", [(row_id,) for row_id in ids])


def purge_old(conn: sqlite3.Connection) -> None:
    cutoff = int(time.time() * 1000) - KEEP_DAYS * 24 * 60 * 60 * 1000
    conn.execute("DELETE FROM outbox WHERE sent = 1 AND received_at_ms < ?", (cutoff,))


def post_batch(messages: list[dict]) -> None:
    if not INGEST_URL:
        raise RuntimeError("INGEST_URL is not set")
    body = json.dumps({"messages": messages}).encode("utf-8")
    request = urllib.request.Request(
        INGEST_URL,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-api-key": INGEST_TOKEN,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.status >= 300:
                raise RuntimeError(f"ingest HTTP {response.status}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"ingest HTTP {exc.code}: {detail}") from exc


def flush_once(conn: sqlite3.Connection) -> int:
    rows = pending_rows(conn, FLUSH_BATCH)
    if not rows:
        return 0
    messages = []
    ids = []
    for row in rows:
        payload = row["payload"]
        try:
            payload_obj = json.loads(payload)
        except json.JSONDecodeError:
            payload_obj = payload
        messages.append(
            {
                "id": row["msg_id"],
                "topic": row["topic"],
                "payload": payload_obj,
                "received_at_ms": row["received_at_ms"],
            }
        )
        ids.append(row["id"])
    post_batch(messages)
    mark_sent(conn, ids)
    purge_old(conn)
    return len(ids)


def writer_loop(stop: threading.Event) -> None:
    conn = connect_db()
    last_flush = 0.0
    while not stop.is_set():
        try:
            topic, payload, received_at_ms = INCOMING.get(timeout=0.5)
            persist(conn, topic, payload, received_at_ms)
        except queue.Empty:
            pass
        except Exception:
            traceback.print_exc()
        now = time.time()
        if now - last_flush >= FLUSH_SECONDS or INCOMING.empty():
            try:
                sent = flush_once(conn)
                if sent:
                    print(f"[mqtt-forwarder] flushed {sent} messages", flush=True)
            except Exception as exc:
                print(f"[mqtt-forwarder] flush failed: {exc}", flush=True)
            last_flush = now


def on_connect(client, _userdata, _flags, rc):
    if rc != 0:
        print(f"[mqtt-forwarder] connect failed rc={rc}", flush=True)
        return
    print(f"[mqtt-forwarder] connected, subscribe {MQTT_TOPIC}", flush=True)
    client.subscribe(MQTT_TOPIC, qos=0)


def on_message(_client, _userdata, msg):
    received_at_ms = int(time.time() * 1000)
    payload = decode_payload(msg.payload)
    try:
        INCOMING.put_nowait((msg.topic, payload, received_at_ms))
    except queue.Full:
        print("[mqtt-forwarder] drop: local queue full", flush=True)


def on_disconnect(_client, _userdata, rc):
    print(f"[mqtt-forwarder] disconnected rc={rc}", flush=True)


def main() -> None:
    import paho.mqtt.client as mqtt

    if not MQTT_USER or not MQTT_PASSWORD:
        raise SystemExit("MQTT_USER and MQTT_PASSWORD are required")
    if not INGEST_URL or not INGEST_TOKEN:
        raise SystemExit("INGEST_URL and INGEST_TOKEN are required")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    stop = threading.Event()
    writer = threading.Thread(target=writer_loop, args=(stop,), daemon=True)
    writer.start()
    client = mqtt.Client(client_id=MQTT_CLIENT_ID, clean_session=True)
    client.username_pw_set(MQTT_USER, MQTT_PASSWORD)
    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect
    client.reconnect_delay_set(min_delay=1, max_delay=60)
    print(f"[mqtt-forwarder] connecting {MQTT_HOST}:{MQTT_PORT}", flush=True)
    while True:
        try:
            client.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
            client.loop_forever()
        except Exception as exc:
            print(f"[mqtt-forwarder] mqtt loop error: {exc}", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
