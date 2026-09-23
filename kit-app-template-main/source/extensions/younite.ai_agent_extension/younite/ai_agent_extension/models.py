from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Location:
    name: str
    address: Optional[str] = None
    lng_lat: Optional[Dict[str, Any]] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Optional["Location"]:
        if not data:
            return None
        return cls(
            name=str(data.get("name", "")),
            address=data.get("address"),
            lng_lat=data.get("lng_lat"),
        )


@dataclass
class ResultItem:
    id: str
    title: str
    link: str
    image_url_thumbnail: Optional[str] = None
    image_url_large: Optional[str] = None
    location: Optional[Location] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ResultItem":
        return cls(
            id=str(data.get("id", "")),
            title=str(data.get("title", "")),
            link=str(data.get("link", "")),
            image_url_thumbnail=data.get("image_url_thumbnail"),
            image_url_large=data.get("image_url_large"),
            location=Location.from_dict(data.get("location") or {}),
        )

    def to_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {"id": self.id, "title": self.title, "link": self.link}
        if self.image_url_thumbnail:
            d["imageUrlThumbnail"] = self.image_url_thumbnail
        if self.image_url_large:
            d["imageUrlLarge"] = self.image_url_large
        if self.location:
            d["location"] = {
                "name": self.location.name,
                "address": self.location.address,
                "lngLat": self.location.lng_lat,
            }
        return d


_MAX_CHAT_ACTIONS = 17
_KNOWN_CHAT_ACTIONS = frozenset({
    "propose_setting_change",
    "show_setting_control",
    "propose_find",
})


def parse_chat_actions(raw: Any, *, upstream_failure: bool) -> Optional[List[Dict[str, Any]]]:
    """Keep Saga ``actions`` entries. ``None`` means the field was absent.

    A failed turn (``meta.response_limit_mode == upstream_failure``) has no
    actions. Unknown action names are dropped. Payload keys are kept so a
    later optional field does not require a client change.
    """
    if upstream_failure:
        return []
    if raw is None:
        return None
    if not isinstance(raw, list):
        return []
    actions: List[Dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        action = str(item.get("action") or "").strip()
        payload = item.get("payload")
        if action not in _KNOWN_CHAT_ACTIONS or not isinstance(payload, dict):
            continue
        actions.append({"action": action, "payload": dict(payload)})
        if len(actions) >= _MAX_CHAT_ACTIONS:
            break
    return actions


@dataclass
class ResponseMeta:
    confidence: float = 0.0
    retrieval_source: str = ""
    tokens_used: Optional[int] = None
    latency_ms: Optional[int] = None
    response_limit_mode: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Optional["ResponseMeta"]:
        if not data:
            return None
        conf = data.get("confidence")
        mode = data.get("response_limit_mode")
        if mode is not None:
            mode = str(mode).strip() or None
        return cls(
            confidence=float(conf) if conf is not None else 0.0,
            retrieval_source=str(data.get("retrieval_source") or ""),
            tokens_used=data.get("tokens_used"),
            latency_ms=data.get("latency_ms"),
            response_limit_mode=mode,
        )

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "confidence": self.confidence,
            "retrievalSource": self.retrieval_source,
            "tokensUsed": self.tokens_used,
            "latencyMs": self.latency_ms,
        }
        if self.response_limit_mode:
            payload["responseLimitMode"] = self.response_limit_mode
        return payload


@dataclass
class AgentResponse:
    response_text: str
    results: List[ResultItem] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    meta: Optional[ResponseMeta] = None
    session_id: Optional[str] = None
    session_new: bool = False
    proposed_action: Optional[str] = None
    action_payload: Optional[Dict[str, Any]] = None
    actions: Optional[List[Dict[str, Any]]] = None
    response_language: Optional[str] = None
    language: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AgentResponse":
        results_raw = data.get("results") or []
        errors_raw = data.get("errors") or []
        action_payload = data.get("action_payload")
        if action_payload is not None and not isinstance(action_payload, dict):
            action_payload = None
        proposed_action = data.get("proposed_action")
        if proposed_action is not None:
            proposed_action = str(proposed_action).strip() or None
        meta_raw = data.get("meta") if isinstance(data.get("meta"), dict) else {}
        upstream_failure = meta_raw.get("response_limit_mode") == "upstream_failure"
        actions = parse_chat_actions(data.get("actions"), upstream_failure=upstream_failure) if "actions" in data or upstream_failure else None
        if upstream_failure:
            actions = []
        response_language = data.get("response_language")
        if response_language is not None:
            response_language = str(response_language).strip() or None
        request_language = data.get("app_language")
        if request_language is None:
            request_language = data.get("language")
        if request_language is not None:
            request_language = str(request_language).strip() or None
        return cls(
            response_text=str(data.get("response_text", "")),
            results=[ResultItem.from_dict(r) for r in results_raw if isinstance(r, dict)],
            errors=[str(e) for e in errors_raw],
            meta=ResponseMeta.from_dict(data.get("meta") or {}),
            session_id=data.get("session_id"),
            session_new=bool(data.get("session_new", False)),
            proposed_action=proposed_action,
            action_payload=action_payload,
            actions=actions,
            response_language=response_language,
            language=request_language,
        )

    @classmethod
    def from_json(cls, raw: str) -> "AgentResponse":
        return cls.from_dict(json.loads(raw))

    def to_event_payload(
        self,
        avatar_id: str,
        session_id: str,
        language: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Build the payload dict for an ai.agent.response event.

        ``language`` on the outbound event is the spoken/reply language for
        TTS: prefer the API's ``response_language``, else the request language
        we passed in. ``proposedAction`` / ``actionPayload`` are forwarded
        when the API asks the frontend to render an interactive follow-up
        (e.g. in-chat language picker).
        """
        payload: Dict[str, Any] = {
            "avatarId": avatar_id,
            "sessionId": session_id,
            "text": self.response_text,
            "results": [r.to_dict() for r in self.results],
        }
        reply_lang = self.response_language or language
        if reply_lang:
            payload["language"] = reply_lang
        if self.actions is not None:
            payload["actions"] = self.actions
        elif self.proposed_action:
            payload["proposedAction"] = self.proposed_action
            if self.action_payload:
                payload["actionPayload"] = self.action_payload
        if self.meta:
            payload["meta"] = self.meta.to_dict()
        return payload
