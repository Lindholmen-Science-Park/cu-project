# SPDX-FileCopyrightText: Copyright (c) 2024 NVIDIA CORPORATION & AFFILIATES.
# SPDX-License-Identifier: LicenseRef-NvidiaProprietary
#
# Very small local HTTP + SSE bridge to replace legacy message bus forwarding.
#
# Endpoints:
# - GET  /bridge/events     -> Server-Sent Events stream of {event_type, payload}
# - POST /bridge/emit       -> Emit an event into Kit (Events 2.0) and echo 200
#

from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, List, Optional
from collections import deque
from threading import Lock

import carb
import carb.eventdispatcher

from omni.services.core.routers import ServiceAPIRouter
from pydantic import BaseModel
from starlette.responses import StreamingResponse


router = ServiceAPIRouter(tags=["http-bridge"])

# Each subscriber gets its own async queue. We push JSON-serializable dicts.
_subscribers: List[asyncio.Queue[Dict[str, Any]]] = []
# Event loop handling: capture the loop from the first SSE connection
_bridge_loop: Optional[asyncio.AbstractEventLoop] = None

# Inbound event queue (HTTP thread) → drained on Kit main update thread
_pending_events: deque[Dict[str, Any]] = deque()
_pending_lock: Lock = Lock()
_update_subscription = None


async def _add_subscriber() -> asyncio.Queue[Dict[str, Any]]:
    q: asyncio.Queue[Dict[str, Any]] = asyncio.Queue()
    _subscribers.append(q)
    return q


async def _remove_subscriber(q: asyncio.Queue[Dict[str, Any]]) -> None:
    try:
        _subscribers.remove(q)
    except ValueError:
        pass


def _safe_json_dumps(obj: Any) -> str:
    try:
        return json.dumps(obj, ensure_ascii=False)
    except Exception:
        # Fallback: best-effort string
        return json.dumps({"event_type": "bridge.error", "payload": {"detail": "serialization-failed"}})


async def _sse_event_generator(q: asyncio.Queue[Dict[str, Any]]):
    # Initial comment to establish stream
    yield ": connected\n\n"
    try:
        while True:
            data = await q.get()
            # SSE format: "data: <json>\n\n"
            yield f"data: {_safe_json_dumps(data)}\n\n"
    except asyncio.CancelledError:
        # Client disconnected
        pass
    finally:
        # Ensure we remove subscriber on disconnect
        try:
            await _remove_subscriber(q)
        except Exception:
            pass


class EmitModel(BaseModel):
    event_type: str
    payload: Optional[Dict[str, Any]] = None


@router.get("/bridge/events")
async def sse_events():
    """
    Subscribe to server-sent events. Each event is a JSON object:
      { "event_type": "<name>", "payload": { ... } }
    """
    q = await _add_subscriber()
    # Capture the running loop for thread-safe broadcasting
    global _bridge_loop
    try:
        _bridge_loop = asyncio.get_running_loop()
    except RuntimeError:
        _bridge_loop = None
    headers = {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",  # disable proxy buffering (nginx)
    }
    return StreamingResponse(_sse_event_generator(q), media_type="text/event-stream", headers=headers, background=None)


@router.post("/bridge/emit")
async def emit_event(body: EmitModel):
    """
    Queue an event for dispatch into Kit's main thread (Events 2.0).
    """
    payload = body.payload or {}
    with _pending_lock:
        _pending_events.append({"event_type": body.event_type, "payload": payload})
    return {"status": "ok"}


def broadcast_event(event_type: str, payload: Optional[Dict[str, Any]] = None) -> None:
    """
    Broadcast an event to all SSE subscribers.
    Non-async API: safe to call from existing services.
    """
    message = {"event_type": event_type, "payload": payload or {}}
    global _bridge_loop

    # Define a coroutine that runs in the HTTP server event loop
    async def _push() -> None:
        # Put on each queue using await for thread-safety
        for q in list(_subscribers):
            try:
                await q.put(message)
            except Exception:
                # Drop slow/broken subscriber
                try:
                    await _remove_subscriber(q)
                except Exception:
                    pass

    # Schedule on the captured loop; if unavailable, drop silently
    try:
        if _bridge_loop and _bridge_loop.is_running():
            asyncio.run_coroutine_threadsafe(_push(), _bridge_loop)
    except Exception:
        # If we cannot schedule, we drop the event to avoid blocking Kit threads
        pass


def install_dispatch_pump() -> None:
    """
    Install a per-update pump on Kit's main thread to drain queued HTTP events
    and dispatch them via Events 2.0. Safe/no-op if called multiple times.
    """
    global _update_subscription
    if _update_subscription is not None:
        return
    try:
        import omni.kit.app as _kit_app
        app = _kit_app.get_app()
        ed = carb.eventdispatcher.get_eventdispatcher()

        def _on_update(_evt):
            # Drain all pending events this frame
            local_batch: List[Dict[str, Any]] = []
            with _pending_lock:
                while _pending_events:
                    local_batch.append(_pending_events.popleft())
            for msg in local_batch:
                try:
                    # Ensure event type exists
                    try:
                        _kit_app.register_event_alias(carb.events.type_from_string(msg["event_type"]), msg["event_type"])
                    except Exception:
                        pass
                    ed.dispatch_event(msg["event_type"], msg.get("payload") or {})
                except Exception:
                    pass

        _update_subscription = app.get_update_event_stream().create_subscription_to_pop(
            _on_update, name="http_bridge/dispatch_pump"
        )
    except Exception:
        _update_subscription = None


