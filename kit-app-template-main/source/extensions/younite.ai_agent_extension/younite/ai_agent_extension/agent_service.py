from __future__ import annotations

import threading
from typing import Any, Dict

import carb
import carb.eventdispatcher

from .api_client import APIClient, APIError
from .models import AgentResponse
from .session_manager import SessionManager


class AgentService:
    """Orchestrates the avatar-chat request lifecycle.

    1. Emit ``ai.agent.typing``
    2. Call the external API on a background thread
    3. On success  -> ``ai.agent.response`` + ``ai.agent.done``
       On failure  -> ``ai.agent.error``   + ``ai.agent.done``
    """

    def __init__(self):
        self._ed = carb.eventdispatcher.get_eventdispatcher()
        self._api = APIClient()
        self._sessions = SessionManager()

        status = "ONLINE" if self._api.is_configured else "OFFLINE (missing credentials)"
        print(f"[ai_agent] AgentService ready — {status}")

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def process_request(self, text: str, avatar_id: str) -> None:
        """Handle an inbound chat message — called from the extension."""
        text = (text or "").strip()
        if not text:
            return

        session_id = self._sessions.get_or_create_session(avatar_id)
        print(f"[ai_agent] Request from '{avatar_id}' (session {session_id}): {text[:80]}")

        self._emit("ai.agent.typing", {
            "avatarId": avatar_id,
            "sessionId": session_id,
        })

        thread = threading.Thread(
            target=self._background_call,
            args=(text, session_id, avatar_id),
            daemon=True,
        )
        thread.start()

    # ------------------------------------------------------------------
    # Background work
    # ------------------------------------------------------------------

    def _background_call(self, text: str, session_id: str, avatar_id: str) -> None:
        try:
            response: AgentResponse = self._api.send_message(text, session_id, avatar_id)
            payload = response.to_event_payload(avatar_id, session_id)
            print(f"[ai_agent] Response for '{avatar_id}': {response.response_text[:120]}")
            self._emit("ai.agent.response", payload)

        except APIError as exc:
            print(f"[ai_agent] API error ({exc.error_type}): {exc}")
            self._emit("ai.agent.error", {
                "avatarId": avatar_id,
                "sessionId": session_id,
                "text": str(exc),
                "errorType": exc.error_type,
            })

        except Exception as exc:
            print(f"[ai_agent] Unexpected error: {exc}")
            self._emit("ai.agent.error", {
                "avatarId": avatar_id,
                "sessionId": session_id,
                "text": "Something unexpected happened. Please try again.",
                "errorType": "unknown",
            })

        finally:
            self._emit("ai.agent.done", {
                "avatarId": avatar_id,
                "sessionId": session_id,
            })

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _emit(self, event_name: str, payload: Dict[str, Any]) -> None:
        try:
            import omni.kit.app as _kit_app
            _kit_app.register_event_alias(
                carb.events.type_from_string(event_name), event_name,
            )
        except Exception:
            pass
        try:
            self._ed.dispatch_event(event_name, payload)
        except Exception as exc:
            print(f"[ai_agent] emit failed for {event_name}: {exc}")
