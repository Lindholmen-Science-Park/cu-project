from __future__ import annotations

import uuid
from typing import Dict, Optional


class SessionManager:
    """Tracks per-avatar session IDs.

    The external API owns conversation history — this manager simply maps
    each ``avatar_id`` to a stable ``session_id`` so Kit can route
    messages to the correct conversation on the API side.
    """

    def __init__(self):
        self._avatar_to_session: Dict[str, str] = {}
        self._session_to_avatar: Dict[str, str] = {}

    def get_or_create_session(self, avatar_id: str) -> str:
        """Return the session ID for *avatar_id*, creating one if needed."""
        existing = self._avatar_to_session.get(avatar_id)
        if existing:
            return existing
        session_id = f"sess_{uuid.uuid4().hex[:12]}"
        self._avatar_to_session[avatar_id] = session_id
        self._session_to_avatar[session_id] = avatar_id
        print(f"[ai_agent] New session {session_id} for avatar '{avatar_id}'")
        return session_id

    def reset_session(self, avatar_id: str) -> str:
        """Discard the current session for *avatar_id* and create a fresh one."""
        old = self._avatar_to_session.pop(avatar_id, None)
        if old:
            self._session_to_avatar.pop(old, None)
        return self.get_or_create_session(avatar_id)

    def get_avatar_id_for_session(self, session_id: str) -> Optional[str]:
        """Reverse lookup: session -> avatar."""
        return self._session_to_avatar.get(session_id)
