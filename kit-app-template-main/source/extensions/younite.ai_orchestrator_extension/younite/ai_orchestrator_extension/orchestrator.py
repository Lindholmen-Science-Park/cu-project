import os
import json
import uuid
import carb
import carb.eventdispatcher


class ToolRegistry:
    """Simple tool registry mapping names -> (json_schema, handler)"""

    def __init__(self):
        self._tools = {}

    def register(self, name: str, schema: dict, handler):
        self._tools[name] = {"schema": schema, "handler": handler}

    def get(self, name: str):
        return self._tools.get(name)

    def list_specs(self):
        return {name: spec["schema"] for name, spec in self._tools.items()}


class LLMClient:
    """Minimal HTTP-based client for OpenAI-compatible or Ollama endpoints.

    For portability, we avoid SDK dependencies. Configure via env vars:
      AI_PROVIDER=openai|ollama (default: ollama)
      OPENAI_API_KEY=...
      OPENAI_BASE_URL=https://api.openai.com/v1 (or compatible)
      OLLAMA_BASE_URL=http://localhost:11434
      MODEL=gpt-4o-mini|llama3.1|... (default: llama3.1)
    """

    def __init__(self):
        self.provider = os.getenv("AI_PROVIDER", "ollama").lower()
        self.model = os.getenv("MODEL", "llama3.1")
        self.openai_api_key = os.getenv("OPENAI_API_KEY", "")
        self.openai_base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
        self.ollama_base = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

    def chat(self, system: str, messages: list[dict]) -> str:
        """Return assistant text following a strict JSON instruction protocol.

        Simplified format: {poi_id: string|null, should_move: boolean, text?: string}
        - If poi_id is set: use should_move to decide action (true=go_to, false=describe_location)
        - If poi_id is null: return text response for unknown queries
        """
        prompt_instructions = (
            "You are a helpful tour guide assistant for Gothenburg. Respond ONLY as JSON. "
            "Schema: {\\\"poi_id\\\": string|null, \\\"should_move\\\": boolean, \\\"text\\\"?: string}. "
            "Rules: "
            "- If user wants to navigate/see a location: {poi_id: \\\"poi-xxx\\\", should_move: true}. "
            "- If user asks about a location (tell me about, describe, what is): {poi_id: \\\"poi-xxx\\\", should_move: false}. "
            "- If query is not about a location: {poi_id: null, text: \\\"helpful response suggesting locations\\\"}. "
            "Available POIs: poi-gothia-towers, poi-skandinavium, poi-art-museum, poi-liseberg, poi-universeum, poi-haga, poi-feskekorka, poi-avenyn, poi-garden-society, poi-gotaplatsen. "
            "Examples: 'Show me Gothia Towers' -> {poi_id:\\\"poi-gothia-towers\\\",should_move:true}; "
            "'Tell me about the arena' -> {poi_id:\\\"poi-skandinavium\\\",should_move:false}; "
            "'What's the weather?' -> {poi_id:null,text:\\\"I can help you explore Gothenburg. Try: Gothia Towers, Skandinavium, or Art Museum.\\\"}. "
            "No prose outside JSON."
        )
        all_messages = [{"role": "system", "content": system}, {"role": "system", "content": prompt_instructions}] + messages
        try:
            if self.provider == "openai":
                import requests
                url = f"{self.openai_base}/chat/completions"
                headers = {
                    "Authorization": f"Bearer {self.openai_api_key}",
                    "Content-Type": "application/json",
                }
                body = {
                    "model": self.model,
                    "messages": all_messages,
                    "temperature": 0.2,
                }
                r = requests.post(url, headers=headers, data=json.dumps(body), timeout=60)
                r.raise_for_status()
                data = r.json()
                return data["choices"][0]["message"]["content"]
            else:
                # Ollama chat API
                import requests
                url = f"{self.ollama_base}/api/chat"
                body = {
                    "model": self.model,
                    "messages": all_messages,
                    "stream": False,
                    "options": {"temperature": 0.2},
                }
                r = requests.post(url, data=json.dumps(body), timeout=60)
                r.raise_for_status()
                data = r.json()
                return data.get("message", {}).get("content", "{\"type\":\"answer\",\"text\":\"(no response)\"}")
        except Exception as e:
            print(f"[AI] LLM request failed: {e}")
            # Return a user-friendly error message that explains the issue
            error_msg = "Sorry, the AI service is unavailable. "
            if self.provider == "ollama":
                error_msg += "Please make sure Ollama is installed and running. Install from https://ollama.ai"
            else:
                error_msg += "Please check your API configuration."
            return json.dumps({"poi_id": None, "text": error_msg})


class AIOrchestrator:
    """Listens for ai.chat.request & ai.action.confirm events, calls LLM, routes tool calls."""

    def __init__(self):
        self._subs = []
        self._ed = carb.eventdispatcher.get_eventdispatcher()
        self._llm = LLMClient()
        self._tools = ToolRegistry()
        self._sessions: dict[str, list[dict]] = {}
        self._register_tools()
        self._location_index = LocationIndex()
        self._subscribe_stage_events()
        self._time_mapping = TimeMapping()

    def _subscribe_stage_events(self):
        # Rebuild the location index when a stage is opened
        try:
            ed = carb.eventdispatcher.get_eventdispatcher()
            import omni.kit.app as _kit_app
            _kit_app.register_event_alias(carb.events.type_from_string("omni.usd@stage_event"), "omni.usd@stage_event")

            def _on_stage_event(evt):
                try:
                    # evt.payload may contain type; rely on periodic rebuild when OPENED
                    self._ensure_anchors_sublayer()
                    self._location_index.build_from_stage()
                except Exception:
                    pass

            sub = ed.observe_event(
                observer_name="younite.ai_orchestrator/stage_event",
                event_name="omni.usd@stage_event",
                on_event=_on_stage_event,
                order=0,
            )
            self._subs.append(sub)
            # Initial build (best-effort)
            self._location_index.build_from_stage()
        except Exception as e:
            print(f"[AI] Could not subscribe to stage events: {e}")

    def _ensure_anchors_sublayer(self):
        """Best-effort: add anchors.usda as a session sublayer if present."""
        try:
            import carb.tokens as _t
            from pxr import Sdf
            import omni.usd as _usd
            stage = _usd.get_context().get_stage()
            if not stage:
                return
            # Allow override via env, else default under source/data/poi_locations
            path = os.getenv("YOUNITE_POI_ANCHORS")
            if not path:
                try:
                    path = _t.acquire_tokens_interface().resolve("${app}/../source/data/poi_locations/anchors.usda")
                except Exception:
                    path = None
            if not path or not os.path.exists(path):
                return
            session_layer = stage.GetSessionLayer()
            if not session_layer:
                return
            # Already present?
            if path in list(session_layer.subLayerPaths):
                return
            # Append as last sublayer to keep overrides lightweight
            sl = list(session_layer.subLayerPaths)
            sl.append(path)
            session_layer.subLayerPaths = sl
            carb.log_info(f"Anchors sublayer added: {path}")
        except Exception as e:
            carb.log_warn(f"Could not add anchors sublayer: {e}")

    def _register_tools(self):
        # go_to tool: either by coordinates or location name
        schema = {
            "name": "go_to",
            "description": "Teleport the player to a location.",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "x": {"type": "number"},
                    "y": {"type": "number"},
                    "z": {"type": "number"},
                    "location_name": {"type": "string"}
                },
                "required": [],
            },
        }

        def _handle_go_to(args: dict):
            # Normalize into coordinates if possible; otherwise leave as is
            pos = None
            if all(k in args for k in ("x", "y", "z")):
                try:
                    pos = {"x": float(args["x"]), "y": float(args["y"]), "z": float(args["z"])}
                except Exception:
                    pos = None
            loc_id = (args.get("id") or "").strip()
            loc_name = (args.get("location_name") or "").strip()
            resolved = None
            if pos is None and loc_id:
                resolved = self._location_index.find_by_id(loc_id)
            if pos is None and not resolved and loc_name:
                resolved = self._location_index.find_by_name(loc_name)
                if resolved and resolved.get("position"):
                    pos = resolved["position"]
            payload = {"position": pos, "location_name": args.get("location_name")}
            # Emit a teleport request that the messaging extension will handle
            try:
                self._ed.dispatch_event("teleportRequest", payload)
            except Exception:
                pass
            # Provide a follow-up message with description if available
            followup = None
            if resolved and (resolved.get("description") or resolved.get("name")):
                title = resolved.get("name") or loc_name
                desc = resolved.get("description") or ""
                followup = f"Arrived at {title}. {desc}".strip()
            return {"status": "ok", "executed": True, "text": followup or "Teleporting..."}

        self._tools.register("go_to", schema, _handle_go_to)

        # describe_location tool
        schema_desc = {
            "name": "describe_location",
            "description": "Provide a brief description for a named POI in the scene.",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "location_name": {"type": "string"}
                },
                "required": [],
            },
        }

        def _handle_describe(args: dict):
            loc_id = (args.get("id") or "").strip()
            loc = (args.get("location_name") or "").strip()
            info = None
            if loc_id:
                info = self._location_index.find_by_id(loc_id)
            if not info and loc:
                info = self._location_index.find_by_name(loc)
            if not info:
                return {"status": "error", "text": f"I couldn't find that location."}
            title = info.get("name") or loc or info.get("id")
            desc = info.get("description") or "No description available."
            return {"status": "ok", "text": f"{title}: {desc}"}

        self._tools.register("describe_location", schema_desc, _handle_describe)

        # set_time_of_day tool (dynamic sky)
        schema_time = {
            "name": "set_time_of_day",
            "description": "Adjust the dynamic sky time of day.",
            "parameters": {
                "type": "object",
                "properties": {
                    "timeOfDay": {"type": ["number", "string"]},
                    "dayOfYear": {"type": ["number", "string"]},
                    "time": {"type": "string"},
                    "date": {"type": "string"},
                    "season": {"type": "string"},
                    "month": {"type": ["number", "string"]}
                },
                "required": ["timeOfDay"],
            },
        }

        def _handle_time(args: dict):
            # Accept flexible inputs; normalize to timeOfDay (0-24) and dayOfYear (1-365)
            tod = args.get("timeOfDay") or args.get("time")
            doy = args.get("dayOfYear") or args.get("date") or args.get("season") or args.get("month")

            tod_val, tod_pretty = self._time_mapping.parse_time_of_day(tod)
            if tod_val is None:
                return {"status": "error", "text": "Invalid time specification."}

            doy_val, doy_pretty = self._time_mapping.parse_day_of_year(doy)

            payload = {"timeOfDay": tod_val}
            if doy_val is not None:
                payload["dayOfYear"] = doy_val
            try:
                self._ed.dispatch_event("skyControlRequest", payload)
            except Exception:
                pass
            pretty_parts = [tod_pretty or f"{tod_val:.1f}h"]
            if doy_pretty:
                pretty_parts.append(doy_pretty)
            return {"status": "ok", "text": "Set " + ", ".join(pretty_parts)}

        self._tools.register("set_time_of_day", schema_time, _handle_time)

        # search_poi tool (semantic keyword/tag search over POIs)
        schema_search = {
            "name": "search_poi",
            "description": "Search points of interest by category or keywords (multilingual)",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "limit": {"type": ["number", "string"]}
                },
                "required": ["query"],
            },
        }

        def _handle_search(args: dict):
            q = (args.get("query") or "").strip()
            if not q:
                return {"status": "error", "text": "Please provide a search query."}
            lim = args.get("limit")
            try:
                limit = int(lim) if lim is not None else 5
            except Exception:
                limit = 5
            results = self._location_index.search(q, limit=limit)
            if not results:
                return {"status": "ok", "text": "No matching places found."}
            lines = []
            for r in results:
                title = r.get("name") or r.get("id")
                cats = ", ".join(r.get("tags") or [])
                lines.append(f"- {title}{(' ('+cats+')') if cats else ''}")
            text = "I found these places:\n" + "\n".join(lines)
            return {"status": "ok", "text": text, "results": results}

        self._tools.register("search_poi", schema_search, _handle_search)

        # get_poi_info tool (authoritative details by id or name)
        schema_info = {
            "name": "get_poi_info",
            "description": "Get authoritative info (name, description, position, tags) for a POI",
            "parameters": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "location_name": {"type": "string"}
                },
                "required": [],
            },
        }

        def _handle_info(args: dict):
            loc_id = (args.get("id") or "").strip()
            loc = (args.get("location_name") or "").strip()
            info = None
            if loc_id:
                info = self._location_index.find_by_id(loc_id)
            if not info and loc:
                info = self._location_index.find_by_name(loc)
            if not info:
                return {"status": "error", "text": "Not found."}
            return {"status": "ok", "poi": info}

        self._tools.register("get_poi_info", schema_info, _handle_info)

    def start(self):
        print(f"[AI] 🚀 Starting AI Orchestrator - subscribing to events")
        # Subscribe to chat & action events
        for event_name, handler in (
            ("ai.chat.request", self._on_chat_request),
            ("ai.action.confirm", self._on_action_confirm),
            ("ai.action.cancel", self._on_action_cancel),
        ):
            try:
                import omni.kit.app as _kit_app
                _kit_app.register_event_alias(carb.events.type_from_string(event_name), event_name)
                print(f"[AI] 📝 Registering event alias for: {event_name}")
                sub = self._ed.observe_event(
                    observer_name=f"younite.ai_orchestrator/{event_name}",
                    event_name=event_name,
                    on_event=handler,
                    order=0,
                )
                self._subs.append(sub)
                print(f"[AI] ✓ Successfully subscribed to: {event_name}")
            except Exception as e:
                print(f"[AI] ✗ Failed to subscribe {event_name}: {e}")
                import traceback
                traceback.print_exc()

    def shutdown(self):
        for s in self._subs:
            try:
                s.unsubscribe()
            except Exception:
                pass
        self._subs.clear()

    def _append_history(self, session_id: str, role: str, content: str):
        history = self._sessions.setdefault(session_id, [])
        history.append({"role": role, "content": content})
        # keep last 20
        self._sessions[session_id] = history[-20:]

    def _on_chat_request(self, event):
        try:
            print(f"[AI] 📨 Received ai.chat.request event")
            print(f"[AI] Event object: {event}")
            print(f"[AI] Event type: {type(event)}")
            payload = getattr(event, "payload", {}) or {}
            print(f"[AI] Payload: {payload}")
            text = payload.get("text", "").strip()
            session_id = str(payload.get("sessionId") or "default")
            print(f"[AI] Text: '{text}', SessionId: '{session_id}'")
            if not text:
                print(f"[AI] ⚠️ Empty text, ignoring request")
                return

            print(f"[AI] ✓ Processing chat request for session '{session_id}': '{text}'")
            self._append_history(session_id, "user", text)

            system = (
                "You are a virtual tour guide for a USD city scene. "
                "You can suggest actions using tools (e.g., go_to). "
                "Always keep outputs concise."
            )
            assistant_raw = self._llm.chat(system, self._sessions[session_id])
            # Ensure JSON-only model replies
            try:
                parsed = json.loads(assistant_raw)
            except Exception:
                parsed = {"poi_id": None, "text": assistant_raw}

            poi_id = parsed.get("poi_id")
            should_move = parsed.get("should_move", False)
            
            # Handle unknown queries (poi_id is null)
            if not poi_id:
                answer = parsed.get("text", "I'm a tour guide for Gothenburg. I can help you explore locations like Gothia Towers, Skandinavium, or the Art Museum. What would you like to see?")
                self._append_history(session_id, "assistant", answer)
                self._emit("ai.chat.response", {"sessionId": session_id, "text": answer})
                return
            
            # Handle location queries (poi_id is set)
            poi_id_str = str(poi_id).strip()
            if not poi_id_str:
                answer = parsed.get("text", "I'm not sure what location you're asking about. Try: Gothia Towers, Skandinavium, or Art Museum.")
                self._append_history(session_id, "assistant", answer)
                self._emit("ai.chat.response", {"sessionId": session_id, "text": answer})
                return
            
            # Determine which tool to use based on should_move
            if should_move:
                tool_name = "go_to"
            else:
                tool_name = "describe_location"
            
            args = {"id": poi_id_str}
            action_id = str(uuid.uuid4())
            
            # Store pending action
            self._sessions.setdefault(session_id, [])
            self._sessions[session_id].append({
                "role": "system",
                "content": json.dumps({
                    "pending_action": True,
                    "action_id": action_id,
                    "tool": tool_name,
                    "arguments": args,
                })
            })
            
            # Execute tool directly (no confirmation for now, can add later if needed)
            self._execute_tool_and_respond(session_id, tool_name, args)
        except Exception as e:
            print(f"[AI] chat request error: {e}")
            # Send error message to chat UI
            error_msg = "Sorry, I encountered an error processing your request. "
            if "Connection" in str(e) or "unreachable" in str(e).lower():
                error_msg += "The AI service (Ollama) may not be running. Please install Ollama from https://ollama.ai and ensure it's running."
            else:
                error_msg += f"Error: {str(e)}"
            self._emit("ai.chat.response", {"sessionId": session_id, "text": error_msg})

    def _execute_tool_and_respond(self, session_id: str, tool_name: str, args: dict):
        tool = self._tools.get(tool_name)
        if not tool:
            self._emit("ai.chat.response", {"sessionId": session_id, "text": f"Unknown tool: {tool_name}"})
            return
        try:
            result = tool["handler"](args or {})
            text = (result or {}).get("text") or "Done."
            self._emit("ai.chat.response", {
                "sessionId": session_id,
                "text": text,
                "tool": tool_name,
                "result": result,
            })
        except Exception as e:
            self._emit("ai.chat.response", {"sessionId": session_id, "text": f"Failed to execute {tool_name}: {e}"})

    def _on_action_confirm(self, event):
        try:
            payload = getattr(event, "payload", {}) or {}
            session_id = str(payload.get("sessionId") or "default")
            action_id = payload.get("actionId")
            # find last pending action in history
            history = self._sessions.get(session_id, [])
            pend = None
            for msg in reversed(history):
                if msg.get("role") == "system":
                    try:
                        data = json.loads(msg.get("content", "{}"))
                        if data.get("pending_action") and data.get("action_id") == action_id:
                            pend = data
                            break
                    except Exception:
                        pass
            if not pend:
                self._emit("ai.chat.response", {"sessionId": session_id, "text": "No pending action."})
                return
            tool_name_val = pend.get("tool")
            tool_name = str(tool_name_val) if tool_name_val is not None else ""
            arguments_val = pend.get("arguments")
            arguments = arguments_val if isinstance(arguments_val, dict) else {}
            self._execute_tool_and_respond(session_id, tool_name, arguments)
        except Exception as e:
            print(f"[AI] action confirm error: {e}")

    def _on_action_cancel(self, event):
        try:
            payload = getattr(event, "payload", {}) or {}
            session_id = str(payload.get("sessionId") or "default")
            self._emit("ai.chat.response", {"sessionId": session_id, "text": "Ok, cancelled."})
        except Exception as e:
            print(f"[AI] action cancel error: {e}")

    def _emit(self, event_name: str, payload: dict):
        try:
            import omni.kit.app as _kit_app
            _kit_app.register_event_alias(carb.events.type_from_string(event_name), event_name)
        except Exception:
            pass
        try:
            self._ed.dispatch_event(event_name, payload)
        except Exception as e:
            print(f"[AI] emit failed: {event_name}: {e}")
        # Bridge AI events back to the web client via a generic playerInteractionEvent wrapper
        # The Web viewer listens for onCustomEvent and re-dispatches window 'playerInteraction'
        try:
            wrapper = {
                "event_type": event_name,
                "payload": payload or {},
            }
            # Ensure alias exists for wrapper event
            try:
                import omni.kit.app as _kit_app
                _kit_app.register_event_alias(carb.events.type_from_string("playerInteractionEvent"), "playerInteractionEvent")
            except Exception:
                pass
            self._ed.dispatch_event("playerInteractionEvent", wrapper)
        except Exception as e:
            print(f"[AI] emit bridge failed: {e}")


# (Removed legacy _parse_time_of_day/_parse_day_of_year; TimeMapping handles parsing)


def _doy_from_mmdd(mm: int, dd: int) -> int:
    # Non-leap year cumulative month starts
    starts = [0, 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    mm = max(1, min(12, mm))
    dd = max(1, min(31, dd))
    return starts[mm] + dd


class TimeMapping:
    """Load natural-language-to-parameters mapping from JSON so it's data-driven."""

    def __init__(self):
        self._labels = {}
        self._seasons = {}
        self._month_mid = 15
        self._months = {
            "jan": 1, "january": 1,
            "feb": 2, "february": 2,
            "mar": 3, "march": 3,
            "apr": 4, "april": 4,
            "may": 5,
            "jun": 6, "june": 6,
            "jul": 7, "july": 7,
            "aug": 8, "august": 8,
            "sep": 9, "september": 9,
            "oct": 10, "october": 10,
            "nov": 11, "november": 11,
            "dec": 12, "december": 12,
        }
        self._load()
        # Lightweight normalization resources
        self._stopwords = set([
            "på", "under", "i", "om", "till", "för",  # sv prepositions
        ])
        self._synonyms = {
            # swedish definite forms
            "kvällen": "kväll",
            "morgonen": "morgon",
            "natten": "natt",
            "sommaren": "sommar",
            "hösten": "höst",
            "våren": "vår",
            # finnish case forms
            "kesällä": "kesä",
            "talvella": "talvi",
            "syksyllä": "syksy",
            "keväällä": "kevät",
            "illalla": "ilta",
            "aamulla": "aamu",
            "päivällä": "päivä",
            "yöllä": "yö",
        }

    def _load(self):
        try:
            path = os.getenv("YOUNITE_TIME_MAPPING")
            if not path:
                try:
                    import carb.tokens as _t
                    path = _t.acquire_tokens_interface().resolve("${app}/../source/data/time_mapping.json")
                except Exception:
                    path = None
            if path and os.path.exists(path):
                import json as _json
                with open(path, "r", encoding="utf-8") as f:
                    data = _json.load(f)
                # labels can be flat or per-locale
                labels = data.get("labelsToHour") or {}
                flat_labels = {}
                for k, v in labels.items():
                    if isinstance(v, dict):
                        for lk, lv in v.items():
                            flat_labels[str(lk).lower()] = float(lv)
                    else:
                        flat_labels[str(k).lower()] = float(v)
                self._labels = flat_labels
                # seasons can be flat or per-locale
                seasons = data.get("seasonsToDayOfYear") or {}
                flat_seasons = {}
                for k, v in seasons.items():
                    if isinstance(v, dict):
                        for sk, sv in v.items():
                            flat_seasons[str(sk).lower()] = int(sv)
                    else:
                        flat_seasons[str(k).lower()] = int(v)
                self._seasons = flat_seasons
                # months per-locale
                months = data.get("months") or {}
                if isinstance(months, dict) and months:
                    combined = {}
                    for _, mapping in months.items():
                        if isinstance(mapping, dict):
                            for mk, mv in mapping.items():
                                combined[str(mk).lower()] = int(mv)
                    if combined:
                        self._months = combined
                mid = data.get("monthMidpointDay")
                if isinstance(mid, (int, float)):
                    self._month_mid = int(mid)
        except Exception as e:
            print(f"[AI] TimeMapping load failed: {e}")

    def parse_time_of_day(self, value):
        if value is None:
            return 12.0, "12:00"
        try:
            if isinstance(value, (int, float)):
                h = float(value)
                h = max(0.0, min(24.0, h))
                return h, f"{int(h):02d}:{int((h%1)*60):02d}"
            s = str(value).strip().lower()
            s_norm = self._normalize_phrase(s)
            # direct lookup
            if s in self._labels:
                h = float(self._labels[s])
                return h, s
            if s_norm in self._labels:
                h = float(self._labels[s_norm])
                return h, s_norm
            if ":" in s:
                hh, mm = s.split(":", 1)
                h = float(int(hh)) + float(int(mm))/60.0
                h = max(0.0, min(24.0, h))
                return h, f"{hh.zfill(2)}:{mm.zfill(2)}"
            h = float(s)
            h = max(0.0, min(24.0, h))
            return h, f"{int(h):02d}:{int((h%1)*60):02d}"
        except Exception:
            return None, None

        
    def parse_day_of_year(self, value):
        if value is None:
            return None, None
        if isinstance(value, (int, float)):
            d = int(value)
            if 1 <= d <= 366:
                return d, f"day {d}"
            return None, None
        s = str(value).strip().lower()
        s_norm = self._normalize_phrase(s)
        # Season
        if s in self._seasons:
            return int(self._seasons[s]), s
        if s_norm in self._seasons:
            return int(self._seasons[s_norm]), s_norm
        import re
        # dd.mm or d.m
        m = re.match(r"^(\d{1,2})\.(\d{1,2})(?:\.|)$", s)
        if m:
            dd = int(m.group(1)); mm = int(m.group(2))
            return _doy_from_mmdd(mm, dd), f"{dd}.{mm}."
        # mm/dd or m/d
        m = re.match(r"^(\d{1,2})/(\d{1,2})$", s)
        if m:
            mm = int(m.group(1)); dd = int(m.group(2))
            return _doy_from_mmdd(mm, dd), f"{dd:02d}/{mm:02d}"
        # Named month and day
        m = re.match(r"^(\d{1,2})\s+([a-zA-Z]+)$", s)
        if m and m.group(2) in self._months:
            dd = int(m.group(1)); mm = self._months[m.group(2)]
            return _doy_from_mmdd(mm, dd), f"{dd} {m.group(2)}"
        m = re.match(r"^([a-zA-Z]+)\s+(\d{1,2})$", s)
        if m and m.group(1) in self._months:
            mm = self._months[m.group(1)]; dd = int(m.group(2))
            return _doy_from_mmdd(mm, dd), f"{dd} {m.group(1)}"
        # Month only
        if s in self._months:
            mm = self._months[s]
            return _doy_from_mmdd(mm, self._month_mid), s
        # Raw integer
        try:
            d = int(s)
            if 1 <= d <= 366:
                return d, f"day {d}"
        except Exception:
            pass
        return None, None

    def _normalize_phrase(self, s: str) -> str:
        # Remove leading prepositions and map common inflections to base
        tokens = [t for t in s.split() if t not in self._stopwords]
        if not tokens:
            tokens = s.split()
        norm = " ".join(tokens)
        if norm in self._synonyms:
            return self._synonyms[norm]
        # Try stripping common Finnish case suffixes when attached to known bases
        fi_suffixes = ("llä", "lla", "ssa", "ssä", "sta", "stä", "na", "nä", "lle")
        for suf in fi_suffixes:
            if norm.endswith(suf) and len(norm) > len(suf) + 2:
                return norm[: -len(suf)]
        # Swedish definite suffix -en for common terms
        if norm.endswith("en") and len(norm) > 4:
            return norm[:-2]
        return norm


# -------- Location index (USD-based POIs) --------
from pxr import UsdGeom
import omni.usd


class LocationIndex:
    """Builds a simple index of Points Of Interest from the USD stage.

    Convention: prims annotated with custom attributes:
      - younite:poiName (string)
      - younite:description (string, optional)
    The prim's translate (local) is used as position. For referenced scenes, consider
    placing POIs under a top-level scope with correct transform.
    """

    def __init__(self):
        self._by_key = {}
        self._by_id = {}
        self._external = {}

    def _norm(self, s: str) -> str:
        return " ".join((s or "").strip().lower().split())

    def build_from_stage(self):
        try:
            stage = omni.usd.get_context().get_stage()
            if not stage:
                self._by_key = {}
                self._by_id = {}
                return
            index = {}
            by_id = {}
            self._load_external_index()
            def iter_children(prim):
                yield prim
                for c in prim.GetChildren():
                    yield from iter_children(c)
            for prim in iter_children(stage.GetPseudoRoot()):
                try:
                    # Try custom attributes first
                    name_attr = prim.GetAttribute("younite:poiName")
                    desc_attr = prim.GetAttribute("younite:description")
                    id_attr = prim.GetAttribute("younite:id")
                    name_val = name_attr.Get() if name_attr else None
                    if not name_val:
                        # Try customData dict
                        cd = prim.GetCustomData() or {}
                        name_val = cd.get("younite_poiName") or cd.get("poiName")
                        desc_val = cd.get("younite_description") or cd.get("description")
                        id_val = cd.get("younite_id") or cd.get("id")
                    else:
                        desc_val = desc_attr.Get() if desc_attr else None
                        id_val = id_attr.Get() if id_attr else None
                    if not name_val and not id_val:
                        continue
                    # Position from translate op (local)
                    try:
                        xf = UsdGeom.Xformable(prim)
                        tr = xf.GetTranslateOp()
                        pos = None
                        if tr:
                            v = tr.Get()
                            if v is not None:
                                pos = {"x": float(v[0]), "y": float(v[1]), "z": float(v[2])}
                    except Exception:
                        pos = None
                    entry = {
                        "name": str(name_val) if name_val else None,
                        "description": str(desc_val) if desc_val else None,
                        "position": pos,
                        "path": str(prim.GetPath()),
                        "id": str(id_val) if id_val else None,
                    }
                    # Merge with external by id if present
                    if entry.get("id") and entry["id"] in self._external:
                        ext = self._external[entry["id"]]
                        entry = self._merge_entry(entry, ext)
                    # Store by id
                    if entry.get("id"):
                        by_id[entry["id"]] = entry
                    # Store by normalized name if present
                    if entry.get("name"):
                        key = self._norm(entry["name"])
                        index[key] = entry
                except Exception:
                    pass
            # Also ingest external entries that weren't seen in USD
            for ext_id, ext in self._external.items():
                if ext_id not in by_id:
                    by_id[ext_id] = ext
                    if ext.get("name"):
                        index[self._norm(ext.get("name"))] = ext
            self._by_key = index
            self._by_id = by_id
            print(f"[AI] LocationIndex indexed {len(self._by_key)} POIs")
        except Exception as e:
            print(f"[AI] LocationIndex build failed: {e}")
            self._by_key = {}
            self._by_id = {}

    def _load_external_index(self):
        # Load from env YOUNITE_POI_INDEX or default path under source/data/poi_index.json
        try:
            path = os.getenv("YOUNITE_POI_INDEX")
            if not path:
                try:
                    import carb.tokens as _t
                    path = _t.acquire_tokens_interface().resolve("${app}/../source/data/poi_index.json")
                except Exception:
                    path = None
            data = {}
            if path and os.path.exists(path):
                import json as _json
                with open(path, "r", encoding="utf-8") as f:
                    raw = _json.load(f)
                if isinstance(raw, list):
                    for item in raw:
                        idv = str(item.get("id")) if item.get("id") else None
                        if idv:
                            data[idv] = self._normalize_external(item)
                elif isinstance(raw, dict):
                    for idv, item in raw.items():
                        if idv:
                            e = dict(item)
                            e["id"] = str(idv)
                            data[str(idv)] = self._normalize_external(e)
            self._external = data
        except Exception as e:
            print(f"[AI] LocationIndex external index load failed: {e}")
            self._external = {}

    def _normalize_external(self, item: dict):
        name = item.get("name")
        names = item.get("names") or {}
        if not name and isinstance(names, dict):
            name = names.get("en") or next(iter(names.values()), None)
        desc = item.get("description")
        descriptions = item.get("descriptions") or {}
        if not desc and isinstance(descriptions, dict):
            desc = descriptions.get("en") or next(iter(descriptions.values()), None)
        pos = item.get("position")
        if pos and all(k in pos for k in ("x","y","z")):
            pos = {"x": float(pos["x"]), "y": float(pos["y"]), "z": float(pos["z"])}
        else:
            pos = None
        return {
            "id": str(item.get("id")) if item.get("id") else None,
            "name": name,
            "description": desc,
            "position": pos,
            "names": names,
            "descriptions": descriptions,
            "aliases": item.get("aliases") or [],
            "tags": [str(t).lower() for t in (item.get("tags") or [])],
            "path": item.get("usdPrim") or None,
        }

    def _merge_entry(self, usd_entry: dict, ext_entry: dict):
        merged = dict(ext_entry)
        merged.update({k: v for k, v in usd_entry.items() if v is not None})
        if usd_entry.get("position"):
            merged["position"] = usd_entry["position"]
        elif ext_entry.get("position"):
            merged["position"] = ext_entry["position"]
        return merged

    def find_by_name(self, query: str):
        q = self._norm(query)
        if not q:
            return None
        # exact
        if q in self._by_key:
            return self._by_key[q]
        # contains
        for k, v in self._by_key.items():
            if q in k:
                return v
        # look into external aliases / translations
        for v in self._by_id.values():
            names = v.get("names") or {}
            if any(q in self._norm(txt) for txt in names.values() if isinstance(txt, str)):
                return v
            for alias in (v.get("aliases") or []):
                if q in self._norm(alias):
                    return v
        return None

    def find_by_id(self, poi_id: str):
        return self._by_id.get(str(poi_id))

    def search(self, query: str, limit: int = 5):
        """Simple keyword/tag search across names, aliases, tags, and descriptions."""
        q = self._norm(query)
        if not q:
            return []
        q_tokens = set(q.split())
        results = []
        for entry in self._by_id.values():
            score = 0
            name = (entry.get("name") or "").lower()
            desc = (entry.get("description") or "").lower()
            aliases = [str(a).lower() for a in (entry.get("aliases") or [])]
            tags = [str(t).lower() for t in (entry.get("tags") or [])]

            # exact token matches boost
            name_tokens = set(self._norm(name).split())
            alias_tokens = set()
            for a in aliases:
                alias_tokens |= set(self._norm(a).split())
            tag_tokens = set(tags)
            desc_tokens = set(self._norm(desc).split())

            # scoring
            score += 3 * len(q_tokens & name_tokens)
            score += 3 * len(q_tokens & alias_tokens)
            score += 2 * len(q_tokens & tag_tokens)
            score += 1 * len(q_tokens & desc_tokens)

            # substring fallback
            if score == 0:
                for tok in q_tokens:
                    if tok and (tok in name or any(tok in a for a in aliases) or any(tok in t for t in tags) or tok in desc):
                        score += 1
                        break
            if score > 0:
                results.append((score, entry))
        results.sort(key=lambda x: x[0], reverse=True)
        return [e for _, e in results[:max(1, limit)]]


