# Web Twin remaining work

**Status:** backlog for implementation (14 Sep 2026)  
**Product brief:** repo-root `LIGHTWEIGHT_WEB_TWIN.md`  
**Handshake:** `.cursor/rules/topics/web-twin.mdc`  
**Shipped so far:** Phase 0 spine, Phase 1 CMS/pins/media/share, Phase 2 outdoor Mapbox + indoor GATE bowl follow, Phase 3 AI guide card (AWS `POST /chat`)

Lift CU as widely as the browser allows. **No Web Twin-only backends**, prefs keys, share fields, or APIs. Never edit `web-viewer-sample-main` / Kit / `startstream*.bat` for Twin. Substitute runtime only (Mapbox, GATE, Three.js, browser media). No AWS deploy unless asked in that message.

Check a box when the item is in `web-twin/` and the CU contract still round-trips.

---

## Already shipped (do not rebuild)

- CMS event catalog + select; toilet / quiet / exit / kiosk / ticket / elevator / 360 / videobook / spatial pins
- Find on map (checked = truth; default all on)
- Mapbox city + 3rd-person walk (no WASD)
- Venue 3D chair+shell, Find my seat, click-to-go, GATE `/shortest-path` follow
- Venue SVG schematic (Venue map)
- 360 + videobook overlays; spatial as stereo `<audio>` (upgrade below)
- Prefs blob `goteverse.cu.userPrefs.v1`; share `v: 1` (prefs only — bookmarks still missing)
- AI guide overlay via `{VITE_SHARE_API_ENDPOINT}/chat`
- Deep links: `?event=`, `?share=`, `?seat=`, `?mode=map|venue`

---

## High — same citizen task, still thinner than CU

Close handshake gaps first. Each item is a CU capability with a browser substitute, not a new product.

### 1. Bookmarks + share merge

- [ ] Same `goteverse.cu.bookmarks.v1` schema as CU (`bookmarks.mdc`)
- [ ] Save from POI sheet (and optionally current pose / seat)
- [ ] Browse / edit / delete; Get directions reuses Twin `planWalkingRoute` (no Kit teleport)
- [ ] Export includes bookmarks; import **merges** (do not clobber) — `cu-settings-share.mdc`
- [ ] Enable the bookmarks channel on Twin export (today it is disabled because Twin has none)

**Lift from:** `web-viewer-sample-main/src/features/cu/bookmarks/`  
**Twin today:** `collect.ts` comment “No bookmarks until Web Twin has CU bookmarks”; `SettingsBundleV1.bookmarks` unused

Indoor CU bookmarks store USD `worldPos`, not WGS84. Twin must apply the same fields it understands (world cm → bowl / GATE) and ignore Kit-only extras. Do not invent a Twin-only bookmark JSON.

### 2. Settings UI from the CU prefs blob

Blob already round-trips. Settings dialog only exposes language + theme.

- [ ] Text size (`textSizePct` 85–115) — `applyPrefsToDom` already paints `--cu-app-font-scale`
- [ ] Camera height (`cameraHeight` cm) — indoor FP already reads it (`SeatBowlCanvas`)
- [ ] Media: mute, captions on, caption size, playback speed, videobook autoplay
- [ ] Audio toggles that Twin can honour (media overlay / later FOA). Ignore Kit-only world keys.

**Lift from:** `cu-ui-prefs.mdc`, CU Settings panel  
**Twin today:** `SettingsDialog.tsx`, `prefs.ts`, `mergeUiPrefsFromBundle.ts`

### 3. Wheelchair / accessible route

- [ ] Wire Find my seat + Get directions to CU mobility intent
- [ ] Pass `accessibleRoute` / `preferElevator` into GATE (already on the HTTP client, left `false`)
- [ ] Seat hierarchy already has `walking` | `wheelchair` trees — use them in the sheet

CU stores this as session `world.navmeshMode`, not a prefs key. Twin must not invent a new share field. Use the same user-facing copy as CU wheelchair / accessible route. If a share bundle later carries `world.navmeshMode`, apply it for routing and ignore the rest of `world`.

**Twin today:** `SeatFindSheet`, `planWalkingRoute.ts`, `gateWayfinding.ts` (`WAYFINDING_LITE.md`)

### 4. Spatial audio overlay (FOA)

- [ ] Replace stereo `<audio>` with Omnitone FOA for CMS `spatialSound`
- [ ] “Listen here” / pin pose (no Kit teleport, no `cmsIcons.hide`)
- [ ] WebVTT captions when `captionUrl` exists (`spatial-audio-overlay-captions.mdc`)

**Lift from:** `useAmbisonicPlayer.ts`, `SpatialSoundOverlay.tsx`  
**Twin today:** `MediaOverlay.tsx` `<audio controls>`

### 5. Turn-by-turn on RouteBar

- [ ] Step list from Mapbox legs (outdoor) + GATE polyline / node names (indoor)
- [ ] Advance / speak current step while following (TTS language = UI or instruction text)
- [ ] Keep existing distance / ETA; do not add a Twin-only route API

**Lift from:** `navigation-turn-by-turn.mdc` (semantics, not Kit events)  
**Twin today:** `RouteBar.tsx` summary only

### 6. Deep-links + cross-surface entry

- [ ] `?poi=<interactionPointId>` opens the matching pin sheet
- [ ] `?mode=immersive` (and later `globe` / `audio`) as in `deepLinks.ts` `EXPERIENCE_MODES`
- [ ] Landing page + CU chrome: “Open in Web Twin” / “Open in 3D twin” with shared `event` / `share` / `seat` / `poi`

Landing/CU copy may be Twin files + `landing-page/` only. Do not patch `web-viewer-sample-main` unless the user explicitly asks for a CU entry button.

**Twin today:** `deepLinks.ts` lists modes the SPA does not implement

---

## Medium — Phase 3 (Twin can be stronger than CU)

No USD cost. Still shared backends.

### 7. Live city layers

- [ ] WAQI markers (`VITE_WAQI_TOKEN` already in `env.ts`)
- [ ] GBFS / Styr & Ställ (`VITE_GBFS_BIKE_URL`)
- [ ] Later: Västtrafik via proxy (never put the client secret in the SPA)

**Lift from:** `web-viewer-sample-main/src/services/iot/`  
**Exit (brief Phase 3):** at least two live layers + AI chat on Map (AI is done)

### 8. Cesium globe

- [ ] Fly-in then hand off to Mapbox (same WGS84 state; do not stack two WebGLs)
- [ ] `?mode=globe`; Ion token `VITE_CESIUM_ION_TOKEN` / `CESIUM_ION_TOKEN`

**Lift from:** `globe-space-view.mdc` overlay (not Kit Cesium georef)

### 9. TTS via speech-services gateway

- [ ] Same `POST /speech/v1/tts` as CU when the hosted `/speech/v1` path or `VITE_SPEECH_SERVICE_URL` is available
- [ ] Keep browser `speechSynthesis` as fallback
- [ ] Voice language = spoken text (WCAG 3.1.2). Do not hardcode a Twin character voice; CU uses `engine.json` `AvatarVoiceProfile` — Twin may use Saga’s profile only if that data is already on a shared contract, not a new API.

**Lift from:** `text-to-speech.mdc`, `speechSynthesis.ts`  
**Twin today:** `web-twin/src/services/speakText.ts`

### 10. Elevator floor switcher

- [ ] CMS `kind: elevator` `floors[]` → pick a level, then GATE (prefer elevator when accessible)
- [ ] No USD cab ride

**Lift from:** `cms-elevators.mdc` row shape

### 11. “I am here” / GPS

- [ ] Optional geolocation to set outdoor `playerPose`
- [ ] Manual floor / checkpoint when GPS is weak indoors
- [ ] Feed lat/lon into AI chat (Twin already sends pose; broker lat/lon forward is in-repo, **not deployed**)

### 12. Remaining CU chrome lifts (no new backend)

- [ ] Listen on POI sheets / RouteBar (not only chat)
- [ ] Language onboarding card (`languageEverConfirmed`) without 3D Saga
- [ ] AI `results[]` cards when the agent returns them (`ai-agent.mdc`)
- [ ] CMS avatar / npc pin → open the existing guide overlay (no 3D hide)

---

## Out of scope / stretch (Phase 4 — do not start unless asked)

These are **not** the citizen-task backlog:

- Continuous first-person WASD twin, PhysX pick, dual NavMesh bake, Nucleus event packs
- Isaac crowds, maintenance bots, incident obstacles, weather PointInstancers
- Gaussian splat as indoor wow (rejected — chairs + shell is the path)
- PWA offline, WebXR AR, WASM NavMesh, Twin + CU PiP / dual presence
- Replacing the research GPU stream

---

## Suggested order

Do one vertical slice per chat. Stop and verify in the browser before the next.

1. Bookmarks + share merge  
2. Settings UI (text size + camera height first)  
3. Accessible / wheelchair routing  
4. Spatial FOA + captions  
5. Turn-by-turn  
6. `?poi=` + landing cross-link  
7. WAQI + GBFS  
8. The rest of Medium as needed  

When an item ships, tick it here and add a short session log next to the other `web-twin/docs/*.md` files if the work had a handshake U-turn.
