from __future__ import annotations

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

    def get_session(self, avatar_id: str) -> Optional[str]:
        """Return the stored session ID for *avatar_id*, or ``None``."""
        return self._avatar_to_session.get(avatar_id)

    def set_session(self, avatar_id: str, session_id: str) -> None:
        """Store an API-assigned *session_id* for *avatar_id*."""
        old = self._avatar_to_session.get(avatar_id)
        if old:
            self._session_to_avatar.pop(old, None)
        self._avatar_to_session[avatar_id] = session_id
        self._session_to_avatar[session_id] = avatar_id

    def reset_session(self, avatar_id: str) -> None:
        """Discard the current session for *avatar_id*."""
        old = self._avatar_to_session.pop(avatar_id, None)
        if old:
            self._session_to_avatar.pop(old, None)

    def get_avatar_id_for_session(self, session_id: str) -> Optional[str]:
        """Reverse lookup: session -> avatar."""
        return self._session_to_avatar.get(session_id)
