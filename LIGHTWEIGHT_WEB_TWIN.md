# AccessCity Web Twin — lightweight design brief

**Status:** implementation started in this repo (`web-twin/`, branch `DEV-LIGHTWEIGHT`)  
**Audience:** implement in the Goteverse research repo as a standalone SPA; no Omniverse at runtime  
**Language:** product + architecture English; keep i18n for all CU strings in the app  
**Related research stack:** Omniverse Kit + `web-viewer-sample-main` (Goteverse twin) — *optional companion, not a dependency at runtime*

This document is the source of truth for Web Twin in this repository. You do not need Omniverse, Nucleus, or WebRTC to build or run Web Twin.

**Public URL (production):** same AWS CloudFront distribution as the pixel-streaming landing page (`landing-page/`), route **`/web-twin`**  
Example: `https://accesscity.cu-project.eu/web-twin/`

**Deploy policy:** develop and verify locally (`web-twin` `npm run dev` / `npm run build`). Do **not** `terraform apply`, S3 sync, CloudFront invalidation, or otherwise publish Web Twin to AWS unless the user **explicitly asks** in that message. Hosting wiring in Terraform stays in-repo; applying it is a separate request.

---

## 1. Product thesis

Build a **fully separate** TypeScript/React web service (“**Web Twin**”) that anyone can use **without a GPU stream**. It lives in **this same repository** (`web-twin/`) and deploys next to the landing page — not in a second product repo.

| Role | Intent |
|------|--------|
| Standalone citizen product | Primary: public URL, many concurrent users, no Kit |
| Research companion | Same CMS / share / AI / open-data services as the Omniverse CU |
| Partial fallback | Usable when stream/GPU is unavailable — but **not** only then |
| Concurrent use | Web Twin and Omniverse CU **may run at the same time** (second tab, PiP, deep-links) |

**End goal:** offer **as much of the same citizen experience** as the research CU (navigation intent, CMS content, media, prefs, AI, live city data) **without** a continuous Omniverse/USD/NavMesh/WebRTC 3D environment.

**3D is allowed**, but as **momentary immersion** (globe fly-in, 360° video, Gaussian splat / glTF “rooms”), not as a always-on digital-twin renderer.

**Parity metric (definition of success):**  
*“I can pick a CMS event, find a toilet / quiet place / seat, play event media, get a route, and share prefs — without Kit.”*  
Do **not** measure success by Omniverse visual fidelity.

---

## 2. Goals and non-goals

### Goals

- Separate deployable SPA in this repo (`web-twin/`), CDN-friendly
- Hosted on the **same AWS landing-page CloudFront + S3** as `landing-page/`, at **`/web-twin`**
- Reuse the **same backend services** the research stack already uses, where possible
- Pluggable world layers: **2D + 3D mix** (Map + Venue schematic + Immersive + Globe + Audio)
- WCAG 2.1/2.2 AA for CU UI (semantic HTML, keyboard, focus, contrast, 44×44 targets, `prefers-reduced-motion`, i18n)
- Optional cross-links to/from the Omniverse CU (“Open in 3D twin” / “Open in Web Twin”)

### Non-goals (v1)

- Full first-person WASD twin, PhysX picking, dual NavMesh bake, Nucleus payloads
- Isaac people agents, maintenance bots, incident PhysX obstacles
- Replacing the research stream for GPU demos
- Binding to the legacy Azure Functions stream session API (`Goteverse/api`) — that is stream capacity/session, not Web Twin
- A separate Git repository or a second AWS site for the SPA

---

## 3. Recommended architecture (locked decisions)

**One SPA, pluggable world renderer** — do not lock the whole product to Cesium-only or Mapbox-only.

| Layer | Choice | Rationale |
|-------|--------|-----------|
| App shell | Vite + React + TypeScript | Modern SPA; align with research web-viewer patterns |
| Outdoor default | **Mapbox GL** | City map, 3D buildings, production-friendly |
| Globe / space | **CesiumJS** (Resium) | Already prototyped as Space view in research web-viewer |
| Indoor default | **Venue schematic** (SVG + pins + path) | Stadium without NavMesh runtime |
| Immersive media | Three.js equirect **360** + Omnitone **FOA** spatial audio + videobook | Already browser-native in research viewer |
| Immersive 3D rooms (stretch) | Gaussian splat / glTF / later Cesium 3D Tiles | Opt-in per CMS placement — not continuous stadium render |

**Shipped indoor (2026-09, `DEV-LIGHTWEIGHT`):** Venue mode default is a Three.js **CU chair InstancedMesh + extracted arena shell**, not SVG. Schematic remains **Venue map**. Gaussian splat was tried (Kit RTX stills) and rejected as the wow path. Session log: `web-twin/docs/ARENA_MESH_EXTRACT.md`. The table above is the original brief — do not treat “indoor = SVG only” or “splat rooms” as current Venue behaviour.
| Navigation | Browser-side outdoor directions + indoor graph / schematic routing (+ optional Gate AI) | Replaces NavMesh “good enough” |
| App state | Web Twin SSOT (`WebTwinState`); **optional** sync of event id / bookmarks / prefs with OV via share links | No Kit `WorldStateSyncService` |
| Hosting | AWS S3 prefix `web-twin/` on the landing-page bucket; CloudFront path **`/web-twin*`** | Same origin as the landing page; Vite `base` `/web-twin/` in production builds |

```text
┌─────────────────────────────────────────────────────────────┐
│                     Web Twin SPA                            │
│  Experience modes: Map | Venue | Immersive | Globe | Audio  │
│         ┌─────────────────────────────────────┐             │
│         │     WorldRenderer (plugins)         │             │
│         │  Mapbox | VenueSVG | Three/Splat    │             │
│         │  CesiumGlobe | AudioOnly            │             │
│         └─────────────────────────────────────┘             │
│  NavEngine (JS) · Prefs/Bookmarks · CU chrome · i18n/a11y   │
└───────────────┬───────────────────┬─────────────────────────┘
                │                   │
    ┌───────────▼────────┐   ┌──────▼──────────────────────────┐
    │ Shared cloud APIs  │   │ Optional: Omniverse CU (stream) │
    │ CMS · Share · AI   │   │ Same CMS/Share/AI; PiP/deep-link│
    │ Open data · Media  │   │ Not required to run Web Twin    │
    └────────────────────┘   └──────────────────────────────┘
                │
    ┌───────────▼────────────────────────────────────────────┐
    │ AWS landing-page CloudFront (same distro as landing)    │
    │  /           → landing-page/                          │
    │  /web-twin*  → web-twin/dist (S3 prefix web-twin/)     │
    └────────────────────────────────────────────────────────┘
```

**Bootstrap strategy**

1. Greenfield Vite app in `web-twin/` (this repo). The research Mapbox prototype `Goteverse/app-new` is **not** in this tree; copy patterns from `web-viewer-sample-main` instead.
2. **Lift** media/CMS/prefs/IoT pieces from `web-viewer-sample-main` (copy-first; extract shared packages later if both products need a common package).
3. Do **not** depend on Kit messaging, AppStream, or world-state handlers.

---

## 4. Capability portability matrix

### 4.1 Port almost directly (MVP core)

| Capability | Notes for Web Twin |
|------------|--------------------|
| CU prefs (theme, language, text size, audio) | `localStorage` blob; mirror research CU prefs shape where practical |
| TTS “Listen” | Web Speech API |
| Settings share links | Same Share API; apply prefs/bookmarks; ignore or map OV-only world keys |
| CMS event catalog + event detail | Web Twin calls CMS HTTP **directly** (Kit does this today) |
| POI lists: toilet, quiet, emergency exit, kiosk, ticket office, elevator | From CMS event `data[]` (camelCase); show on map + venue |
| 360° video player | Three.js equirect; drop Kit teleport / hide-NPC messaging |
| Spatial audio (FOA) + WebVTT captions | Omnitone; pose = user-chosen “listen here” or pin location |
| Videobook / flat video | Modal player from signed URL |
| Venue schematic map | SVG + pins; no live player from CCT — use GPS / floor picker / QR |
| WAQI air quality, GBFS bikes | Pure `fetch` clients → Mapbox markers |
| Göteborg open data / Overpass | Browser `fetch` clients |
| AI Agent chat | HTTP to Access City agent; UI = guide card (no 3D NPC required) |
| Cesium globe | Space-mode overlay; Ion token |

### 4.2 Substitute (same intent, different tech)

| Research (Omniverse) | Web Twin substitute |
|----------------------|---------------------|
| NavMesh walk + seat auto-walk | Schematic path + turn-by-turn list + optional phone GPS / Gate AI |
| Bird-eye 3D + route SVG | Mapbox/Cesium outdoor route + indoor SVG polyline |
| CMS 3D coins / Nucleus event packs | Map/venue pins + optional splat/glTF room |
| Weather / rain / snow / crowd PointInstancer | Map atmosphere (CSS/particles) + density/heat overlays |
| Player pose from CCT | Geolocation + manual “I’m on floor X” + QR checkpoints |
| Elevator USD ride | Floor switcher + graph edge costs |
| World-state SSOT in Kit | `WebTwinState` + `?share=` / `?event=` deep-links |

### 4.3 Out of scope (or demo-only stretch)

- Continuous FP twin, Isaac crowds, maintenance bots, PhysX, dual NavMesh bake, Nucleus, WebRTC resize/stream ops

---

## 5. Shared services and environment

Use the **same services** as research where possible. Exact URLs/tokens live in env on each machine — do not commit secrets. Vite loads from the **repo-root** `.env` (`web-twin` `envDir`).

| Service | Purpose | Typical env / endpoint (research) |
|---------|---------|-----------------------------------|
| **CMS** | Events + placements + media metadata | `VITE_CMS_API_BASE_URL` (browser) / Kit `CMS_API_BASE_URL` → `GET /events`, `GET /events/{id}` |
| **Share** | Prefs/bookmarks share ids | `VITE_SHARE_API_ENDPOINT` → `POST/GET /shares`; `VITE_SHARE_PUBLIC_BASE_URL` |
| **AI Agent** | Chat guide | `VITE_AI_AGENT_API_URL` (browser) / Kit `AI_AGENT_API_URL` + credentials |
| **Cesium Ion** | Globe / terrain / imagery | `VITE_CESIUM_ION_TOKEN` / `CESIUM_ION_TOKEN` |
| **Mapbox** | City basemap | `VITE_MAPBOX_TOKEN` |
| **WAQI** | Air quality | `VITE_WAQI_TOKEN` → `api.waqi.info` |
| **GBFS** | Styr & Ställ / nextbike | `VITE_GBFS_BIKE_URL` (GBFS root JSON) |
| **Gate wayfinding** | External routes | `VITE_GATE_WAYFINDING_API_KEY` → Gate AI wayfinding API |
| **Västtrafik** | Transit | Proxy later; do not expose client secret in the SPA |
| **Nominatim** | Reverse geocode (optional) | `https://nominatim.openstreetmap.org/reverse` |
| **Overpass** | OSM POIs | `https://overpass-api.de/api/interpreter` |
| **Media** | Signed https media from CMS | No Nucleus; browser plays https only |
| **CCTV MQTT** | Live Axis tracker feed (read) | `GET https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/events` — no auth. Query/payload contract: [`infra/cctv-mqtt-bridge/docs/EVENTS_API.md`](infra/cctv-mqtt-bridge/docs/EVENTS_API.md). Ingest stays token-gated. |

**CMS contract (important):**

- Prefer consuming the same **camelCase** row shape as `GET /events/{id}` → `data[]`.
- `enabled: false` on a row = omit.
- Event catalog items expose `enabled`; production UI lists **enabled events only**.
- Without `VITE_CMS_API_BASE_URL`, rich media stays off (no fake local Nucleus fallback).

**Do not** require: Nucleus, Kit signaling (`49100`), WebRTC media ports, or `Goteverse/api` stream JWT for Web Twin core flows.

---

## 6. Experience modes (UX model)

Single app bar / mode switch (maps to research FP / bird-eye / space mentally):

| Mode | Renderer | Primary job |
|------|----------|-------------|
| **Map** | Mapbox GL | City exploration, outdoor layers, outdoor routing |
| **Venue** | SVG schematic | Indoor POIs, seat find, indoor path |
| **Immersive** | Three / splat / video | 360, spatial audio, splat rooms, videobook |
| **Globe** | CesiumJS | Arrive-from-space / regional context |
| **Audio** | Omnitone + TTS | Eyes-free / a11y-first guidance |

Deep-links (suggested):

```text
/web-twin/?event=<cmsEventId>
?share=<shareId>
?seat=<section-row-seat>
?mode=map|venue|immersive|globe|audio
?poi=<interactionPointId>
```

Production origin is the landing-page host; the SPA base path is always `/web-twin/`.

---

## 7. Wild / stretch ideas (same product, plugin slots)

Keep these as **plugins of the same SPA**, not separate apps:

1. **Gaussian splat rooms** — CMS row → signed `.splat`/`.ply` → enter from pin → exit to map/venue  
2. **Dual presence** — Web Twin + OV stream PiP; sync `selectedCmsEventId` + bookmarks  
3. **Audio-first** — Omnitone + TTS + turn cues; minimal map  
4. **WebXR AR outdoors** — POI anchors on phone camera  
5. **Live city first-class** — WAQI/GBFS/Västtrafik/events stronger than in OV (no USD cost)  
6. **Photogrammetry / 3D Tiles indoor** — Cesium tileset if a scan exists later; Mapbox stays city default  
7. **Exported NavMesh → WASM pathfinder** — bake-time mesh → `recast-navigation` / WASM; near-OV indoor routes without Kit  
8. **PWA offline** — cache CMS metadata + critical assets for demos  
9. **Same ticket, two surfaces** — seat code → Web Twin route; QR “Continue in 3D twin” when stream exists  
10. **Crowd / weather as data viz** — heatmaps and atmosphere, not PointInstancers  

---

## 8. Implementation phases

Open work (checkboxes, lift sources, order): `web-twin/docs/TODO.md`.

### Phase 0 — Product spine

- Vite + React + TS SPA in `web-twin/`
- Shell: Map overview + Settings + i18n/a11y baseline
- Env wiring: CMS, Mapbox, Cesium, Share, AI, WAQI/GBFS (documented; Mapbox used first)
- Deep-links: `event`, `share`, `seat`, `mode`
- Hosting wiring (not auto-applied): Terraform can publish `web-twin/dist` to the landing-page S3 bucket under `web-twin/`; CloudFront serves **`/web-twin`**. Apply only on an explicit deploy request.

**Exit criteria:** empty map loads; prefs persist; env documented in `.env.example`; `/web-twin/` is wired in `infra/aws-pixel-streaming`.

Session log (10 Sep bootstrap): `web-twin/docs/FOUNDING_PHASE1.md`.

### Phase 1 — CMS + venue parity *(shipped 10 Sep)*

- `GET /events` + `GET /events/{id}`; event picker; persist selection
- Normalize/merge CMS rows for UI (toilet, quiet, exit, kiosk, ticket, elevator, rich media)
- Venue schematic + pins; Mapbox pins for outdoor-relevant rows
- Media overlays: videobook, 360, spatial audio **without** Kit teleport

**Exit criteria (first demo path):**  
**Select CMS event → see toilet/quiet pins on venue + map → open one spatial or 360 media → share prefs link** — zero Kit.

Local loop notes: Vite proxies CMS (`/cms-api`) and media (`/media-proxy`) because execute-api / CloudFront media lack localhost CORS. Share uses the same AWS broker as CU (`VITE_SHARE_API_ENDPOINT`). Session log (filters, toilet titles, map QoL, handshake U-turns): `web-twin/docs/FOUNDING_PHASE1.md`.

### Phase 2 — Wayfinding lite *(started 2026-09-10)*

- Outdoor: Mapbox Directions walking to the Scandinavium door (not through the bowl)
- Indoor: GATE node map over HTTP (first `/route` stitch; later `/shortest-path` + Helmert on the 3D bowl — `web-twin-venue-bowl.mdc`)
- Seat find: section/row/seat → highlight + path (3D follow is bowl, not SVG auto-walk)
- Bookmarks + share merge (ignore OV-only world keys) — **still a gap** (`web-twin/docs/TODO.md` §1)

**Exit criteria:** outdoor A→B and indoor seat path both explainable in UI (distance/time optional).

Session logs: `web-twin/docs/WAYFINDING_LITE.md` (map Get directions), `web-twin/docs/GATE_WAYFINDING_ALIGNMENT.md` (bowl alignment).

### Phase 3 — Immersion + open data *(AI shipped 12–13 Sep; layers/globe/FOA still open)*

- Globe mode (Cesium) enter/exit
- Live layers: WAQI, GBFS, Västtrafik lists/markers, Göteborg events
- AI guide panel + TTS — **started 2026-09-12, AWS path 13 Sep**: hamburger guide card; `{prompt, session_id, app_language}` on broker `POST /chat` (same execute-api as shares / WordPress). First cut wrongly defaulted local to Vite `/ai-chat`. Session log: `web-twin/docs/AI_CHAT.md`
- Optional: one foyer Gaussian splat spike

**Exit criteria:** at least two live open-data layers + AI chat usable on Map mode.

### Phase 4 — Dual-use + stretch

- Cross-links OV ↔ Web Twin
- WASM navmesh experiment (optional)
- PWA offline; WebXR AR spike
- CMS authoring notes for splat/`kind` if introduced

---

## 9. Code reuse map (from this Goteverse research repo)

Use as a **shopping list** when lifting into `web-twin/`. Paths are relative to the repo root.

### Prefer lifting (copy-first)

| Area | Research location (approximate) |
|------|----------------------------------|
| CMS catalog helpers | `web-viewer-sample-main/src/features/streaming/utils/cmsEventCatalog.ts` |
| CU prefs / share | `web-viewer-sample-main/src/services/userPrefs/`, share client / `cu-settings-share` |
| 360 overlay | `web-viewer-sample-main/src/features/...` Video360 / `useVideoSphere` |
| Spatial audio | Omnitone hooks (`useAmbisonicPlayer` and related) |
| Globe | `web-viewer-sample-main/src/features/streaming/overlays/globeView/` |
| WAQI / GBFS | `web-viewer-sample-main/src/services/iot/` |
| Venue map ideas | CU venue-map feature + topic `venue-map` |
| AI agent HTTP patterns | topic / extension docs + web chat overlay |
| i18n / WCAG patterns | `web-viewer-sample-main` CU controls |

### Do not lift as runtime deps

- Kit extensions, USD, NavMesh bake orchestrator, payload orchestrator  
- `AppStream` / WebRTC / `stream.config.json`  
- World-state sync handlers that assume Kit SSOT  
- Nucleus pull / event scene Nucleus packs (replace with https media or web 3D assets)

### CMS / data references (read-only understanding)

- Research CMS pipeline behavior: `.cursor/rules/topics/cms-content-pipeline.mdc`
- Kind defaults / interaction merge concepts: `kit-app-template-main/source/data/interactions/kind_defaults.json`, `engine.json` (NPCs stay engine-side in OV; Web Twin can offer a guide UI instead)

---

## 10. Folder layout (this repo)

```text
web-twin/
  .env.example
  package.json
  vite.config.ts
  public/
  src/
    app/                 # router, providers, experience mode
    features/
      map/               # Mapbox plugin
      venue/               # SVG schematic + indoor graph
      immersive/         # 360, spatial audio, splat rooms
      globe/             # Cesium
      audioMode/
      cms/               # catalog, event select, row adapters
      navigation/        # outdoor + indoor routing UI
      guide/             # AI chat + TTS
      layers/            # WAQI, GBFS, transit, GBG places
      settings/          # prefs, share, a11y
    services/            # HTTP clients (cms, share, ai, iot)
    i18n/
    styles/
  docs/
    LIGHTWEIGHT_WEB_TWIN.md   # pointer to repo-root brief
    TODO.md                   # remaining implementation backlog
```

The canonical brief stays at repo-root `LIGHTWEIGHT_WEB_TWIN.md`.

---

## 11. Acceptance checklist (MVP)

- [ ] Runs on a phone browser without any Omniverse process  
- [ ] CMS event list + select; disabled events hidden in production UI  
- [ ] At least toilet + quiet (+ one rich media kind) from selected event  
- [ ] Venue schematic **or** map pins for those POIs  
- [ ] One immersive media path (360 **or** spatial audio **or** videobook)  
- [ ] Prefs persist; share link round-trips prefs  
- [ ] Keyboard operable; visible focus; no critical WCAG blockers on primary flows  
- [ ] `.env.example` documents all required keys (no secrets committed)  
- [ ] Deployed at **`/web-twin`** on the landing-page CloudFront distribution  

---

## 12. Decisions already made (do not re-litigate unless product owner changes them)

1. Web Twin is a **separate product**, not only a stream fallback.  
2. It lives in **this repository** (`web-twin/`), not a second Git repo.  
3. Omniverse CU and Web Twin **handshake**: overlapping prefs, share bundles, CMS ids, and deep-links must work on both sides. They may be used together (second tab, PiP).  
4. Default outdoor = **Mapbox**; globe = **Cesium**; indoor default = **schematic**; splat/3D = **opt-in rooms**. *(Shipped 2026-09: Venue default is CU chair+shell Three.js; schematic stays Venue map. Splat is not the wow path — `web-twin/docs/ARENA_MESH_EXTRACT.md`.)*  
5. Success = **task parity**, not pixel twin parity.  
6. Shared **CMS / Share / AI / open data**; no Kit/Nucleus runtime.  
7. Public hosting = **same AWS landing-page CloudFront**, route **`/web-twin`**.  
8. First vertical slice = **CMS event → pins → one media → share** before heavy wayfinding or splat investment.  
9. **No AWS deploy unless asked** — local loop only; `terraform apply` / S3 / CloudFront publish is a separate explicit request.  
10. **Handshake is shared contracts, not pixel parity.** Shared backends (CMS, Share, AI, open data), prefs keys, share bundle, CMS ids, and deep-links must work on both sides. Do not add Web Twin-only APIs. Frontend QoL (zoom, layout, chrome) may differ. Lift CU capabilities as widely as the web runtime allows. See `.cursor/rules/topics/web-twin.mdc`.
11. **Never patch CU so Web Twin can work.** Do not edit `web-viewer-sample-main`, streaming/composer `.kit` files, or `startstream.bat` for Twin features. If Kit must run (e.g. RTX foyer capture), add **new files** and a **fully separate launch** under `web-twin/` (`kit-capture/` + `startstream_splat_capture.bat`). CU stays the source of contracts; Twin handshakes with it.

---

## 13. One-paragraph pitch (for stakeholders)

> AccessCity Web Twin is a lightweight React service in the Goteverse repo that reuses the same CMS, media, AI, share, and open-data backends as the Omniverse research twin, but runs entirely in the browser: Mapbox for the city, a venue schematic for indoors, and optional immersive moments (360°, spatial audio, later Gaussian splats or a Cesium globe). It is published on the same AWS CloudFront site as the AccessCity landing page at `/web-twin` — a public, scalable companion experience, usable alone or alongside the GPU stream, not a replacement for the high-fidelity digital twin.

---

Handshake invariants: `.cursor/rules/topics/web-twin.mdc`. Remaining implementation: `web-twin/docs/TODO.md`. This file remains the product brief.
