# Web Twin arena mesh extract (2026-09-11 → 2026-09-12)

Session log for how the indoor 3D bowl got geometry — successes **and** failures. Product invariants live in `.cursor/rules/topics/web-twin-venue-bowl.mdc`. GATE alignment is a **later** log: [`GATE_WAYFINDING_ALIGNMENT.md`](./GATE_WAYFINDING_ALIGNMENT.md).

**Goal.** Make the Web Twin venue read as Scandinavium (and later support indoor wayfinding) **without** Kit at runtime and **without** editing CU.

**Outcome.** Instanced CU chairs + extracted CU shell (bowl, then foyer/corridors). Indoor follow is first-person at CU `cameraHeight` (125 cm eye). Gaussian splat is **not** the wow path.

---

## Current product behaviour

- Indoor default: Three.js **InstancedMesh** chairs (ArenaSeatV2 Down, orange upper / white lower) plus `arena_shell.bin` (linoleum, floors, walls, stairs, railings, foyer/extension/mezz/basement).
- Seat IDs: `seats_lookup.json` / `seat_hierarchy.json` (same as CU). SVG schematic never replaces IDs.
- Units: USD cm (`metersPerUnit = 0.01`) → Three.js metres. `/World/Skandinavium` translate + yaw **−82.43871°**.
- Movement: **no WASD**. Plan a path, then follow (later sessions added RouteBar **Start navigation**).
- Optional foyer splat (`VITE_FOYER_SPLAT_URL`) may still load **behind** chairs. It is not the seat source and not the wow strategy.
- Regen chairs: `python3 web-twin/scripts/extract_cu_chairs.py`
- Regen shell: `python3 web-twin/scripts/extract_cu_arena.py` (needs `usdcat`; Nucleus tree under `kit-app-template-main/source/data/nucleus/skandinavium/`)

---

## Timeline

### 0. Ask — 3D wow from the CU Scandinavium, not a 2D floorplan

Indoor Web Twin was the same Figma SVG as CU Venue map. The product brief (`LIGHTWEIGHT_WEB_TWIN.md`) still said indoor default = schematic and 3D = momentary splat/glTF rooms.

**Wrong first answer (planning only).** “Keep SVG as default — it is the only surface where wayfinding, pins, a11y and the CMS contract already work.”

**User.** That is false. SVG is not the contract. Wow was the point of asking about Gaussian splat. CMS coords include **height**; Find my seat is practically impossible on a 2D map (bowl rows stack in Y; parkett / upper / toilets overlap in XZ).

**Kept.** Seat identity stays in lookup JSON. No WASD — point-and-click only, now and always.

### 1. Seat point cloud + Find my seat + click-to-go — succeeded as function, not as wow

**Shipped.** Three.js bowl from `seats_lookup.json` XYZ, Find my seat sheet, lemon path, follow camera. SVG stayed behind **Venue map**. Deep link `?mode=venue&seat=` look-at fly.

**User.** Fine as a start, but the original ask was an arena that **looks like** Scandinavium, and end-game walking in the corridors — not just seat dots.

### 2. Splice splat capture into CU/Kit — process failure, then rolled back

**Tried (forbidden).** `younite.splat_view_capture_extension` under `kit-app-template-main/source/extensions/`, enabled from `younite.usd_viewer_streaming_dev.kit`, launched via existing `startstream.bat` (**Window → Younite → Capture foyer splat views**).

**User.** Handshake is CU → Twin, never the reverse. **Never edit CU** / existing Kit / `startstream.bat`. A new helper that must run while Twin exists is OK **only** as new files + a fully separate launch.

**Fix.** Moved capture to `web-twin/kit-capture/` + sibling `startstream_splat_capture.bat` (`--ext-folder`, `--enable`). Streaming `.kit` / `startstream.bat` / `web-viewer-sample-main` untouched. Capture notes: [`FOYER_SPLAT.md`](./FOYER_SPLAT.md).

This is the incident that made “never edit CU for Web Twin” explicit in `web-twin.mdc` and `project-base.mdc`.

### 3. Gaussian splat wow — visual failure

Windows Kit box ran the separate capture a long time. Result: **karmaiseva**. CAD / RTX stills are texture-poor; they do not read as a stadium.

**Also not viable**

- COLMAP as pose source (we already know camera poses).
- Stadium **light** LOD (deactivates interiors + `seats_instanced`) — capture must be **full** LOD, and even then stills failed.
- NuRec / OmniNuRecVolumeAPI in Composer (`platform-restrictions.mdc`).
- Full stadium glTF dump (known NVIDIA-scale failure).
- Exploded chair payloads **~3.27 GB** (`NS_Orange_Arena_Chairs*`). Do not export those.

**Decision.** Splat is the **wrong wow path**. Keep the overlay optional; do not invent CMS `kind: splat`. Next research: reuse what CU actually draws at runtime.

Mac cannot capture or train (needs Kit RTX + CUDA). Mac only views Web Twin.

### 4. CU chair instancing — succeeded (the wow path)

**Fact.** CU runtime does **not** draw the 3.27 GB chair payloads. It uses a PointInstancer: prototypes in `kit-app-template-main/source/data/Assets/Seats/seats_instanced.usda` (`ChairOrangeDown` / `ChairWhiteDown`, ~1062 tris each).

**Shipped**

- `extract_cu_chairs.py` reads that USDA + seat JSON **read-only**.
- Writes `chair_down.json` (~491 KB) and `seat_orient.json` (13618 seats).
- Mesh: authored Z-up cm → baked **Rx(−90)** → `* 0.01` metres.
- World yaw = Skandinavium Y (−82.43871°) + CAD rotation + **180°** (`ROTATION_OFFSET` / `CHAIR_YAW_OFFSET_DEG`).
- Two `InstancedMesh`es in `useSeatBowl.ts`, mesh picking `instanceId` → `userData.seatIds`.
- Orange = upper; white = `lower` / `lower2` / `extra_lower` / `parkett`.

**QA.** `?mode=venue` — bowl reads as Scandinavium. Find my seat A-4-15 click-to-go worked. Follow was still third-person and tight on the player.

**User.** “Tämähän näyttää loistavalta.” Same pattern for floors and walls. “Tämä on oikea tie.”

### 5. Bowl envelope (floors, linoleum, walls, railings) — succeeded

Local Nucleus `skandinavium` ≈ 4.13 GB / 6508 files. Mac has `/usr/bin/usdcat` (no `pxr` Python).

**Shipped.** `extract_cu_arena.py` parses `Skandinavium.usda` xforms, `usdcat`s `*_payload.usdc`, applies Skandinavium translate+yaw, writes `web-twin/public/venue/arena_shell.bin` (ACSH) + `arena_shell.json`. First pass (bowl only): linoleum ~26k tris, floor, walls, railings ~223k tris, **~7.7 MB** bin. Skip chairs, trees, glass, Unreal clutter.

**Failed: Vite `?url` fetch of the `.bin`**

- `import shellUrl from './data/arena_shell.bin?url'` then `fetch(shellUrl)` returned **~300 bytes** (JS module wrapper), not 7.7 MB. Parse failed silently (`catch (() => undefined)`).
- Direct `curl` of the raw path sometimes served the file; the page fetch did not.
- **Fix.** Serve from `web-twin/public/venue/arena_shell.bin` (`${BASE_URL}venue/arena_shell.bin`). Do not put the binary under `src/` as a Vite module.

### 6. Corridors / foyer / extension / mezz / basement — succeeded (heavy)

**Ask.** Build as much of the arena as possible so wayfinding has geometry, including corridors.

**Shipped**

- Broader `WALK_KEYS` (Floor, Wall, Stair, Railing, Linoleum, Carpet, Door, Ceiling, Facade, …).
- Still skip chairs, raster, handles, espresso, glass, trees, Gothia context, `Ground_Scand`.
- ~1320 prims / ~1249 unique payloads → **~38.6 MB** bin (wall ~719k tris, railing ~438k, concrete ~255k, corridor floors ~34k).
- Bounds grew in Z (~−81 … +105 m) so overview camera uses shell∪seat AABB (`VENUE_CENTER` / `VENUE_SPAN`).
- Overview then reads as a full oval plus the aula/extension massing.

**Not ingested.** Glass facades, trees, 128 MB exterior ground, 3.27 GB chairs, foyer props.

**Later (other session).** Ice-oval linoleum was misaligned (chairs on ice, askew ramps) — clipped in extract; 13 `Trappa_nedre_parkett*` stairs added from git `ArenaStairs.usdc`. See GATE log.

### 7. Third-person follow in the ceiling — failed as UX

After corridors existed, follow still used a chase camera: **7.5 m behind, 3.6 m up**. Corridor storey height is ~2.5–3.5 m → camera sat **in the slab/ceiling**. Screenshot: brown carpet + grey wall filling the view, lemon path missing.

Y lerp origin→dest (entrance ~22.9 m vs upper seats) also cuts through floors; that is a GATE/drape problem, not solved in this extract session.

### 8. Indoor first-person — succeeded, then blanked the app, then restored

**Ask.** Switch indoor navigation to first person — “nyt kuljetaan katossa.”

**Shipped (camera)**

- Follow: camera at `pose.y + eyeHeightM`, look along bearing (~9 m). Eye = CU prefs `cameraHeight` (default **125 cm**, 1m70).
- FOV 68 / near 0.12 while following; overview FOV 50 / near 0.45.
- Hide player cone while following (you would see it in FP).
- Orbit still off while following. **No WASD.**

**Failed: two accidental breaks that left a blank page** (`#root` empty, only skip-to-content)

1. `SeatBowlCanvas.tsx`: replacing the `CmsPin` type import with `readCuUserPrefs` → `CmsPin` undefined → module crash.
2. `useSeatBowl.ts`: FOV/near constants **overwrote** `FLY_MS`, `CLICK_PX`, `HIGHLIGHT_YELLOW` → `tsc` errors, Vite failed to load the bowl module, **whole SPA failed to mount** (Venue is imported from App).

User: “ei toimi enää ollenkaan.”

**Fix.** Restore `CmsPin` import and the three constants. App + FP corridor view came back (lemon path on the floor, doors ahead, ceiling above — not inside the slab).

---

## Extract rules (do not re-learn the hard way)

- **Never edit CU for Web Twin.** New files only under `web-twin/` (+ optional separate Kit overlay + sibling `.bat`). Never splice Twin tooling into streaming `.kit` / `startstream.bat` / `web-viewer-sample-main`.
- **Do not export** `NS_Orange_Arena_Chairs*` / exploded bleacher chairs. Use `seats_instanced` prototypes.
- **Do not** `import` large `.bin` via Vite `?url` under `src/`. Put runtime geometry in `web-twin/public/venue/`.
- Chair mesh is Z-up; Unreal arena payloads in `Skandinavium.usda` are already Y-up cm. Do not apply chair `Rx(−90)` to linoleum/floors.
- World frame is always `/World/Skandinavium` translate + yaw, then `* 0.01`.
- First-person eye height is CU `cameraHeight` cm, not “label metres” (`cu-camera-height.mdc`).
- When adding constants next to camera code, **do not delete** `HIGHLIGHT_YELLOW` / `CLICK_PX` / `FLY_MS`.
- SVG is not the indoor contract. Seat/CMS XYZ is. Do not argue “keep SVG as the only surface.”
- **No WASD.** Point-and-click / Start navigation only.

---

## File map

| Path | Role |
|------|------|
| `web-twin/scripts/extract_cu_chairs.py` | Chair Down mesh + yaw sidecar |
| `web-twin/scripts/extract_cu_arena.py` | Shell + later `floor_heights.bin` |
| `web-twin/src/features/venue/seats/data/chair_down.json` | Chair prototypes |
| `web-twin/src/features/venue/seats/data/seat_orient.json` | Per-seat yaw + family |
| `web-twin/src/features/venue/seats/data/arena_shell.json` | Group stats / AABB |
| `web-twin/public/venue/arena_shell.bin` | Merged shell (ACSH) |
| `web-twin/src/features/venue/seats/useSeatBowl.ts` | Lights, chairs, shell, FP follow |
| `web-twin/src/features/venue/seats/arenaShell.ts` | Fetch/parse bin + materials |
| `web-twin/kit-capture/` + `startstream_splat_capture.bat` | Unused wow path; keep for optional overlay |
