#!/usr/bin/env python3
"""Single-viewer claim API for office supervised demos (Vite proxies /api/viewer-slot)."""

from __future__ import annotations

import json
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

TTL_SEC = 90
_state_lock = threading.Lock()
_state: dict[str, Any] = {"holder_id": None, "last_heartbeat": None}


def _log(message: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"{ts} {message}", flush=True)


def _expired() -> bool:
    holder = _state["holder_id"]
    last = _state["last_heartbeat"]
    if not holder:
        return False
    if last is None:
        return True
    return (time.time() - last) > TTL_SEC


def _clear(reason: str = "") -> None:
    holder = _state["holder_id"]
    if holder:
        msg = f"Viewer slot released (was {holder})"
        if reason:
            msg = f"{msg} - {reason}"
        _log(msg)
    _state["holder_id"] = None
    _state["last_heartbeat"] = None


def _read_json(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length") or 0)
    if length <= 0:
        return {}
    raw = handler.rfile.read(length)
    if not raw:
        return {}
    try:
        parsed = json.loads(raw.decode("utf-8"))
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _write_json(handler: BaseHTTPRequestHandler, status: int, body: dict[str, Any]) -> None:
    payload = json.dumps(body, separators=(",", ":")).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(payload)))
    handler.end_headers()
    handler.wfile.write(payload)


class ViewerSlotHandler(BaseHTTPRequestHandler):
    server_version = "GoteverseViewerSlot/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path not in ("/viewer-slot", "/"):
            _write_json(self, 404, {"ok": False, "error": "not_found"})
            return
        with _state_lock:
            if _expired():
                _clear("heartbeat TTL expired before GET")
            occupied = bool(_state["holder_id"])
            _write_json(
                self,
                200,
                {
                    "occupied": occupied,
                    "holderId": _state["holder_id"] if occupied else None,
                },
            )

    def do_POST(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"
        body = _read_json(self)
        client_id = body.get("clientId")
        if isinstance(client_id, str):
            client_id = client_id.strip() or None
        else:
            client_id = None

        with _state_lock:
            if _expired():
                _clear("heartbeat TTL expired before POST")

            if path == "/viewer-slot/claim":
                if not client_id:
                    _write_json(self, 400, {"ok": False, "error": "missing_client_id"})
                    return
                holder = _state["holder_id"]
                if holder and holder != client_id:
                    _log(f"Viewer slot claim denied (held by {holder}, asked by {client_id})")
                    _write_json(
                        self,
                        409,
                        {
                            "ok": False,
                            "error": "user_already_assigned",
                            "message": "A user is already assigned to this stream",
                        },
                    )
                    return
                if not holder:
                    _log(f"Viewer slot claimed by {client_id}")
                _state["holder_id"] = client_id
                _state["last_heartbeat"] = time.time()
                _write_json(
                    self,
                    200,
                    {"ok": True, "clientId": client_id, "occupied": True},
                )
                return

            if path == "/viewer-slot/heartbeat":
                if not client_id or client_id != _state["holder_id"]:
                    _write_json(self, 409, {"ok": False, "error": "not_holder"})
                    return
                _state["last_heartbeat"] = time.time()
                _write_json(self, 200, {"ok": True})
                return

            if path == "/viewer-slot/release":
                if client_id and client_id == _state["holder_id"]:
                    _clear("client release")
                _write_json(self, 200, {"ok": True})
                return

            if path == "/viewer-slot/force-clear":
                _clear(body.get("reason") or "supervisor force-clear")
                _write_json(self, 200, {"ok": True})
                return

            _write_json(self, 404, {"ok": False, "error": "not_found"})


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        print("Usage: viewer-slot-server.py <port>", file=sys.stderr)
        return 2
    port = int(sys.argv[1])
    server = ThreadingHTTPServer(("127.0.0.1", port), ViewerSlotHandler)
    _log(f"Viewer slot API listening on http://127.0.0.1:{port}/viewer-slot (TTL {TTL_SEC}s)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
