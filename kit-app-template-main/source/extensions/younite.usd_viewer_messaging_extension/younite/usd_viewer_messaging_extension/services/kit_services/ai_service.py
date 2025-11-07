import os
import json
import carb
import carb.eventdispatcher
import urllib.request
import urllib.error


class _LLMClient:
    """Optional HTTP client for OpenAI-compatible or Ollama endpoints.

    If any request fails, callers should handle fallback behavior.
    """

    def __init__(self):
        # Default to Ollama for local dev if not explicitly set
        self.provider = os.getenv("AI_PROVIDER", "ollama").lower()
        self.model = os.getenv("MODEL", "llama3.1")
        self.openai_api_key = os.getenv("OPENAI_API_KEY", "")
        self.openai_base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
        self.ollama_base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

    def is_configured(self) -> bool:
        if self.provider == "openai":
            return bool(self.openai_api_key)
        if self.provider == "ollama":
            return True
        return False

    def chat(self, system: str, messages: list[dict]) -> str:
        try:
            if self.provider == "openai":
                url = f"{self.openai_base}/chat/completions"
                headers = {
                    "Authorization": f"Bearer {self.openai_api_key}",
                    "Content-Type": "application/json",
                }
                body = {"model": self.model, "messages": messages, "temperature": 0.2}
                req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=60) as resp:
                    raw = resp.read().decode("utf-8", errors="ignore")
                data = json.loads(raw)
                return data["choices"][0]["message"]["content"]
            else:
                url = f"{self.ollama_base}/api/chat"
                headers = {"Content-Type": "application/json"}
                body = {"model": self.model, "messages": messages, "stream": False, "options": {"temperature": 0.2}}
                req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=60) as resp:
                    raw = resp.read().decode("utf-8", errors="ignore")
                data = json.loads(raw)
                return data.get("message", {}).get("content", "")
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError) as e:
            print(f"[AI] LLM request failed: {e}")
            return ""


class AIService:
    def __init__(self):
        self._ed = carb.eventdispatcher.get_eventdispatcher()
        self._llm = _LLMClient()
        print(f"[AI] Service initialized (provider={self._llm.provider or 'none'}, model={self._llm.model})")
        if self._llm.provider == "ollama":
            print(f"[AI] Using Ollama at {self._llm.ollama_base}")
        elif self._llm.provider == "openai":
            print(f"[AI] Using OpenAI-compatible endpoint at {self._llm.openai_base}")

    def _emit(self, event_name: str, payload: dict):
        # Local event
        try:
            import omni.kit.app as _kit_app
            _kit_app.register_event_alias(carb.events.type_from_string(event_name), event_name)
        except Exception:
            pass
        try:
            if event_name != "ai.chat.response":
                print(f"[AI] Emitting local event: {event_name} -> {payload}")
                self._ed.dispatch_event(event_name, payload)
        except Exception as e:
            print(f"[AI] emit failed: {event_name}: {e}")
        # Bridge to web client
        try:
            wrapper = {"event_type": event_name, "payload": payload or {}}
            try:
                import omni.kit.app as _kit_app
                _kit_app.register_event_alias(carb.events.type_from_string("playerInteractionEvent"), "playerInteractionEvent")
            except Exception:
                pass
            if event_name != "ai.chat.response":
                print(f"[AI] Bridging to web via playerInteractionEvent: {wrapper}")
                self._ed.dispatch_event("playerInteractionEvent", wrapper)
                # Also send via legacy message bus (old method) so AppStreamer receives it
                try:
                    app = __import__("omni.kit.app").kit.app.get_app()
                    bus = app.get_message_bus_event_stream()
                    # Dispatch the original event name directly for legacy pipeline
                    try:
                        evt_native = carb.events.type_from_string(event_name)
                        bus.dispatch(evt_native, payload=payload)
                        try:
                            bus.pump()
                        except Exception:
                            pass
                        print(f"[AI] Legacy bus dispatched: {event_name}")
                    except Exception as _e:
                        print(f"[AI] Legacy bus dispatch failed for {event_name}: {_e}")
                    evt_type = carb.events.type_from_string("playerInteractionEvent")
                    bus.dispatch(evt_type, payload=wrapper)
                    try:
                        bus.pump()
                    except Exception:
                        pass
                    print(f"[AI] Legacy bus dispatched: playerInteractionEvent")
                except Exception as e:
                    print(f"[AI] Legacy bus dispatch failed: {e}")
            # Also emit generic customEvent which many livestream builds forward to the web client
            try:
                try:
                    import omni.kit.app as _kit_app
                    _kit_app.register_event_alias(carb.events.type_from_string("customEvent"), "customEvent")
                except Exception:
                    pass
                custom_payload = {
                    "messageType": "json",
                    "messageRecipient": "client",
                    "data": json.dumps(wrapper),
                }
                print(f"[AI] Bridging to web via customEvent: {custom_payload}")
                self._ed.dispatch_event("customEvent", custom_payload)
                # For ai.chat.response, skip legacy bus to avoid duplicate delivery
                if event_name != "ai.chat.response":
                    try:
                        app = __import__("omni.kit.app").kit.app.get_app()
                        bus = app.get_message_bus_event_stream()
                        evt_type = carb.events.type_from_string("customEvent")
                        bus.dispatch(evt_type, payload=custom_payload)
                        try:
                            bus.pump()
                        except Exception:
                            pass
                        print(f"[AI] Legacy bus dispatched: customEvent")
                    except Exception:
                        pass
            except Exception:
                pass
            # Emit ui_interaction as a widely-used envelope (skip for ai.chat.response to avoid duplicates)
            try:
                if event_name != "ai.chat.response":
                    try:
                        import omni.kit.app as _kit_app
                        _kit_app.register_event_alias(carb.events.type_from_string("ui_interaction"), "ui_interaction")
                    except Exception:
                        pass
                    print(f"[AI] Bridging to web via ui_interaction: {wrapper}")
                    self._ed.dispatch_event("ui_interaction", wrapper)
                    # Legacy bus for ui_interaction as well
                    try:
                        app = __import__("omni.kit.app").kit.app.get_app()
                        bus = app.get_message_bus_event_stream()
                        evt_type = carb.events.type_from_string("ui_interaction")
                        bus.dispatch(evt_type, payload=wrapper)
                        try:
                            bus.pump()
                        except Exception:
                            pass
                        print(f"[AI] Legacy bus dispatched: ui_interaction")
                    except Exception:
                        pass
            except Exception:
                pass
            # Emit primaryStream customEvent directly (skip for ai.chat.response to avoid duplicates)
            try:
                if event_name != "ai.chat.response":
                    alias = "omni.kit.livestream.app@primaryStream@customEvent"
                    try:
                        import omni.kit.app as _kit_app
                        _kit_app.register_event_alias(carb.events.type_from_string(alias), alias)
                    except Exception:
                        pass
                    primary_payload = {
                        "messageType": "json",
                        "messageRecipient": "client",
                        "data": json.dumps(wrapper),
                    }
                    print(f"[AI] Bridging via {alias}: {primary_payload}")
                    self._ed.dispatch_event(alias, primary_payload)
                    # Legacy bus as well
                    try:
                        app = __import__("omni.kit.app").kit.app.get_app()
                        bus = app.get_message_bus_event_stream()
                        evt_type = carb.events.type_from_string(alias)
                        bus.dispatch(evt_type, payload=primary_payload)
                        try:
                            bus.pump()
                        except Exception:
                            pass
                        print(f"[AI] Legacy bus dispatched: {alias}")
                    except Exception:
                        pass
            except Exception:
                pass
        except Exception as e:
            print(f"[AI] emit bridge failed: {e}")

    def process_chat_request(self, text: str, session_id: str):
        try:
            print(f"[AI] Service received chat: '{text}' (session: {session_id})")
            text = (text or "").strip()
            if not text:
                return

            answer = None
            if self._llm.is_configured():
                system = "You are a helpful tour guide assistant for Gothenburg. Keep answers concise."
                messages = [
                    {"role": "system", "content": system},
                    {"role": "user", "content": text},
                ]
                raw = self._llm.chat(system, messages)
                if raw:
                    print(f"[AI] LLM raw response (truncated): {str(raw)[:200]}")
                # Try to parse JSON {text: string} or similar, else use raw
                try:
                    parsed = json.loads(raw)
                    answer = parsed.get("text") or raw
                except Exception:
                    answer = raw or ""
            if not answer:
                answer = f"You said: {text}"

            print(f"[AI] Final answer: {answer}")
            self._emit("ai.chat.response", {"sessionId": session_id, "text": answer})
        except Exception as e:
            print(f"[AI] Service error: {e}")

