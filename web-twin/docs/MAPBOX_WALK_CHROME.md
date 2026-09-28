# Web Twin Mapbox walk + CU chrome (2026-09-10)

Session log for **this chat** (transcript [`501a461e-661e-411a-8611-cfe2ea448ab2`](../../.cursor/projects/Users-akikossi-goteverse-omniverse-study/agent-transcripts/501a461e-661e-411a-8611-cfe2ea448ab2/501a461e-661e-411a-8611-cfe2ea448ab2.jsonl) — local Cursor path). Product handshake lives in `.cursor/rules/topics/web-twin.mdc`.

**Not this chat.** Founding + Phase 1 (CMS, share handshake, filters, map QoL): [`FOUNDING_PHASE1.md`](./FOUNDING_PHASE1.md). Get directions / Mapbox-through-walls / first GATE `/route`: [`WAYFINDING_LITE.md`](./WAYFINDING_LITE.md) (later the same night). Indoor 3D bowl, Helmert, `/shortest-path`: [`GATE_WAYFINDING_ALIGNMENT.md`](./GATE_WAYFINDING_ALIGNMENT.md) + `web-twin-venue-bowl.mdc`. AI guide: [`AI_CHAT.md`](./AI_CHAT.md).

**Goal that afternoon.** Treat Mapbox Standard as a walkable “world”: street-level camera, point-and-click move (CU, not WASD), look-around, then CU-like POI near-cull and hamburger chrome.

**Outcome.** Third-person walk on the city map (pitch 85, lemon player at map center, click-to-ease). Building **facade pixels** block a click; plazas/grass are free. Walk POIs only within 50 m. Purple header replaced by CU-style hamburger + **3rd person** toggle. GATE was **Q&A only** here (notes exist; HTTP stitch was the later session).

Web Twin only. CU / Kit / `web-viewer-sample-main` were not edited.

---

## Timeline

### 1. “Wild idea” — Walk on Mapbox (feasibility)

**Ask.** Screenshot showed Mapbox already pitched near street level. Could a **Walk** button lock the camera to the street and use the 3D city as the world? Click a spot to go there, drag to look. Same idea as Omniverse first-person, without Kit.

**Answer (before code).** Yes as **frontend QoL** (handshake: no new backend). Proposed as a third stage mode (`map | walk | venue`), not a replacement for Map. Click → `easeTo` WGS84; drag rotates; `dragPan` off in walk so drag does not pan the city.

**Not claimed.** Mapbox 3D landmarks / trees as PhysX. NavMesh. First-person eye in the street.

### 2. No WASD; try Mapbox 3D as colliders — shipped, then too strict

**Ask.** Absolutely no WASD — Omniverse point-and-click only. Can Mapbox 3D “assets” act as colliders so you cannot walk through them?

**Shipped first cut.**

| Piece | What |
|---|---|
| Mode | `StageMode` += `walk`; header Walk button |
| Camera | `WALK_VIEW` (first values ~zoom 18.5–19, pitch ~70–80; later 20.2 / 85) |
| Input | `walkControls.ts`: pointer on canvas; drag = look; tap = unproject → `easeTo` |
| Step length | `clampWalkDistance` 2–400 m; duration from `WALK_SPEED_MPS` 2.8 |
| Colliders | `queryRenderedFeatures` on Standard `buildings` featureset (`basemap`) |

**Collider truth.**

| Layer | Collider? |
|---|---|
| Standard **buildings** featureset / fill-extrusion | Queryable. Used. |
| Photogrammetry / 3D landmarks | Not a mesh collider. |
| Trees / vegetation | Not a mesh collider. |

**Failed UX (first collider).** Path samples along the click ray hit **facades** at high pitch (the screen point is a wall, the ground unproject is a plaza). `lastWalkableAlongPath` + footprint tests made the player feel **locked to OSM roads**. Clicks on Scandinavium plazas died because the stadium OSM polygon is huge.

**Also failed.** Treating “any building feature at this pixel” as occupancy of the **ground** under the camera. At pitch 85 the pixel is almost always a façade.

**Fix that survived.** Drop path clamp and OSM footprints. Block only `screenHitIsBuilding` (click pixel is a building). Unproject that pixel to ground and walk there. Polygon helpers removed from `walkGeo.ts`.

### 3. Pitch too high; is this first person? — FP failed, third person shipped

**Ask.** Camera still sits a bit high; tilt as close to the street as Mapbox allows. This is clearly not first person: the map centers **ahead** of the user, and look rotates around the **screen center** (third-person pivot). Can we fake FP, or should we keep third person and add a player marker?

**Tried.** `walkCamera.ts` + Mapbox `FreeCameraOptions`: eye ~2.8 m above terrain, look along bearing. Street altitude worked **in empty space**.

**Failed.** At Scandinavium / dense 3D buildings the eye sits **inside a façade** (white/black wall fill). There is no NavMesh to spawn on a walkable cell. Mapbox `center` is a **look-at on the ground**, not an avatar; `maxPitch` is **85°**, never a true horizon. Deleted `walkCamera.ts` the same hour.

**Shipped.** Stay third person.

| Piece | What |
|---|---|
| Pitch / zoom | **85°** / **20.2** (`WALK_VIEW.minPitch` 70) |
| Player | Lemon CSS triangle `walkPlayerMarker.ts`, `pitchAlignment: 'viewport'`, `rotationAlignment: 'map'`, glued to `map.getCenter()` |
| Look | Drag still orbits that center; click moves the center (camera stays behind it) |

**User confirm.** “Tämä on oikein kiva” — then the OSM-road complaint (item 2 fix).

**Advice that stayed.** Walk on a **street**, not on the stadium roof. Entering walk from city center can `flyTo` the roof / white Standard canvas (still true later).

### 4. Free walking (not OSM roads) — shipped after the footprint revert

**Ask.** Do not force OSM road centerlines; walk anywhere.

**Cause.** Not a hidden Directions/OSM router — the **collider** was rejecting plaza clicks (façade samples + stadium footprint).

**Shipped.** Facade-pixel block only. Grass, plazas, parks: walk. Buildings: click the wall, stay put.

**Still not a collider.** You can ease **through** a building if you click ground on the far side (no swept volume). Landmarks/trees: walk through. That is Mapbox, not a bug in the click handler.

### 5. POIs only when close (walk), like CU — shipped after a bad filter

**Ask.** In walking mode, show POIs only when the player is close enough, same idea as CU.

**CU fact.** Coins: `coin_poi_max_visible_m = 50` (`NearestEntityTracker`). Near-cull **1.2 m** is Kit mesh clipping — do **not** apply to HTML pins.

**Shipped.**

| Piece | What |
|---|---|
| Range | `WALK_POI_MAX_VISIBLE_M = 50` + `pinsWithinWalkRange()` |
| Walk | HTML markers only for pins within 50 m of `map.getCenter()` |
| Clusters | Hidden in walk (`hideClusters`) |
| Map mode | All pins + clustering unchanged |
| Find on map | List unchanged (not a walk cull) |
| Repaint | `move` throttled ~100 ms; filter in `syncPoiMarkers` via `cameraRef` |

**Failed (reverted).** `setData` a filtered GeoJSON, or toggling `cluster:` on the source when entering walk. That **aborted Mapbox `flyTo`**, left a **white canvas**, leftover clusters. Do not put a filtered FeatureCollection on the GeoJSON source on camera move. Keep source = all pins; cull which **HTML** markers exist.

### 6. Hamburger + 3rd person under it (CU chrome) — shipped

**Ask.** Move top-bar buttons behind a hamburger. Put **3rd person** under the hamburger the same way CU puts the view toggle under settings.

**CU fact.** `CUControls.tsx`: top-right column, 16 px gap; hamburger; (quick settings); view toggle Overview ↔ Explore. No Web Twin Figma mock — **behavior and copy**, not pixel-perfect Figma.

**Shipped.**

| Piece | What |
|---|---|
| Header | Purple bar removed; `h1` `sr-only` |
| Stack | `ChromeNav.tsx` 48×48, 16 px gap, `z-index` 25 |
| Menu | `ControlsMenu.tsx`: event, Map, Venue, Find on map, Settings; Escape + focus trap |
| Toggle | Not walk → enter walk, label **3rd person**; in walk → `setMode('map')`, label **Overview** |
| i18n | Lifted CU `controls.openControls`, `appChromeNav`, `quickActions`, `viewToggleOverview`, `enterOverview`, `common.labelInName`. New: `app.modeThirdPerson` / `enterThirdPerson` |
| Dialogs | Menu / settings / filter mutually close |
| Padding | Menu `padding-right` **112 px** so the card clears the 3rd-person button |

**Walk is not a hamburger row.** Same as CU Explore: it is the chrome toggle under the burger.

**Browser check (that night).** `127.0.0.1:5174`. Hamburger → Snabbåtgärder; Settings; Arenan (venue SVG after ~880 ms blend); Hitta på kartan; Escape. 3rd person entered street view; Overview returned the city map and the **3rd person** label.

**Later chats (not this one).** The same toggle grew a **Venue** label when the 3D bowl / `arenaChrome` exists (`ChromeNav` `showVenue`). Indoor follow became first-person in the bowl (`web-twin-venue-bowl.mdc`) — that does **not** change Mapbox walk, which stayed third person.

### 7. GATE node notes — Q&A, no code

**Ask.** Are there notes in this repo on GATE’s **node-based** navigation? (Explicitly: not our `navigation_graph.json`.)

**Answer.** Yes: `.cursor/rules/topics/external-wayfinding.mdc` + Kit `younite.external_wayfinding_extension`. Integration notes, not GATE’s internal A*.

- Graph authored SWEREF 99 12 00 (same false origin as city tiles); API is WGS84 `{ x: lon, y: lat, z }` with **RH2000** `z`
- Snap ~**50 m** or **422**; wrong floor `z` → **404**
- Response `waypoints` (+ `nodeId`); CU draws debug spheres only — does **not** drive NavMesh / player / turn-by-turn
- Stadium graph vs manual `/World/Skandinavium` xform: aisle offset
- Web Twin had only `VITE_GATE_WAYFINDING_API_KEY` stub + Phase 2 bullet in `LIGHTWEIGHT_WEB_TWIN.md`

**Ask.** Could GATE’s node nav be used **here** (Web Twin) in theory?

**Answer (this chat).** Yes, same HTTP CU already uses (handshake). Mapbox is a better 2D consumer than Kit (waypoints already lon/lat). Constraints that later sessions hit for real:

- Coverage = GATE’s mapped area, not a global router
- Still need RH2000 `z` / floor even on a 2D map
- Browser CORS + **do not** put the Kit key in `VITE_` (later: Vite `/gate-wayfinding` proxy)
- Replaces neither `navigation_graph.json` nor free click-to-walk; outdoor polyline / indoor hop only

**Not built in this chat.** First live `/route` stitch: [`WAYFINDING_LITE.md`](./WAYFINDING_LITE.md). USDA `/shortest-path` + Helmert: [`GATE_WAYFINDING_ALIGNMENT.md`](./GATE_WAYFINDING_ALIGNMENT.md).

### 8. Dev server

Vite `npm run dev -- --host 127.0.0.1 --port 5174` ran ~4 h for the chrome check, then **aborted** (11 Sep notification). Not a product failure.

---

## What worked

- Point-and-click street walk on Mapbox Standard without Kit, WASD, or a Twin-only API.
- Drag-to-look with pan disabled; 2–400 m capped steps; reduced-motion jump.
- Honest collider: buildings featureset as **click reject**, not a physics world.
- Free plazas after dropping OSM-footprint / path-sample clamps.
- Third-person product call: lemon player at the real pivot (`map.getCenter()`).
- Pitch 85 / zoom 20.2 as close to street as Mapbox GL allows.
- CU 50 m POI near-show in walk without breaking `flyTo` (HTML cull, full GeoJSON source).
- CU chrome stack: hamburger + view toggle, CU strings, WCAG dialog (Escape, focus trap, 48 px targets).
- Venue / Settings / Find on map still reachable from the menu.
- GATE feasibility recorded against the real Kit topic (not a second graph).

## What failed or stayed wrong

| Item | What happened |
|---|---|
| WASD | Rejected on purpose (CU). |
| 3D landmarks / trees as colliders | Not queryable meshes. Walk through. |
| Swept building collision | Click far-side ground still eases through the extrusion. |
| Path samples + OSM footprints | Felt like “must walk roads”; stadium polygon ate plazas. Reverted. |
| Mapbox FreeCamera FP | Eye in façades; no spawn mesh. Deleted. |
| True horizon | `maxPitch` 85° — always a slight look-down; center is ahead of the “body”. |
| Walk enter from map center | Can land on stadium **roof** / white Standard canvas. |
| `setData` / `cluster:` toggle for walk POIs | Aborted `flyTo`, white canvas, leftover clusters. Reverted. |
| CU 1.2 m near-cull on HTML pins | Kit clipping, not Twin pin policy. |
| Purple header + Walk as a third header tab | Replaced by hamburger; walk lives on the view toggle. |
| Figma-identical chrome | No Twin mock; copy/placement only. |
| GATE in this chat | Notes + theory only. CORS/key/proxy and indoor topology were later. |
| Menu vs 3rd-person overlap on narrow widths | Mitigated with 112 px padding; still a layout watch. |
| Dev server | 5174 aborted after the session; restart when testing. |

## Invariants that survived (still true)

- Mapbox **walk** is third-person point-and-click. No WASD.
- Block a walk click only if the **pixel** is a building façade (`screenHitIsBuilding`).
- Walk POI HTML markers: 50 m from player; do **not** `setData` a filtered POI source on `move`.
- Outdoor Mapbox walk is not GATE and not `navigation_graph.json`.
- Chrome: CU hamburger stack; walk/3rd person is the toggle under it, not a menu row.
- GATE HTTP is a shared CU contract if/when used; do not invent a Twin router.

## Key files (this slice)

- `web-twin/src/features/map/walkControls.ts`, `walkCollision.ts`, `walkGeo.ts`, `walkPlayerMarker.ts`, `mapCameras.ts`
- `web-twin/src/features/map/poiMapSource.ts` (`WALK_POI_MAX_VISIBLE_M`, `pinsWithinWalkRange`)
- `web-twin/src/features/map/MapView.tsx`, `ModeStage.tsx`
- `web-twin/src/features/chrome/ChromeNav.tsx`, `ControlsMenu.tsx`
- `web-twin/src/app/App.tsx`, `web-twin/src/styles/index.css`
- CU reference: `web-viewer-sample-main/src/features/cu/CUControls.tsx`
- GATE notes: `.cursor/rules/topics/external-wayfinding.mdc`
