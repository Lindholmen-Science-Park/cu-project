"""Anonymous WordPress/CU chat proxy.

Browser clients never see AI_AGENT_USERNAME / AI_AGENT_PASSWORD. The Lambda
forwards a stripped {prompt, session_id, app_language} body (plus optional
latitude / longitude, same fields Kit sends) to the city agent and returns a
CU-shaped payload.
"""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
import uuid
import math
from typing import Any, Optional

MAX_PROMPT_CHARS = 2000
ALLOWED_LANGS = {"en", "sv"}
USER_ERRORS = {
    "offline": "I'm currently offline. Please try again later.",
    "http_error": "Something went wrong on my end. Please try again later.",
    "connection_error": "I'm having trouble connecting right now. Please try again in a moment.",
    "timeout": "The response is taking too long. Please try again.",
    "parse_error": "I received an unexpected response. Please try again.",
}


def proxy_chat(body: dict) -> tuple[int, dict]:
    api_url = os.environ.get("AI_AGENT_API_URL", "").strip()
    if not api_url:
        return 503, _error("offline")

    prompt = body.get("prompt") if "prompt" in body else body.get("text")
    if not isinstance(prompt, str):
        raise ValueError("invalid prompt")
    prompt = prompt.strip()
    if not prompt:
        raise ValueError("prompt is required")
    if len(prompt) > MAX_PROMPT_CHARS:
        raise ValueError("prompt too long")

    language = str(body.get("app_language") or body.get("language") or "en").strip().lower()
    if language not in ALLOWED_LANGS:
        language = "en"

    session_id = str(body.get("session_id") or body.get("sessionId") or "").strip()
    if not session_id:
        session_id = str(uuid.uuid4())

    timeout = int(os.environ.get("AI_AGENT_TIMEOUT", "28"))
    payload = {
        "prompt": prompt,
        "session_id": session_id,
        "app_language": language,
    }
    latitude = _optional_coord(body.get("latitude"))
    longitude = _optional_coord(body.get("longitude"))
    if latitude is not None and longitude is not None:
        payload["latitude"] = latitude
        payload["longitude"] = longitude
    print(f"[chat] POST chars={len(prompt)} lang={language} session={session_id[:8]}")

    try:
        raw = _post_json(api_url, payload, timeout)
        data = _parse_api_response(raw)
    except urllib.error.HTTPError as exc:
        print(f"[chat] HTTP {exc.code}")
        return 502, _error("http_error", session_id)
    except urllib.error.URLError as exc:
        print(f"[chat] URLError: {exc.reason}")
        return 502, _error("connection_error", session_id)
    except TimeoutError:
        print(f"[chat] Timeout after {timeout}s")
        return 504, _error("timeout", session_id)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"[chat] parse/connect failed: {exc}")
        return 502, _error("parse_error", session_id)

    text = str(data.get("response_text") or "").strip()
    if not text:
        return 502, _error("parse_error", session_id)

    reply_lang = str(data.get("response_language") or language).strip() or language
    proposed = data.get("proposed_action")
    if proposed is not None:
        proposed = str(proposed).strip() or None
    action_payload = data.get("action_payload")
    if action_payload is not None and not isinstance(action_payload, dict):
        action_payload = None

    result = {
        "text": text,
        "sessionId": str(data.get("session_id") or session_id),
        "language": reply_lang,
    }
    if proposed:
        result["proposedAction"] = proposed
    if action_payload:
        result["actionPayload"] = action_payload
    return 200, result


def _optional_coord(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return round(number, 6)


def _error(error_type: str, session_id: str = "") -> dict:
    payload = {
        "text": USER_ERRORS.get(error_type, USER_ERRORS["http_error"]),
        "errorType": error_type,
    }
    if session_id:
        payload["sessionId"] = session_id
    return payload


def _build_headers() -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    username = os.environ.get("AI_AGENT_USERNAME", "").strip()
    password = os.environ.get("AI_AGENT_PASSWORD", "").strip()
    if username and password:
        token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"
    return headers


def _post_json(url: str, payload: dict, timeout: int) -> str:
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=_build_headers(), method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _parse_api_response(raw: str) -> dict[str, Any]:
    """Parse JSON or SSE (accesscity.goteborg.se /chat) into an AgentResponse dict."""
    stripped = (raw or "").strip()
    if not stripped:
        raise ValueError("empty response body")

    if stripped.startswith("{"):
        data = json.loads(stripped)
        if not isinstance(data, dict):
            raise ValueError("response JSON is not an object")
        return data

    final_payload: Optional[dict[str, Any]] = None
    text_parts: list[str] = []

    for line in stripped.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        payload_str = line[5:].strip()
        if not payload_str or payload_str == "[DONE]":
            continue
        try:
            event = json.loads(payload_str)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue

        event_type = event.get("type")
        if event_type == "data-meta":
            meta = event.get("data")
            if isinstance(meta, dict) and meta.get("type") == "final_payload":
                payload = meta.get("payload")
                if isinstance(payload, dict):
                    final_payload = payload
        elif event_type == "text-delta":
            delta = event.get("delta")
            if isinstance(delta, str):
                text_parts.append(delta)

    if final_payload is not None:
        return final_payload
    if text_parts:
        return {"response_text": "".join(text_parts)}
    raise ValueError("no parseable payload in SSE stream")
