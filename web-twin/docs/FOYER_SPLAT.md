# Foyer Gaussian splat (Web Twin)

Visual layer only. Seat IDs stay in `seats_lookup.json`. No WASD. No NuRec in Composer (`platform-restrictions.mdc`). Capture is Kit **RTX screenshots + known camera poses**; train in the CUDA splat lab (no graphics interop).

**Outcome (2026-09-11).** RTX stills from this pipeline did not read as Scandinavium. Splat is **not** the indoor wow path — instanced CU chairs + extracted arena shell are. Keep this overlay optional. Log: [`ARENA_MESH_EXTRACT.md`](./ARENA_MESH_EXTRACT.md). First capture landed in streaming `.kit` / `startstream.bat`; that was rolled back. Use this separate overlay only.

**CU is not modified.** Do not add this overlay to `younite.usd_viewer_streaming_*.kit`, Composer `.kit`, `startstream.bat`, or `web-viewer-sample-main`. Handshake is CU → Web Twin. This capture is a **separate setup** under `web-twin/kit-capture/`.

## 1. Capture (separate Kit overlay)

On the Windows Kit box, **stop** the `startstream.bat` Kit window if it is holding port 49100. CU web can stay up. Then:

```bat
startstream_splat_capture.bat
```

That launches the **existing** streaming app with `--ext-folder web-twin\kit-capture` and `--enable younite.splat_view_capture_extension`. It does **not** build or start the CU frontend.

After `readyForPlayer`, capture starts by itself (`auto_capture`). Full LOD, first-person scene.

Optional: skip `repo.bat build` with `set YOUNITE_SKIP_BUILD=1`. Optional scene argument: `startstream_splat_capture.bat main_scene`.

If the Kit has a Script Editor (windowed session with this overlay already enabled):

```python
from younite.splat_view_capture_extension import start_foyer_capture
start_foyer_capture()  # or start_foyer_capture(r"D:\Dev\gaussian-splat-lab\input\foyer")
```

Or `web-twin/kit-capture/enable_in_script_editor.py`.

Override output with carb setting `/exts/younite.splat_view_capture_extension/output_dir`.

Default folder: `D:\Dev\gaussian-splat-lab\input\foyer` if that tree exists, else `~/goteverse_splat_capture/foyer`.

Writes:

- `images/frame_XXXX.png`
- `transforms.json` (nerfstudio, **metres**, Y-up, +X east, −Z north, OpenGL camera-to-world)
- `frame.md`

Do **not** run COLMAP. CAD walls are texture-poor; poses are exact.

Hide list during capture: player, Saga/Oliv/Vera, people agents. Stadium LOD is forced to `full`.

## 2. Train (splat lab)

On the Windows box with `D:\Dev\gaussian-splat-lab\`:

```bat
activate.bat
cd D:\Dev\gaussian-splat-lab\input\foyer
```

`transforms.json` must sit next to `images/`. Then, with the lab’s nerfstudio / gsplat:

```bat
ns-train splatfacto --data . --pipeline.model.camera-optimizer.mode off
```

(Exact flags follow the lab pin. **Do not** enable COLMAP dataparser — use `nerfstudio-data` / transforms.json.)

Export:

```bat
ns-export gaussian-splat --load-config outputs/<run>/config.yml --output-dir export
```

Copy `export/*.ply` (or convert to `.ksplat` with the SuperSplat / mkkellogg converter) to the SPA:

```text
web-twin/public/splats/foyer.ksplat
```

Those binaries are gitignored. CUDA-only train — no Omniverse `cudaInterop`.

## 3. Web Twin

In repo-root `.env`:

```
VITE_FOYER_SPLAT_URL=/splats/foyer.ksplat
```

Restart Vite. Venue bowl loads the splat **behind** seats/pins/path. If the URL is empty or the file 404s, the point cloud works as today.

Identity transform: train frame = bowl metres. Click-to-go camera is unchanged.

## Do not

- OmniNuRecVolumeAPI / `.usdz` NuRec in Composer
- Capture on stadium **light** LOD
- CMS `kind: splat` or a share/prefs key for this file
- AWS deploy unless asked
- Edit CU / Kit streaming `.kit` files, `startstream.bat`, or `web-viewer-sample-main` for this pipeline
