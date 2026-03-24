import omni.ext


class AiAgentExtension(omni.ext.IExt):
    """Thin extension entry-point for the AI agent chat service.

    Subscribes to ``ai.agent.request`` (Events 2.0) and delegates to
    :class:`AgentService`.
    """

    def on_startup(self, ext_id: str):
        self._ext_id = ext_id
        self._subs = []
        self._svc = None

        try:
            import carb
            import carb.eventdispatcher
            import omni.kit.app as kit_app
            from younite.messaging_core_extension.message_utils import normalize_event_payload

            ed = carb.eventdispatcher.get_eventdispatcher()

            try:
                kit_app.register_event_alias(
                    carb.events.type_from_string("ai.agent.request"),
                    "ai.agent.request",
                )
            except Exception:
                pass

            def _on_request(evt):
                payload = normalize_event_payload(getattr(evt, "payload", None) or {})
                text = str(payload.get("text") or payload.get("message") or "")
                avatar_id = str(payload.get("avatarId") or payload.get("avatar_id") or "default")
                if self._svc and text:
                    try:
                        self._svc.process_request(text, avatar_id)
                    except Exception as exc:
                        print(f"[ai_agent] process_request failed: {exc}")

            self._subs.append(
                ed.observe_event(
                    observer_name="younite.ai_agent_extension/ai.agent.request",
                    event_name="ai.agent.request",
                    on_event=_on_request,
                    order=0,
                )
            )
            print("[ai_agent] Subscribed to ai.agent.request")
        except Exception as exc:
            print(f"[ai_agent] subscribe failed: {exc}")

        try:
            from .agent_service import AgentService
            self._svc = AgentService()
        except Exception as exc:
            self._svc = None
            print(f"[ai_agent] AgentService init failed: {exc}")

    def on_shutdown(self):
        if getattr(self, "_subs", None) is not None:
            self._subs.clear()
        self._svc = None
