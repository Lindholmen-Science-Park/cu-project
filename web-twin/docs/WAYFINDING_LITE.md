# Web Twin wayfinding lite (2026-09-10)

Session log for **this chat**: Phase 2 Get directions on the Mapbox city map. Product handshake lives in `.cursor/rules/topics/web-twin.mdc`. Founding + Phase 1 earlier the same day: [`FOUNDING_PHASE1.md`](./FOUNDING_PHASE1.md). Street walk, POI near-cull, hamburger, GATE Q&A only: [`MAPBOX_WALK_CHROME.md`](./MAPBOX_WALK_CHROME.md). Indoor 3D follow, Helmert, and GATE `/shortest-path` are a **later** session: [`GATE_WAYFINDING_ALIGNMENT.md`](./GATE_WAYFINDING_ALIGNMENT.md) + `web-twin-venue-bowl.mdc`. AI guide (later): [`AI_CHAT.md`](./AI_CHAT.md).

**Goal that night.** POI **Get directions** without Kit/NavMesh: outdoor walking path + an indoor substitute that does not walk through Scandinavium walls.

**Outcome that night.** Mapbox walking to the front door, then GATE `POST /wayfinding/api/route` (lon/lat + RH2000 `z`) for the indoor hop. Breadcrumb trail on the pitched map. Default Horse Show CMS had **no usable avatar row**, so the door was CU Saga USD (+ GATE retry on `PlayerSpawnPoint_Entrance`).

Web Twin only. CU / Kit / `web-viewer-sample-main` were not edited.

---

## Timeline

### 0. What next?

**Ask.** What is the next lightweight slice?

**Recommendation.** Phase 1 (CMS event → pins → media → share) was already demoable. Next vertical slice: **Phase 2 wayfinding lite**, not globe / AI / open data / splat.

Gaps noted and **not** built that night: Omnitone FOA (spatial was still `<audio>`), `?poi=` / `?seat=` unused, CU bookmarks missing so share stayed thinner than CU.

### 1. Get directions (Mapbox-only) — shipped, then failed in the building

**Ask.** Implement it.

**Shipped.**

| Piece | What |
|---|---|
| POI sheet | CU copy `search.toiletGetDirections` (en/sv/fr/es) |
| Origin | Walk-camera / last map center, else Skandinavium WGS84 |
| Outdoor | Mapbox Directions walking profile (`VITE_MAPBOX_TOKEN`) |
| Indoor SVG | Straight line schematic-center (or walk origin) → pin |
| RouteBar | CU `findingDirections` / ETA / `directionsBack`; errors `sr-only` (`poiRouteUnreachable`) |
| Handshake | Same Mapbox token as the map — not a Twin-only API |

**Files (then).** `mapboxDirections.ts`, `routeTypes.ts`, `routeMapSource.ts`, `routeTrail.ts`, `venueRoutePath.ts`, `RouteBar.tsx`, `App.tsx` `onGetDirections`, `PoiSheet.tsx`, `MapView.tsx`, `VenueView.tsx`.

**Failed UX (ticket office, walk pitch).** Two orphan balls (start/end) and **no visible path**. Mapbox Standard **3D buildings occlude** the GeoJSON line at pitch ~85. The line existed in the source; it was underground relative to extruded roofs.

**Fix.** HTML breadcrumb trail (`routeTrail.ts`): densify polyline, `pitchAlignment: 'viewport'`, skip first crumb (player triangle is start), last crumb is dest. That made the path readable. It did **not** fix topology.

### 2. Path through walls into the arena

**Ask.** Mapbox walks through walls to places that are really **inside** Scandinavium. Split the route:

1. Current player → Scandinavium **front door** (CMS avatar location; same point CU uses).
2. From that point, GATE’s **node map** via HTTP.

**Cause.** Mapbox walking graph has streets, not foyer/aisle topology. Indoor CMS pins (toilet, ticket, …) are valid WGS84, so Directions draws a street-level shortcut through the bowl.

**Do not.** Fall back to Mapbox for the indoor hop when GATE fails — that recreates the wall clip. Show `poiRouteUnreachable`.

### 3. Front door / CMS avatar — partial success

**Ask.** CMS supplies the avatar pose at the door; CU uses the same.

**Facts from live CMS (that night).**

| Event | Avatar rows |
|---|---|
| Default **Gothenburg Horse Show 2026** (`a4be4bcf-…`) | **None.** 56 rows: media, toilets, quiet, exits, kiosks, ticket, elevators, environmental. |
| **Copy of** Horse Show (`6fcab61f-…`) | Three `kind: avatar` (Saga, Oliv, Vera). Placement Y ≈ **5 m**, XZ ≈ **4200 / 2158** — city-tile **metres**, not stadium **centimetres** (foyer Y ~2200). Saga `scale: 0.01`. Kit still does **not** merge CMS avatars (`cms-rollout-roadmap`). |

**CU truth (USD, not CMS).**

| Prim | World cm (approx) | Role |
|---|---|---|
| `/World/Saga` | (−5513, 2227, −5504) | Welcome avatar (plaza / spawn 01) |
| `PlayerSpawnPoint_Entrance` | (−3191, 2289, −6583) | Named stadium entrance |
| `PlayerSpawnPoint_01` | (−5575, 2236, −5744) | Default first-person spawn |
| Vera | (−2956, 2263, −6306) | Closer to the entrance spawn than Saga |

Saga ↔ Entrance ≈ **26 m**. Both are outside the bowl; Mapbox to either does not clip through the arena. They are **not** the same point.

**Shipped parser.** `cmsEntrance.ts`: `kind: avatar|npc`, prefer Saga, **skip** meter-CRS (Y &lt; 100). Else CU Saga. GATE start candidates: that point, then Entrance spawn if &gt;8 m away.

**Failed / incomplete.** “CMS avatar = door, same as CU” is the **planned** contract, not live default-event data. Treating copy-event metre placements as USD cm would put Saga ~42 m east of the Cesium origin (wrong façade). CU Kit still reads Saga from `avatars_layer.usda`.

### 4. GATE `/route` stitch — shipped for the map

**API (same as Kit `younite.external_wayfinding_extension`).**

- `POST https://citylab.gate-ai.eu/wayfinding/api/route`
- Header `X-API-Key` (`GATE_WAYFINDING_API_KEY`)
- Body `{ start: { x: lon, y: lat, z: rh2000_m }, destination: {…}, options: { accessibleRoute, preferElevator }, model: "enriched" }`
- Start/end must snap within **~50 m** or **422**
- Wrong-floor `z` → **404** (subgraph miss)

**Probe (repo-root key, not printed).** Entrance spawn → backup toilet, `z` 6.8/7.9: **HTTP 200**, 62–72 waypoints, ~91–112 m. Saga → same toilet: 79 waypoints, 128 m. Door was the shorter indoor start.

**Planner (`planWalkingRoute.ts`, that night).**

| Player | Dest | Legs |
|---|---|---|
| On street (&gt;110 m from stadium / &gt;50 m from door) | Indoor pin | Mapbox → door, then GATE door → pin |
| City/walk camera already on the stadium (typical map Get directions) | Indoor pin | GATE only (Mapbox from map-center would clip) |
| Outdoor dest | — | Mapbox only |

**RH2000 `z` that night.** Guessed bands: exterior 6.8, foyer (worldY 2000–3000 cm) 7.9, bowl `Y/100+35`. Probe showed GATE snapping foyer nodes around **8.55**. This heuristic was **good enough for a 2D map trail** and **wrong for 3D follow** (later session: floor cuts, bowl stretch, Helmert).

**CORS.** Browser POST to citylab needs a proxy. Local Vite: `POST /gate-wayfinding` injects repo-root `GATE_WAYFINDING_API_KEY` (not `VITE_`, so the key stays off the SPA bundle). `VITE_GATE_WAYFINDING_API_KEY` was **unset**; Kit key **was** set. Production CloudFront proxy **not** wired (no AWS unless asked) — hosted SPA would need `VITE_` or a later edge proxy.

**`accessibleRoute`.** CU wheelchair is `world.navmeshMode` on the share bundle, not a Twin UI pref. Left **false**. Gap.

**Venue SVG.** Straight line replaced with Gate/Mapbox coordinates clipped to the schematic. Still a 2D overlay, not NavMesh.

### 5. Browser check (that night)

Vite **5173** was already running **without** the Gate proxy. Restart landed on **5174**. Cluster → accessible toilet → **Vägbeskrivning**: RouteBar **2 min bort**, 69 crumbs, `fetch /gate-wayfinding` ~396 ms, **no** Mapbox Directions resource (origin was at the stadium). Screenshot: lemon/purple trail around the **NW foyer**, not a chord through the bowl. Horizontal offset vs Mapbox 3D building is the known Gate vs `/World/Skandinavium` xform disagreement (`external-wayfinding.mdc`).

Later both Vite processes were **aborted** (user). Not a product failure.

---

## What worked

- Phase 2 entry: Get directions with CU strings, ETA, Back, WCAG error as `sr-only`.
- Mapbox outdoor walking when the origin is really in the city.
- Walk-pitch path **visibility** via viewport-aligned crumbs (GeoJSON line still occluded).
- Indoor hop via existing GATE HTTP API (handshake: lift CU capability, no Twin-only router).
- Stadium-footprint test so map-center origin does not Mapbox through the bowl.
- Live GATE `/route` from door and from Saga to a foyer toilet.
- Vite proxy so localhost can call GATE without putting the key in `import.meta.env`.
- `tsc --noEmit` clean at stitch time.

## What failed or stayed wrong

| Item | What happened |
|---|---|
| Mapbox as indoor router | Walks through arena walls. Do not use. |
| GeoJSON line at pitch 85 | Invisible under Standard 3D buildings. |
| “CMS avatar = CU door” | Default event has no stadium-cm avatar; copy event is metre CRS; Kit still USD Saga. |
| Saga vs Entrance | ~26 m; both valid GATE snaps; door was shorter in the probe. |
| Indoor SVG straight line | Lied about corridors until Gate coords were projected. |
| RH2000 from USD Y | Foyer band worked on the 2D map; later 3D follow cut floors / stretched the bowl. |
| `/route` lon/lat in Twin 3D | Not how GATE’s own viewer draws (it uses `/shortest-path` + USDA nodes). Later log. |
| Wheelchair | `accessibleRoute` not wired to CU `navmeshMode`. |
| Production GATE | No CloudFront proxy; `VITE_GATE_WAYFINDING_API_KEY` empty. |
| Origin = map center | City camera **is** the stadium, so most Get directions skipped Mapbox. Walk-mode down the street was the outdoor-leg case and was not re-tested after the stitch. |
| Bookmarks / `?seat=` / FOA | Called out as next gaps; not this slice. |
| Dev server | 5173 occupied; Gate proxy only on 5174 until processes were killed. |

## Invariants that survived (still true)

- No Twin-only wayfinding backend. GATE and Mapbox are the CU/city contracts.
- Do not Mapbox an indoor Scandinavium pin.
- Do not treat CMS avatar Y &lt; 100 as stadium centimetres.
- Local GATE key: repo-root `GATE_WAYFINDING_API_KEY` via Vite proxy, not a new product API.
- Do not feed GATE polylines into Kit `RouteComposer` (Kit topic `external-wayfinding.mdc`).

## Key files (evolved after this chat)

Stitch still starts in `web-twin/src/services/planWalkingRoute.ts`. GATE client, node bins, Helmert, and bowl follow grew after 10 Sep — see `gateWayfinding.ts`, `gateLocalToTwin.ts`, `web-twin-venue-bowl.mdc`.
