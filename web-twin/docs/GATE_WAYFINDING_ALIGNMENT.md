# GATE indoor wayfinding alignment (2026-09-12)

Session log for Web Twin venue navigation vs [GATE wayfinding](https://citylab.gate-ai.eu/wayfinding/). Product invariants live in `.cursor/rules/topics/web-twin-venue-bowl.mdc`. This file is the lab notebook: what we tried, what failed, what shipped. Predecessors: [`MAPBOX_WALK_CHROME.md`](./MAPBOX_WALK_CHROME.md) (10 Sep street walk + GATE notes only), [`WAYFINDING_LITE.md`](./WAYFINDING_LITE.md) (10 Sep map Get directions, Mapbox-through-walls, first `/route` stitch). Mesh extract (splat fail → chairs → shell → first-person): [`ARENA_MESH_EXTRACT.md`](./ARENA_MESH_EXTRACT.md).

**Goal.** Draw GATE’s indoor graph on the Twin bowl the same way GATE’s own USDA viewer does, without a Twin-side NavMesh, so remaining bugs can be reported to GATE instead of patched locally.

**Outcome.** The node map and lemon path sit on Twin chairs after a seat-fitted Helmert (`TwinY ≈ 1.007·z + 17.65 m`). Product UI no longer shows the research overlay. Player spawn is CMS `avatar|npc` if present, else CU `PlayerSpawnPoint_01`.

Web Twin only. CU / Kit / `web-viewer-sample-main` were not edited.

---

## Current product behaviour

- Indoor movement: plan a path, wait, then RouteBar **Start navigation**. No WASD.
- Indoor XZ + topology: GATE `POST /shortest-path` with `start_node` / `end_node` on **enriched** topology. Polyline is USDA `path_nodes` looked up in `gate_nodes_enriched.bin`, converted with the seat Helmert, then to lon/lat for the existing follow pipe. Plaza / linoleum start snaps to the **aula** band (GATE z 6.2–8, FOAJÉ ~6.42), not the mezzanine walkway (~8.55, e.g. node 13678).
- `/route` (lat/lon) is fallback only.
- Y: GATE node `z` through the Helmert, not floor-grid drape. `?gateZ=0` restores origin→dest Y lerp drape.
- Player spawn: CMS `kind: avatar|npc` stadium-cm placement (Saga preferred), else CU `PlayerSpawnPoint_01`.
- Research UI: `?gateDebug=1` (pose panel + node map + calib sliders). `?gateNode=455` FOAJÉ spawn.

---

## Timeline (same day)

### 1. Start navigation vs auto-follow

**Ask.** Get directions / Find my seat / bowl click must show the lemon path first; walking starts only on **Start navigation**.

**Shipped.** RouteBar wait + Start. Orbit stays on until Start.

### 2. Chairs on the ice; ramps askew

**Ask.** Some chairs overlap the rink. Ramps on both sides sit at an angle (tractor-cleaning sound on one, entry on the other).

**Cause.** Ice-oval linoleum meshes were misaligned; extract included them as walkable/shell.

**Fix.** Clip ice-oval linoleum in `extract_cu_arena.py`, then add the 13 `Trappa_nedre_parkett*` stairs from git `ArenaStairs.usdc`. Regen: `python3 web-twin/scripts/extract_cu_arena.py`.

### 3. Path through walls and floors

**Ask.** Does the route come from GATE? Can it at least follow floors?

**Fact.** GATE returns lon/lat waypoints. Twin dropped `z` and lerped Y origin→dest, so the tube cut through slabs.

**Failed local patch.** `floor_heights.bin` drape: keep GATE XZ, snap Y (and sometimes XZ ≤2.4 m) onto walkable shell cells. Stopped vertical cuts through floors, but:

- XZ through walls stayed GATE’s coarse graph.
- Later **6 m XZ pull** onto outdoor cells yanked indoor routes into the **yard**. Reverted. Do not re-enable.

### 4. Arrive camera + next start

**Ask.** Recenter on the player at arrival. Next plan must start here, not at the front door.

**Cause.** Follow left first-person; GATE start used the door if the player was >50 m from it.

**Shipped.** Orbit pulls back onto the cone. Indoor plans start from current pose. Follow prepends current pose.

### 5. Empirical GATE `z` (research)

**Ask.** Use GATE `z` anyway; we want to report gaps to GATE rather than invent a Twin router.

GATE `z` is RH2000-ish metres, not Twin Y. First mapping attempts:

| Mapping | What happened |
|---|---|
| Drop `z`, lerp Twin Y | Cuts through floors |
| Floor-grid drape | Floors OK-ish; walls still GATE; later yard yank |
| `Y/100+35` ellipsoid | Snaps to the wrong subgraph (~72 m) |
| Foyer `z*100+1340`, parkett `z*100+1699.86` (CU city-tile bridge), bowl `z≥35 → (z-35)*100` | Foyer looked plausible; **stretched the bowl** (see § Helmer) |

User: GATE `z` felt better than Twin drape; Twin model sat too high — lift the path, don’t invent a big new mapper.

### 6. Preview + distance

**Ask.** Show the path, not only a dest pin. Show distance, not only duration.

**Shipped.** Lemon tube from waypoints. RouteBar uses GATE `path_length` when shortest-path answers.

### 7. Start pose vs GATE

**Ask.** Is the player pose what GATE expects?

**No.** Twin sent lon/lat + a guessed RH2000 `z`. GATE `/resolve-node` snaps within ~50 m, often to the **wrong floor**. Last hop was a vertical climb through a slab. Foyer `z=8.35` treated as parkett became a ~4 m Twin hop.

**Failed fix.** Piecewise RH2000 (foyer lift vs city-tile bridge) reduced some hops but left the bowl underground and stretched (next sections).

### 8. Debug overlay

**Ask.** Show “me now” vs “what GATE used”. First hop jumped a floor.

**Shipped.** GATE pose panel (later opt-in `?gateDebug=1`): player lon/lat/Y, sent `z`, snap nodes, path z range, dest ΔXZ, heading. Copy-report for GATE.

**Follow-on bugs the overlay exposed**

- First vertex jumped a floor because follow prepended the player and the sampler dropped tiny XY steps that were actually **vertical hops**. Fix: keep hops with `ΔY ≥ 0.5 m` even when XY `< 0.05 m`.
- Calib sliders refit the orbit every tick (fit key used transformed XYZ). Fix: fit key = `pinId` + waypoint count.
- Auto XZ drape → yard. Fix: revert pull; default raw GATE polyline.

### 9. Manual calib knobs

**Ask.** After the yard yank, give sliders + numbers to report.

**Shipped.** Session-only yaw CW, east/north m, Y cm (`gateCalib.ts`). Not a CU prefs/share key. Camera locked during edit.

### 10. Temporary FOAJÉ spawn

**Ask.** Spawn at GATE Node_11977 / `_node_number` **455** / `node_id` 10560148, z 7.9.

**Miss.** First change only moved the GATE start request; the cone stayed at the outdoor door.

**Fix.** Move the cone too (`gateFoyerStartPose`). Later removed as default (see § Spawn restore).

### 11. Enriched vs Original

**Ask.** GATE’s viewer only works with **Enriched topology**. Original is disconnected for the same seats.

**Numbers (P-35-5).** Enriched 455→3424: 94 m (`path_length` 93.7). Original 455→3424: 404 (disconnected). Twin default = enriched.

### 12. Twin ≠ GATE viewer (the real bug)

GATE viewer never calls `/route`. It does `POST /shortest-path` with `start_node` / `end_node` and draws USDA local Points/BasisCurves.

Twin was sending lat/lon `/shortest-path` or `/route` and converting through Cesium ENU + piecewise RH2000. Same graph on paper, different polyline in Twin.

**Shipped pipeline**

1. Foyer (if near GATE_FOYER) → node **455**.
2. Dest `seat:P-35-5` → GATE seat node **3424** (bin seat index).
3. `POST /shortest-path` `{ start_node, end_node, model: enriched }`.
4. Look up `path_nodes` in `gate_nodes_{enriched|original}.bin`.
5. Local XYZ → Twin (now Helmert; was WGS84 + piecewise Y).

Fallback: lat/lon `/shortest-path`, then `/route`.

### 13. GATE node map as a Twin layer

**Ask.** Same USDA node/edge overlay as [GATE’s viewer](https://citylab.gate-ai.eu/wayfinding/).

**Shipped.** `extract_gate_nodes.py` packs Points + BasisCurves (v2 bin). Overlay: coloured `LineSegments` + `Points`. Enriched: 18 642 nodes, 24 669 edges. Original: 12 361 nodes, 11 251 edges. Hidden while following. Product default: off (`?gateDebug=1` to show).

### 14. Bowl underground / floating top (the Y bug)

**Ask (screenshot).** GATE node-net **top** sat at Twin model **bottom**. Bowl went underground. Dropping the graph so lowest seats match left the highest GATE nodes floating.

**Cause.** Piecewise Y, not a real scale mismatch.

Matching **11 580** seat IDs (enriched GATE `z` vs Twin `seats_lookup.json` Y):

| | GATE z (m) | Twin Y (m) |
|---|---|---|
| Lowest seats (A-0-*) | 4.59 | 22.21 |
| Highest seats (S-39-*) | 21.99 | 39.74 |
| Span | 17.40 | 17.53 |
| Twin/GATE span ratio | | **1.0076** |

Linear fit: **`TwinY = 1.0071 · GATEz + 17.645`** (Y rms **0.11 m**, 3D rms **0.14 m**).

Old piecewise on the same seats: low 17.99 m vs Twin 22.21 m (GATE top ≈ Twin bottom). Converted span **21.0 m** vs Twin **17.53 m** — extra ~3.6 m from the `z=12` step (foyer +13.4 m vs parkett +17.0 m). Drop until lowest match → top floats ~3.5 m.

WGS84 XY for those seats was systematically ~**2.9 m** off. Seat XY Helmert: yaw **+0.40°**, scale **1.0034**, rms **8 cm**. Skandinavium yaw −82° is the wrong XY map for this overlay.

**Shipped.** `gateLocalToTwin.ts` runtime Helmert from GATE seats ∩ Twin chairs. Same transform for node map and lemon path. Original model: same XY, `yOffset ≈ 16.16` (GATE z ~1.48 m higher). Residual calib sliders still apply on top.

### 15. Debug UI off; spawn restored

**Ask.** Remove extra debug windows. Player back to CMS start, else CU.

**Shipped.** Overlay off unless `?gateDebug=1`. Spawn: CMS avatar/npc → else `PlayerSpawnPoint_01`. Venue enter no longer teleports to FOAJÉ.

---

## Failures (do not repeat)

1. **Drop GATE `z` and lerp Twin Y** — cuts floors.
2. **`Y/100+35` ellipsoid** — wrong subgraph.
3. **CU city-tile bridge + foyer lift piecewise** — bowl stretch; top = Twin bottom.
4. **6 m XZ pull onto `floor_heights.bin`** — routes into the yard.
5. **lat/lon `/route` as the primary draw** — not what GATE’s viewer draws.
6. **Original topology for indoor seats** — disconnected (455→3424 = 404).
7. **Move GATE start without moving the cone** — player stays at the door.
8. **Refit orbit from transformed path XYZ** — camera fights calib sliders.
9. **Sampler dropping sub-5 cm XY steps** — deletes real vertical hops.
10. **Default-on debug overlay / FOAJÉ spawn** — research, not product.

---

## Successes worth keeping

1. Plan then **Start navigation**.
2. Ice-oval clip + parkett stairs in the arena extract.
3. Arrive orbit + next start from current pose; prepend player; keep vertical hops.
4. Draw **shortest-path `path_nodes`** like GATE’s viewer; enriched default.
5. Seat Helmert local→Twin (~14 cm 3D rms on 11 580 chairs).
6. Packed USDA graph (`extract_gate_nodes.py`) for overlay + seat/node lookup.
7. Session calib sliders + copy-report behind `?gateDebug=1`.
8. CMS then CU `PlayerSpawnPoint_01` spawn.

---

## Numbers to send GATE (if they ask)

- Viewer: [https://citylab.gate-ai.eu/wayfinding/](https://citylab.gate-ai.eu/wayfinding/)
- API: [https://citylab.gate-ai.eu/wayfinding/api/docs](https://citylab.gate-ai.eu/wayfinding/api/docs)
- Twin proxy: `/gate-wayfinding/*` → `/wayfinding/api/*`
- FOAJÉ: `node_id` 10560148, `_node_number` **455**, USDA local ~(4270.525, −2270.852), original z 7.9 / enriched z 6.42
- Seat example: dest `P-35-5` → GATE node **3424**, 455→3424 ~94 m on enriched
- Twin ENU: +X east, −Z north, USD cm (`metersPerUnit = 0.01`)
- Helmert (enriched): yaw +0.40°, XY scale 1.0034, `TwinY = 1.0071 z + 17.645`, 11 580 pairs, rms 0.14 m
- Twin linoleum ~21.3 m vs fitted FOAJÉ node Twin Y ~24.1 m — foyer graph sits ~2.8 m above Twin floor after seat fit (GATE foyer z vs seat z ≠ Twin floor vs seats)

---

## Open (not bugs we will “fix” with another Y mapper)

- **Walls in plan.** GATE graph is coarser than the CU shell. Report to GATE; do not build a Twin indoor router.
- **Foyer vs parkett vertical.** After seat fit, FOAJÉ node is ~2.8 m above Twin linoleum. Bowl seats match; foyer walking surface may not.
- **Aula vs mezzanine start (14 Sep).** `/resolve-node` and XZ-nearest in the old 6.2–12 “foyer” band picked node **13678** (z 8.55, Twin Y ~26.3 m) on the walkway above the plaza. Spawn Twin Y ~22.4 m. Split: aula `z < 8`, mezzanine `8–12`.
- **Closed evac door (14 Sep).** After the aula snap, plaza start was aula fill **13809** (~33 m), next to `evac_connector` **68**. `withPlayerStart` drew a chord through that normally closed door. CU NavMesh has colliders there; Twin has no NavMesh. Plaza now starts at the CU front door `entrance_connector` (**#100**, `PlayerSpawnPoint_Entrance`), then GATE into the aula via the public ramp (nodes 17873–158). Inside ≤12 m of a non-evac aula node, keep current-pose start.
- **CMS player start.** No dedicated CMS spawn kind yet. Twin uses `avatar|npc` placement if present; otherwise CU `PlayerSpawnPoint_01`. Avatars are still mostly engine-side (`cms-rollout-roadmap.mdc`).
- **`/route` fallback** still uses GATE lon/lat (~3 m XY vs Helmert). Only if `path_nodes` lookup fails.

---

## Files

| File | Role |
|---|---|
| `web-twin/src/services/gateWayfinding.ts` | `/shortest-path`, spawn helpers, Y wrappers |
| `web-twin/src/services/gateLocalToTwin.ts` | Seat Helmert |
| `web-twin/src/services/gateNodes.ts` | Bin v2 loader, CBO local→WGS84 (fallback XY) |
| `web-twin/src/services/gateGraph.ts` | Three.js node/edge overlay |
| `web-twin/src/services/gateCalib.ts` | Session yaw/offset |
| `web-twin/src/services/cmsEntrance.ts` | CMS then CU spawn |
| `web-twin/src/features/navigation/GateDebugPanel.tsx` | `?gateDebug=1` |
| `web-twin/scripts/extract_gate_nodes.py` | USDA → `public/venue/gate_nodes_*.bin` |
| `web-twin/scripts/extract_cu_arena.py` | Shell + `floor_heights.bin` (`?gateZ=0` drape) |

Regen node bins: `python3 web-twin/scripts/extract_gate_nodes.py`.
