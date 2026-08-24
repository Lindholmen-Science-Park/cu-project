# H.264 profile (iOS Safari) — configure in `startstream_office_demo.bat`

## Symptom matrix (office internet demo)

| Client | Default (High, full res) | Profile 0 (Constrained Baseline) |
|--------|--------------------------|----------------------------------|
| PC / Android / Mac / **older iOS** | OK | — |
| **iOS 18+** (new iPad/iPhone) | Visible but **flickering** (historical) | **Black video** |
| **iOS 18+** after profile-0 test + revert | **Black** (strict decode / cached session) | — |

Root cause on **new iOS only**: Safari 18+ enforces **H.264 Level 3.1** (~1280×720 @ 30 fps) for
WebRTC hardware decode. Larger connect sizes from big iPad viewports exceed that level → decode
never starts (`videoWidth === 0`, black `#remote-video`). Other platforms and older iOS tolerate
Higher profile / level.

Profile `0` (Constrained Baseline via NVST) is a separate failure mode — **never use**.

## Active fixes

### Kit (`startstream_office_demo.bat`)

```bat
set "YOUNITE_H264_MAX_PROFILE=1"
```

Baseline profile — helps flicker once picture is visible; safe for PC/Android/Mac.

### Frontend (automatic on iOS 18+ only)

- Connect resolution capped to **1280×720** (`getStreamConnectResolution`)
- Connect fps **30** (`streamConnectFps`)
- Auto-reconnect if `videoWidth` stays 0 (clears poisoned NVST sessions)

Older iOS, desktop, and Android keep full resolution @ 60 fps.

## Stale Kit / Safari cache

1. `startstream_office_demo.bat` kills whatever listens on port **49100**
2. On the problem iPad: **Settings → Safari → Advanced → Website Data** → delete the demo host
   (or clear all website data once). Closing the tab alone is not always enough after profile experiments.

## Experiments (do not use 0)

| `YOUNITE_H264_MAX_PROFILE` | Notes |
|----------------------------|-------|
| *(unset)* | NVST High — flicker on iOS 18+, OK elsewhere |
| `1` | Baseline — **active** in office demo |
| `3` | High explicit — did not restore black iOS 18+ after profile-0 test |
| `0` | **BLACK on iPad — forbidden** |
