# Web Twin AI guide chat (2026-09-12 → 13)

Session log for **this chat** (transcript [`535707ca-ab82-4400-9d6d-e9ea4ff06464`](../../.cursor/projects/Users-akikossi-goteverse-omniverse-study/agent-transcripts/535707ca-ab82-4400-9d6d-e9ea4ff06464/535707ca-ab82-4400-9d6d-e9ea4ff06464.jsonl) — local Cursor path). Product handshake: `.cursor/rules/topics/web-twin.mdc`. CU contract: `.cursor/rules/topics/ai-agent.mdc`. TTS substitute vs CU gateway: `.cursor/rules/topics/text-to-speech.mdc`. Product brief: repo-root `LIGHTWEIGHT_WEB_TWIN.md` (Phase 3 AI guide panel).

**Not this chat.** Founding / CMS / share: [`FOUNDING_PHASE1.md`](./FOUNDING_PHASE1.md). Street walk: [`MAPBOX_WALK_CHROME.md`](./MAPBOX_WALK_CHROME.md). Directions / GATE: [`WAYFINDING_LITE.md`](./WAYFINDING_LITE.md), [`GATE_WAYFINDING_ALIGNMENT.md`](./GATE_WAYFINDING_ALIGNMENT.md).

**Goal (12 Sep).** Integroida Access City AI-chat Web Twiniin ilman Kitiä ja ilman Twin-only backendia. UI = guide-kortti (ei 3D NPC hide).

**Outcome (13 Sep).** Hamburger → **Open chat with guide** (CU copy). Overlay POSTs `{prompt, session_id, app_language}` (+ player WGS84 when known) to the **existing anonymous AWS broker** `POST /chat` — same execute-api as shares and the WordPress prototype (`VITE_SHARE_API_ENDPOINT` + `/chat`). Credentials stay in Lambda. Local Vite `POST /ai-chat` is only a fallback if that endpoint is unset. Listen uses the **browser Speech Synthesis API** (brief substitute; CU speech-services gateway was not wired). `switch_language` picker vs Yes/No matches CU.

CU / Kit / `web-viewer-sample-main` were **not** edited. Broker already had `POST /chat` in-repo and **live**. This chat added optional `latitude` / `longitude` forwarding in `chat_proxy.py` (Kit already sends those fields) — **that Lambda change was not deployed**. **No AWS deploy / terraform apply.**

---

## Current product behaviour (end of this chat)

- Controls menu row `avatar.openChatWithGuide` → `GuideChatOverlay` (Saga). Greeting + quick actions from `interactions.avatar_saga.*` (same keys as CU).
- HTTP body matches Kit `APIClient`: `{prompt, session_id, app_language}` plus optional `latitude` / `longitude` (6 dp). Session UUID per `saga`, reused, updated from `sessionId` in the reply.
- **URL resolution:** `VITE_AI_AGENT_API_URL` if set; else `{VITE_SHARE_API_ENDPOINT}/chat`; else DEV-only `/ai-chat`. Production must not call the city agent from the browser.
- Broker success shape: `{text, sessionId, language, proposedAction?, actionPayload?}`. `proposedAction: "none"` is ignored (not a language switch).
- AI request language is `en`/`sv` via `aiLanguageFor()`. Listen `lang` follows the message (WCAG 3.1.2).
- History survives overlay close within the page session (store lives while `GuideChatOverlay` stays mounted with `open={false}`).
- Escape / backdrop / X close. 44 px targets. `aria-live` for typing / new assistant text.

**Verified (browser, `http://localhost:5174/`).**

| When | Request | Reply |
|---|---|---|
| 12 Sep first cut | Vite `POST /ai-chat` → city agent SSE | *Hello* → *Hi there! I’m Saga…* |
| 13 Sep after U-turn | `POST https://8zejta5u5l.execute-api.eu-north-1.amazonaws.com/chat` | *Hello from Web Twin* → *Hello! How can I help you with your visit to Gothenburg or Scandinavium today?* |

---

## Timeline

### 1. Integrate AI chat into the lightweight SPA — shipped after a handshake U-turn

**Ask (12 Sep).** Integroidaan AI chat lightweight solutioniimme.

**Answer before code.** Brief already listed AI as HTTP to the Access City agent, UI = guide card. Handshake: same `{prompt, session_id, app_language}` as Kit; no Twin-only API; never edit CU. Hosted anonymous path already existed: broker `POST /chat` (WordPress `prototype.html` `data-chat-api`).

**First cut (wrong default for local).** DEV always used Vite `POST /ai-chat` with repo-root `AI_AGENT_*` Basic Auth, mirroring CMS/GATE proxies. Production would derive `{share}/chat`. Live city-agent SSE parsed (`final_payload` + `text-delta`; a truncated first look at `type: final` looked like a parser miss — the full stream still had `final_payload`).

**Failed as a product default.** User: we already have a real AWS proxy endpoint. DEV bypassed it even though `VITE_SHARE_API_ENDPOINT` was the same execute-api WordPress uses.

**Fix (13 Sep).** `resolveAiAgentApiUrl`: explicit `VITE_AI_AGENT_API_URL` → else `{share}/chat` in **both** DEV and prod → else `/ai-chat` only if share is unset. Curl to execute-api returned CU JSON (`text` / `sessionId` / `language`) in ~2 s. Browser fetch after reload hit that URL, not `/ai-chat`.

### 2. Guide overlay (CU behaviour and copy, Twin chrome) — shipped, thinner than CU

**Shipped.**

| Piece | What |
|---|---|
| Entry | Hamburger **Open chat with guide** |
| Overlay | `GuideChatOverlay` on Twin sheet chrome (no CU Figma chat mock) |
| Copy | `interactions.avatar_saga.*`, `avatar.*`, `streaming.closeChat` / `genericError` in en/sv/fr/es |
| Language switch | Picker (`<select>` of Twin locales) vs Yes/No confirm — same `action_payload` rule as CU |
| TTS | `speakText` → `window.speechSynthesis`; no character-voice pick (no `engine.json` at Twin runtime) |

**Not lifted (gaps, not blockers).** CU `AvatarChatOverlay` mic / gateway STT, character background, Figma portrait, search-bar bubble, Kit `avatarPrim.*` / `npcMarkers.*`. Speech-services `POST /speech/v1/tts` (CU Listen). CMS avatar pin → open chat.

### 3. Broker lat/lon — in-repo only

Kit already forwards player WGS84 on `POST /chat`. Twin sends the same fields from `playerPose`. `chat_proxy.py` now copies them through when both are finite. Unit test added.

**Not deployed.** Live Lambda still strips to `{prompt, session_id, app_language}` until someone applies broker. Extra JSON keys are ignored today; Twin still sends them.

### 4. Browser verification friction — fixed what we caused

| Issue | What happened | Fix / leftover |
|---|---|---|
| Port 5173 busy | New Vite landed on **5174**; old server had no `/ai-chat` | Verify against the server that has the change |
| GATE debug over chat | `.gate-debug` z-index **26** vs chat **22**; click on “How do I navigate” hit the GATE `<select>`; Escape recovery **closed chat** | Chat backdrop z-index **28**. GATE panel still always-on in this branch (`?gateDebug=1` is documented but App still mounts the panel) — pre-existing, not a Twin-only chat backend |
| Quick-action contrast | `.text-button` later in CSS sets white; labels washed out on the light bubble | Scoped `.guide-chat-bubble .text-button` purple / lemon |

---

## Failures / gaps that stayed at end of chat

- **CU mic / STT / Figma chat chrome / NPC hide** — not lifted; guide card is the brief.
- **CU speech-services gateway** — Listen is Web Speech; hosted Twin will not match CU voice quality until `/speech/v1` is reachable.
- **Broker lat/lon** — code in-repo, Lambda not applied.
- **Vite `/ai-chat` leftover** — still a fallback; not the product path when share is set.
- **AWS publish of Web Twin SPA** — not asked; overlay is local until someone deploys `web-twin/dist`.
- **Dedicated `ai-agent` Twin topic** — session log + `web-twin.mdc` only; ask after the feature is confirmed if a sibling `.mdc` is wanted.
- **GATE debug always visible** — overlaps other overlays; out of scope to hide here beyond stacking chat above it.

---

## Key files (this chat)

| Area | Path |
|---|---|
| Overlay / store | `web-twin/src/features/chat/*` |
| HTTP | `web-twin/src/services/aiAgent.ts`, `aiLanguage.ts`, `speakText.ts` |
| URL | `web-twin/src/services/env.ts` (`resolveAiAgentApiUrl`) |
| Vite fallback | `web-twin/vite.config.ts` (`/ai-chat` + `AI_AGENT_*`) |
| Chrome | `web-twin/src/features/chrome/ControlsMenu.tsx`, `web-twin/src/app/App.tsx` |
| Broker | `infra/aws-pixel-streaming/lambda/broker/chat_proxy.py` (lat/lon, not deployed) |
| WordPress already pointed here | `web-viewer-sample-main/prototype.html` `data-chat-api` → execute-api `/chat` |

---

## Do not (lessons from this chat)

- Put `AI_AGENT_USERNAME` / `AI_AGENT_PASSWORD` in the SPA.
- Call the city agent (`accesscity.goteborg.se` / k8s `/chat`) from the browser — CORS + credentials. Use AWS `POST /chat`.
- Force DEV onto Vite `/ai-chat` when `VITE_SHARE_API_ENDPOINT` already is the anonymous broker (same handshake miss as in-memory `/share-api`).
- Invent a Twin-only chat bundle or `ai.agent.*` over WebRTC (there is no Kit).
- Treat broker `proposedAction: "none"` as a language switch.
- Copy the full CU `AvatarChatOverlay` (mic, gateway TTS, 3D prim hide) as a requirement for the first Twin guide card.
- `terraform apply` / republish the broker unless that message asks — lat/lon forwarding waits.
