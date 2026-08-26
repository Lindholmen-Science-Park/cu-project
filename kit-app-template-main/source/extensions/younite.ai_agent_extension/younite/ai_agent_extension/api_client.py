from __future__ import annotations

import base64
import json
import os
import ssl
import urllib.error
import urllib.request
from typing import Any, Optional

from .models import AgentResponse


class APIError(Exception):
    """Raised when the agent API call fails."""

    def __init__(self, message: str, error_type: str, cause: Optional[Exception] = None):
        super().__init__(message)
        self.error_type = error_type
        self.cause = cause


_DEFAULT_API_URL = (
    "https://accesscity.goteborg.se/api/chat"
)

_AI_AGENT_ENV_KEYS = (
    "AI_AGENT_API_URL",
    "AI_AGENT_USERNAME",
    "AI_AGENT_PASSWORD",
    "AI_AGENT_BASIC_AUTH",
    "AI_AGENT_TIMEOUT",
    "AI_AGENT_SSL_VERIFY",
    "AI_AGENT_CA_BUNDLE",
    "AI_AGENT_LANGUAGE",
    "AI_AGENT_DISCONNECT_GRACE",
)


def _find_repo_dotenv() -> Optional[str]:
    """Locate repo-root ``.env`` (sibling of ``kit-app-template-main``)."""
    current = os.path.dirname(os.path.abspath(__file__))
    for _ in range(10):
        if os.path.isdir(os.path.join(current, "kit-app-template-main")):
            candidate = os.path.join(current, ".env")
            if os.path.isfile(candidate):
                return candidate
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return None


def _load_ai_agent_dotenv() -> None:
    """Merge repo-root ``.env`` into ``os.environ`` for AI agent keys.

    ``kit.exe`` often does not forward cmd-set secrets to embedded Python, and
    Windows batch delayed expansion strips trailing ``!`` from passwords.
    """
    env_path = _find_repo_dotenv()
    if not env_path:
        return
    try:
        with open(env_path, encoding="utf-8-sig") as handle:
            for raw in handle:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key not in _AI_AGENT_ENV_KEYS or not val:
                    continue
                os.environ[key] = val
    except OSError as exc:
        print(f"[ai_agent] WARNING: could not read {env_path}: {exc}")


def _resolve_basic_auth(username: str, password: str) -> tuple[str, str]:
    """Return username/password, optionally from ``AI_AGENT_BASIC_AUTH`` base64."""
    token = os.getenv("AI_AGENT_BASIC_AUTH", "").strip()
    if token:
        try:
            decoded = base64.b64decode(token).decode("utf-8")
            user, sep, pwd = decoded.partition(":")
            if sep:
                return user, pwd
        except Exception as exc:
            print(f"[ai_agent] invalid AI_AGENT_BASIC_AUTH: {exc}")
    return username, password


def _ssl_verify_enabled() -> bool:
    raw = os.getenv("AI_AGENT_SSL_VERIFY", "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _ssl_context() -> ssl.SSLContext:
    """Kit embedded Python on Windows often lacks a CA bundle (CERTIFICATE_VERIFY_FAILED)."""
    if not _ssl_verify_enabled():
        print("[ai_agent] SSL verification disabled (AI_AGENT_SSL_VERIFY)")
        return ssl._create_unverified_context()

    ctx = ssl.create_default_context()

    bundle = os.getenv("AI_AGENT_CA_BUNDLE", "").strip()
    if bundle and os.path.isfile(bundle):
        try:
            ctx.load_verify_locations(bundle)
            return ctx
        except Exception as exc:
            print(f"[ai_agent] could not load AI_AGENT_CA_BUNDLE: {exc}")

    try:
        import certifi

        ctx.load_verify_locations(certifi.where())
        return ctx
    except ImportError:
        pass
    except Exception as exc:
        print(f"[ai_agent] certifi load failed: {exc}")

    here = os.path.dirname(os.path.abspath(__file__))
    bundled = os.path.normpath(
        os.path.join(here, "..", "..", "..", "cesium.omniverse", "certs", "cacert.pem")
    )
    if os.path.isfile(bundled):
        try:
            ctx.load_verify_locations(bundled)
            print(f"[ai_agent] using bundled CA: {bundled}")
            return ctx
        except Exception as exc:
            print(f"[ai_agent] bundled CA load failed: {exc}")

    return ctx


def _parse_api_response(raw: str) -> dict[str, Any]:
    """Parse JSON or SSE (accesscity.goteborg.se /chat) into an AgentResponse dict."""
    stripped = raw.strip()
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


class APIClient:
    """HTTP client for the external AI agent API.

    Configuration via environment variables:

    * ``AI_AGENT_API_URL``  — chat endpoint (``POST /chat`` on the agent base URL)
    * ``AI_AGENT_USERNAME`` — optional HTTP Basic Auth username
    * ``AI_AGENT_PASSWORD`` — optional HTTP Basic Auth password
    * ``AI_AGENT_TIMEOUT``  — request timeout in seconds (default 30)
    * ``AI_AGENT_SSL_VERIFY`` — set ``0`` to skip TLS verify (dev only)
    * ``AI_AGENT_CA_BUNDLE``  — optional PEM CA bundle path

    Language is passed per-request by :class:`AgentService` (not stored
    here) so it can be changed at runtime.

    Only ``AI_AGENT_API_URL`` is required; the hosted agent does not use auth.
    """

    def __init__(self):
        _load_ai_agent_dotenv()
        self._api_url: str = os.getenv("AI_AGENT_API_URL", _DEFAULT_API_URL).strip()
        self._username, self._password = _resolve_basic_auth(
            os.getenv("AI_AGENT_USERNAME", "").strip(),
            os.getenv("AI_AGENT_PASSWORD", "").strip(),
        )
        self._timeout: int = int(os.getenv("AI_AGENT_TIMEOUT", "30"))
        self._configured = bool(self._api_url)
        self._use_basic_auth = bool(self._username and self._password)

        if not self._configured:
            print("[ai_agent] Missing AI_AGENT_API_URL — AI agent is OFFLINE")
        elif self._use_basic_auth:
            print(
                f"[ai_agent] API client targeting {self._api_url} "
                f"(Basic Auth user={self._username}, pass_len={len(self._password)})"
            )
        else:
            print(f"[ai_agent] API client targeting {self._api_url} (no credentials)")

    @property
    def is_configured(self) -> bool:
        return self._configured

    def send_message(
        self,
        text: str,
        session_id: str,
        avatar_id: str,
        language: str = "en",
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
    ) -> AgentResponse:
        """Send a user message and return the parsed ``AgentResponse``.

        ``session_id`` is required. UI language is sent as ``app_language``
        (``"en"`` / ``"sv"``).

        Raises ``APIError`` on any failure so the caller can emit a
        user-friendly error event.
        """
        if not self._configured:
            raise APIError(
                "I'm currently offline. Please try again later.",
                error_type="offline",
            )
        return self._call_api(text, session_id, avatar_id, language, latitude, longitude)

    def close_session(self, session_id: str) -> None:
        """Tell the API to close a session. Best-effort, errors are swallowed."""
        if not self._configured or not session_id:
            return
        payload = {"action": "close_session", "session_id": session_id}
        body = json.dumps(payload).encode("utf-8")
        headers = self._build_headers()
        req = urllib.request.Request(self._api_url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self._timeout, context=_ssl_context()) as _:
                pass
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _build_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self._use_basic_auth:
            credentials = f"{self._username}:{self._password}"
            encoded = base64.b64encode(credentials.encode("utf-8")).decode("ascii")
            headers["Authorization"] = f"Basic {encoded}"
        return headers

    def _call_api(
        self,
        text: str,
        session_id: str,
        avatar_id: str,
        language: str,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
    ) -> AgentResponse:
        payload: dict = {
            "prompt": text,
            "session_id": session_id,
            "app_language": language,
        }
        if latitude is not None and longitude is not None:
            payload["latitude"] = latitude
            payload["longitude"] = longitude
        body = json.dumps(payload).encode("utf-8")

        print(f"[ai_agent] POST {self._api_url}")
        print(f"[ai_agent] Sending: {json.dumps(payload)}")

        headers = self._build_headers()

        req = urllib.request.Request(
            self._api_url,
            data=body,
            headers=headers,
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self._timeout, context=_ssl_context()) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
                print(f"[ai_agent] Response {resp.status}: {raw[:500]}")
        except urllib.error.HTTPError as exc:
            status = exc.code
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="ignore")[:500]
            except Exception:
                pass
            print(f"[ai_agent] HTTP {status}: {detail}")
            raise APIError(
                "Something went wrong on my end. Please try again later.",
                error_type="http_error",
                cause=exc,
            )
        except urllib.error.URLError as exc:
            print(f"[ai_agent] URLError: {exc.reason}")
            raise APIError(
                "I'm having trouble connecting right now. Please try again in a moment.",
                error_type="connection_error",
                cause=exc,
            )
        except TimeoutError as exc:
            print(f"[ai_agent] Timeout after {self._timeout}s")
            raise APIError(
                "The response is taking too long. Please try again.",
                error_type="timeout",
                cause=exc,
            )
        except OSError as exc:
            print(f"[ai_agent] OSError: {exc}")
            raise APIError(
                "I'm having trouble connecting right now. Please try again in a moment.",
                error_type="connection_error",
                cause=exc,
            )

        try:
            data = _parse_api_response(raw)
        except (json.JSONDecodeError, ValueError) as exc:
            raise APIError(
                "I received an unexpected response. Please try again.",
                error_type="parse_error",
                cause=exc,
            )

        try:
            return AgentResponse.from_dict(data)
        except Exception as exc:
            print(f"[ai_agent] Response parse failed: {exc}")
            raise APIError(
                "I received an unexpected response. Please try again.",
                error_type="parse_error",
                cause=exc,
            )
