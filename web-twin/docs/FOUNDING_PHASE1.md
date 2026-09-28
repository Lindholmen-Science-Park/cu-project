# Web Twin founding + Phase 1 (2026-09-10)

Session log for **this chat** (transcript [`45b4648d-4a71-4634-a04e-a085e9171af5`](../../.cursor/projects/Users-akikossi-goteverse-omniverse-study/agent-transcripts/45b4648d-4a71-4634-a04e-a085e9171af5/45b4648d-4a71-4634-a04e-a085e9171af5.jsonl) — local Cursor path). Product handshake lives in `.cursor/rules/topics/web-twin.mdc`. Product brief: repo-root `LIGHTWEIGHT_WEB_TWIN.md`.

**Not this chat.** Street walk / hamburger: [`MAPBOX_WALK_CHROME.md`](./MAPBOX_WALK_CHROME.md). Get directions / first GATE `/route`: [`WAYFINDING_LITE.md`](./WAYFINDING_LITE.md). Indoor 3D bowl, splat capture, Helmert: [`ARENA_MESH_EXTRACT.md`](./ARENA_MESH_EXTRACT.md), [`FOYER_SPLAT.md`](./FOYER_SPLAT.md), [`GATE_WAYFINDING_ALIGNMENT.md`](./GATE_WAYFINDING_ALIGNMENT.md). AI guide HTTP: [`AI_CHAT.md`](./AI_CHAT.md) (12–13 Sep).

**Goal that afternoon.** Turn the design-only brief into a runnable SPA **in this repo**, on branch `DEV-LIGHTWEIGHT`, hosted (when asked) at the same CloudFront as the landing page under `/web-twin`. First vertical slice: CMS event → pins on map + venue schematic → one media → share prefs. **Zero Kit at runtime. No AWS deploy.**

**Outcome.** Phase 0 spine + Phase 1 demo path worked locally (`http://127.0.0.1:5174`). Handshake was rewritten twice (strict CU-parity → shared backends + frontend QoL). Share, filters, toilet titles, venue zoom, map↔venue fly, Mapbox Standard 3D, city camera, POI clusters, and first-paint markers all landed the same day — several after a wrong first cut.

Web Twin only for the SPA. CU / Kit / `web-viewer-sample-main` were not edited. In-repo broker `/shares` wiring was sketched so Twin could call the **existing** CU share contract; it was **not** deployed.

---

## Current product behaviour (end of this chat)

- SPA in `web-twin/` (Vite + React + TypeScript). Prefs blob `goteverse.cu.userPrefs.v1`. Deep links `?event` / `?share` / `?seat` / `?mode` / `?poi`.
- **Map:** Mapbox Standard, pitched city camera (`CITY_MAP_CAMERA.zoom` **15.35**), 3D buildings from Mapbox (OSM massing — not the Kit twin). CMS pins + GeoJSON clusters at city zoom.
- **Venue:** CU `venue_map.svg` schematic + same pins. Pinch / wheel / drag / `+` `−` / arrows / `0` zoom (QoL; CU schematic is not zoomable). Pins stay 44 px via inverse scale.
- **Map ↔ venue:** map stays mounted. Fly to pitched close-up then fade schematic in; reverse on the way out. `prefers-reduced-motion` skips the fly. Schematic is **not** georeferenced onto the satellite.
- **CMS:** `GET /events` + `GET /events/{id}` via Vite `/cms-api`. Enabled events only. Horse Show default that afternoon.
- **Pins:** toilet, quiet, exit, kiosk, ticket office, elevator, videobook, 360, spatial. Titles for toilet/kiosk/ticket/exit from **flags**, not CMS `name`. Toilet sheet: fee, accessible, cleaning, seats. Changing table is filter-only.
- **Find on map:** checked boxes are the union. Default = **all categories and all five toilet subtypes on**. Nothing checked → **no pins**. “Clear filter” restores `DEFAULT_PIN_FILTER`, not empty. This is **not** CU (`empty = show all`, default toilets-only).
- **Media:** videobook with CMS chapters (list, timeline dots, prev/next, arrow keys). 360 via Three.js; localhost needs `/media-proxy` because CloudFront has no CORS for WebGL textures.
- **Share:** CU `SettingsBundleV1` over `VITE_SHARE_API_ENDPOINT` (`POST/GET /shares`). Export expiry + channels + copy; import accept/decline. Bookmarks greyed (Twin had none). Live broker still 404’d `/shares` that afternoon — in-memory `/share-api` was a failed shortcut and was removed from the product path.
- **Not built here:** Cesium globe, wayfinding, seat find, bookmarks, AI, WAQI/GBFS, landing-page “Open Web Twin”, AWS publish.

---

## Timeline

### 0. What is the plan? — brief was design-only and wrong about where it lives

**Ask.** Read `LIGHTWEIGHT_WEB_TWIN.md`. What is the plan right now?

**Answer (accurate then).** Design only. Status *design only* — not implemented in the research repo. The text still said a **separate product / other machine / other repo**, Phase 0 hosting **Azure Static Web Apps**. Architecture already locked: Mapbox city, Cesium globe, SVG indoor, task parity not pixel parity, first slice CMS → pins → media → share.

**Failed as written.** “Copy this file to another repo” and Azure hosting were not the product-owner intent.

### 1. Same repo, `/web-twin` on landing CloudFront, new branch — shipped

**Ask.** It lives in **this** repo. Create branch `DEV-LIGHTWEIGHT`. Document same AWS environment as the landing page, route `/web-twin`. Then start.

**Shipped.**

| Piece | What |
|---|---|
| Branch | `DEV-LIGHTWEIGHT` |
| Brief | Same-repo `web-twin/`; public URL `https://accesscity.cu-project.eu/web-twin/` |
| Phase 0 spine | Vite + React + TS, Mapbox Göteborg shell, settings language/theme, `goteverse.cu.userPrefs.v1`, deep links, skip-to-content / 44 px / Escape / focus trap / `prefers-reduced-motion` |
| AWS wiring (not applied) | Terraform uploads `web-twin/dist` to landing-page bucket prefix `web-twin/`; CloudFront `/web-twin*`; output `web_twin_url` |

**Failed / incomplete that hour.** Root `.env` had no `VITE_MAPBOX_TOKEN` → map fallback text. No “Open Web Twin” on the landing page (left as a design choice). Branch already contained unrelated speech/infra WIP.

### 2. No AWS deploy unless asked — shipped as a locked decision

**Ask.** From here on, do not deploy to AWS except on a separate request.

**Shipped.** Brief decision 9 + `web-twin/README.md`. Local `npm run dev` / `npm run build` only. Terraform stays in-repo; `terraform apply` / S3 / CloudFront is a separate ask.

**Held for the rest of the chat.** Broker `/shares` code and media/CMS proxies were local or in-repo only.

### 3. What next? Cesium? — plan succeeded; Cesium not built

**Ask.** How do we continue? We have Mapbox — can Cesium be used, or even combined?

**Answer that stuck.** Not Mapbox **or** Cesium. Same WGS84 state, **not** one WebGL. Map = city; Globe = Cesium fly-in then handoff to Mapbox (CU Space → bird-eye idea). Do **not** stack two WebGLs, do not make Cesium the city map, do not make Mapbox the globe. Globe is **Phase 3**.

**User.** Continue as proposed (Phase 1 first).

**Not built.** No Cesium plugin, no `?mode=globe`, no fly-in. That is a later chat / phase, not a failure of the architecture answer.

### 4. Phase 1 CMS + pins + media + share — shipped after several runtime failures

**Ask.** Continue development the proposed way.

**Shipped (demo path).** Catalog + event picker (enabled only, Horse Show default). Pins on Mapbox and venue SVG. POI sheet. 360 player. Prefs share (first as a thin copy-link).

**Failed, then fixed**

| Failure | Cause | Fix |
|---|---|---|
| Catalog stuck on “Loading” | Saving prefs retriggered `GET /events` | Stop the refetch loop |
| 360 black sphere | CloudFront media has **no CORS** for `localhost`; WebGL cannot sample the video | Vite `/media-proxy`; `/cms-api` for the same reason |
| Map only ~300 px tall | Status row unmounts; CSS grid `1fr` row collapses | Layout so the map keeps the leftover height |
| Pin clicks flaky | Race with style/source | Later first-paint work (item 16) |

**Local proxies that stayed.** `/cms-api`, `/media-proxy`. First share used in-memory `/share-api` — that **failed the handshake** (item 7).

**Not claimed.** Spatial audio as Omnitone FOA (filters listed the kind; playback was not the CU overlay). Seat / route still missing vs the brief success metric.

### 5. Videobook chapter scrub — shipped

**Ask.** First gap: opening a video/videobook has no chapter scrub like the Omniverse solution.

**Cause.** Twin played raw `<video controls>`. CU uses CMS chapter list (Queues, Tickets, …).

**Shipped.** Same CMS chapters: list, timeline dots, Previous / Next, left/right arrows. Click seeks and playback continues. Verified **Biljetter → 00:31** on Arrival & Security.

**Not a gap.** 360 clips (Horse jumping, …) have **no** chapters in CMS, so they correctly have no chapter UI.

### 6. Find on map filters — shipped, then the defaults were wrong twice

**Ask.** Next: filters to limit what is shown.

**First cut (CU copy).** Default **toilets only** (14 Horse Show pins) so the map is not full. Empty selection = **show all** (CU “Clear filter”). Same filter on Map and Venue. Categories: toilets + subtypes, quiet, exits, kiosk, ticket, elevator, video, 360, spatial.

**Failed UX.** Dialog overflowed the backdrop (body did not shrink) — fixed.

**Also shipped.** Kiosk / ticket / elevator rows as pins (not toilets-only CMS).

**Wrong product copy (later the same hour).** User asked for “all markers visible by default.” Agent applied **CU empty-filter = show all**. User: the opposite — **nothing checked → nothing shown; everything must be ticked.** See items 15–16.

### 7. Share button “does nothing” — product miss, then handshake rewrite

**Ask.** How does share work? The button does nothing. Who is it for? What is shared? How do I use it? How does Omniverse do it? Why can’t Twin be the same?

**What the first button actually did.** Clipboard copy of a `?share=<id>` prefs snapshot (language, theme, text size, selected event). Not pins, not media, not filters. No inbox, no feed, no automatic send. Success text was easy to miss; same-window open looks like a no-op because prefs are already applied.

**Failed handshake.**

| Twin (then) | CU |
|---|---|
| Vite `/share-api` **in-memory** | AWS broker `POST/GET /shares` + DynamoDB |
| Silent copy | Export modal: description, 24 h / 7 d / 30 d, SMS / WhatsApp / email / Messenger / copy |
| Apply immediately | Accept / decline |
| Thin prefs only | `SettingsBundleV1` + optional world + bookmarks |

Restart Vite, another machine, or a phone → id dead. Published broker returned **404** on `/shares` that afternoon.

**User rule (locked here, still the parent invariant).** Never ship a Twin capability that cannot exist in CU. Lift what CU already has as widely as the browser allows. A thinner slice is a **gap**, not a different product.

**Clarified later the same hour (item 10).** “New feature” = new backend/API/contract that would not work between CU and Twin. Frontend QoL may differ.

### 8. Share lift onto AWS CU contract — shipped in the client; live API still 404

**Ask.** Do not change CU. Use the existing AWS share backend as widely as Twin can. Make the flow as close to CU as possible.

**Shipped (client).** Drop in-memory `/share-api` from the product path. `VITE_SHARE_API_ENDPOINT`. Same bundle `v: 1`. Export: expiry + CU channel copy (bookmarks disabled — Twin had none). Import: accept/decline; merge overlapping prefs; ignore `world`. Same DynamoDB id is meant to open on CU `/?share=` and Twin `/web-twin/?share=`.

**In-repo broker.** `POST/GET /shares` sketched on `lambda/broker` so the **existing** CU contract could be served. **Not deployed.** Copy still returned **Not found** in this environment. If production CU export works, the same id should open in Twin; if CU also 404s, the broker needs an explicit deploy (never done in this chat).

**Still a gap.** Bookmarks. Live round-trip against a healthy `/shares`. Figma channel icons (copy + CU i18n strings were enough for the core).

### 9. Toilet `restroom_x` + “Toilet” — shipped (CU titles + sheet)

**Ask.** Markers only show `restroom_x` and “Toilet”. CMS has more, right?

**Cause.** CMS `name` is an authoring id. CU titles come from flags (`poiLocalizedTitle.ts`). Sheet: fee, accessible, cleaning, seats. Changing table is **filter-only**, not a sheet row. Nested metadata merge like Kit `normalize_toilet_metadata`. Ignore CMS name for toilet / kiosk / ticket / exit.

**Shipped.** Horse Show damtoalett sheet: **Damtoalett**, Gratis, Rullstolsanpassad Nej, En gång per dag, 3 toalettstolar — not `restroom_13`. i18n `search.*` lifted from CU (sv lowercase “tillgänglig toalett” / “nödutgång”).

### 10. Handshake vs QoL — first answer blocked venue zoom; user corrected the rule

**Ask.** Can the venue map be zoomable?

**Wrong first answer.** No: CU schematic is a fixed Figma SVG, and Twin must not grow a capability CU lacks.

**User.** New **functionality** ≠ new **feature**. A new feature is e.g. a private API that would not work between the two. QoL does not have to match. The only bar: **no new backends**; frontend may be creative.

**Shipped.** Rule + brief decision 10 rewritten. Venue zoom: `+`/`−`, wheel at cursor, pinch, drag when zoom > 1×, keyboard `+`/`−`/arrows/`0`, pins stay 44 px. Cannot zoom out below 1×. Verified sheet still opened at scale 1.5625.

This is the same afternoon’s second handshake rewrite (after “never invent Twin-only backends”).

### 11. Map ↔ venue transition — shipped with a known visual limit

**Ask.** Smooth transition map → venue and back. If far away, descend so they blend; reverse on the way out.

**Shipped.** Keep the map mounted. Map→venue: fly pitched close-up, fade SVG on. Venue→map: fade schematic, fly out. `prefers-reduced-motion` skips fly.

**Limit (not a bug).** The Figma schematic is **not** georeferenced on the satellite. Blend is camera + crossfade, not a perfect overlay.

### 12. 3D buildings — shipped as Mapbox Standard, not Omniverse

**Ask.** Can we show 3D models of the buildings?

**Shipped.** Mapbox Standard `show3dObjects`, theme `day`/`night`, pitched city camera. No new backend.

**Not claimed.** Omniverse USD in the browser. Skandinavium is **OSM massing**, not the Kit twin. A later “real hall” would be glTF/splat/extract — later chats, not this one.

### 13. Default city camera farther — shipped

**Ask.** Starting camera is too close to Scandinavium. Stay near it, but a bit farther.

**Shipped.** `CITY_MAP_CAMERA.zoom` **16.15 → 15.35**. Ullevi / Korsvägen readable. Approach / venue landing zoom unchanged (17.75).

### 14. POI clustering — shipped on the city map only

**Ask.** All POIs are in too small a pile. If many are that close, show one translucent marker; click zooms until they separate.

**Shipped.** Mapbox GeoJSON cluster: one translucent button (count + `map.cluster` aria-label, e.g. “13 platser”). Click → `getClusterExpansionZoom` + `easeTo`. Invisible circle layers so `querySourceFeatures` works. i18n en/sv/fr/es.

**Not clustered.** Venue schematic (pins already separated in the drawing).

**Later bug.** Cluster HTML markers did not paint until a filter toggle (item 16).

### 15. Filter default “all visible” — CU empty-filter was the wrong tool

**Ask.** Default to all markers visible.

**Wrong first cut.** Empty `PinFilterState` + CU “Clear filter = show all.”

**User.** Opposite. Nothing shows. Empty selection must show **nothing**. Everything must be **checked**.

**Shipped.** `DEFAULT_PIN_FILTER` all categories `true`. `pinMatchesFilter` does **not** treat inactive/empty as show-all. Clear filter copies `DEFAULT_PIN_FILTER`.

CU still uses empty = all / default toilets-only. Twin QoL on purpose (item 10). Do not “fix” Twin back to CU empty-filter.

### 16. Toilet subtypes unchecked + markers missing until one toggle — shipped

**Ask.** Toilet **subcategories** are not checked by default. Also: **no marker renders** until a filter is turned off once.

**Cause (subtypes).** `toiletTypes: []` with parent toilets on. First CU-like UI treated “all subtypes off” as “all toilets.” After checked-is-truth, empty subtypes hid or confused the checkboxes.

**Cause (first paint).** After empty = hide, `useState(DEFAULT_PIN_FILTER)` could still be a stale empty object from HMR. Independently, MapView added the cluster source then `querySourceFeatures` immediately (empty) and waited for one `render`, which often did not fire until interaction.

**Shipped.**

| Piece | What |
|---|---|
| Default | `toiletTypes: [...TOILET_FILTER_KEYS]` (unisex, men, accessible, women, baby) |
| Match | All subtypes (or parent on + empty types) → all toilets, including untyped rows. Subset → union of flags |
| Dialog | Turning toilets on checks all subtype keys; off clears them |
| Paint | `paint()` on `style.load`, `sourcedata` (`sourceId === POI_SOURCE_ID`), and `idle`; `mapEpoch` after map construct so pin effects re-run when the map exists |

**Verified (browser).** Hard-reload: cluster “50 platser” without touching filters. Hitta på kartan: toilets + all five subtypes checked; status “50 bekvämligheter på kartan.”

---

## Failures / gaps that stayed at end of chat

- **Cesium globe** — designed, not implemented.
- **Wayfinding / seat / bookmarks / AI / open data** — Phase 2–3; other chats.
- **AWS publish** — forbidden unless asked; not asked.
- **Landing “Open Web Twin”** — not added.
- **Live share round-trip** — client on CU contract; broker `/shares` 404 in this environment; no deploy.
- **Spatial audio** — kind filter + pin only here; not CU Omnitone FOA overlay.
- **Venue schematic vs satellite** — fade, not a georeferenced overlay.
- **Skandinavium 3D** — Mapbox OSM, not the digital twin.
- **Handshake was misread twice** — (1) in-memory share as “good enough”; (2) forbidding venue zoom because CU cannot zoom. Both corrected in-session.

---

## Key files (this chat)

| Area | Path |
|---|---|
| Brief | `LIGHTWEIGHT_WEB_TWIN.md` |
| Rule | `.cursor/rules/topics/web-twin.mdc` |
| App | `web-twin/src/app/App.tsx` |
| Map | `web-twin/src/features/map/MapView.tsx`, `ModeStage.tsx`, `mapCameras.ts`, `mapStyle.ts`, `poiMapSource.ts` |
| Venue | `web-twin/src/features/venue/VenueView.tsx`, `useVenueMapViewport.ts` |
| CMS / pins | `web-twin/src/features/cms/*`, `web-twin/src/services/cmsRows.ts`, `poiLocalizedTitle.ts`, `pinFilter.ts` |
| Share | `web-twin/src/services/settingsBundle/*`, `web-twin/src/features/settings/*` |
| Media | `web-twin/src/features/immersive/*`, `web-twin/vite.media-proxy.ts` |
| i18n | `web-twin/src/i18n/locales/{en,sv,fr,es}.json` |
| Hosting wiring | `infra/aws-pixel-streaming` CloudFront `/web-twin*` (not applied) |

---

## Do not (lessons from this chat)

- Put Web Twin in a second Git repo or on Azure Static Web Apps — it is `web-twin/` on landing CloudFront `/web-twin`.
- `terraform apply` / S3 / CloudFront publish unless that message asks.
- Invent a Twin-only share API (in-memory `/share-api` failed the CU handshake).
- Treat Twin Find-on-map like CU (`empty = show all`, default toilets-only). Checked = source of truth.
- Use CMS `name` (`restroom_01`) as the pin title.
- Wait for a single Mapbox `render` before drawing cluster HTML markers.
- Stack Mapbox + Cesium WebGL, or substitute Cesium for the city map.
- Equate Mapbox Standard buildings with the Omniverse Scandinavium.
- Edit CU / Kit so Twin can exist (not done here; later splat-capture incident made it explicit).
