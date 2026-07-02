# Goteverse Web Frontend

React/TypeScript client for streaming the Goteverse Omniverse Kit app over WebRTC. The browser renders the Kit viewport and exchanges custom messages with the backend via a data channel.

In the monorepo this lives under `web-viewer-sample-main/` (forked from NVIDIA’s [web-viewer-sample](https://github.com/NVIDIA-Omniverse/web-viewer-sample)). **Normal development does not start this folder in isolation** — use the repo-root scripts, which build Kit and the frontend together:

```bat
startstream.bat          REM dev streaming profile (default scene: main_scene)
startstream_prod.bat     REM production streaming profile
```

Vite dev server: [http://localhost:5173](http://localhost:5173) (when started via the scripts above or `npm run dev` here).

---

## Table of Contents

- [Prerequisites](#prerequisites)
- [Quick start (standalone)](#quick-start-standalone)
- [Stream configuration](#stream-configuration)
- [Project layout](#project-layout)
- [Streaming and messaging](#streaming-and-messaging)
- [Build and lint](#build-and-lint)
- [Troubleshooting](#troubleshooting)
- [Upstream license](#upstream-license)

---

## Prerequisites

- Node.js ≥ 18 and npm ≥ 10 (see `package.json` `engines`)
- Chromium-based browser
- A running Goteverse Kit streaming app (local WebRTC on port 49100 by default)

---

## Quick start (standalone)

Use this only when debugging the frontend against an already-running Kit stream:

```bash
cd web-viewer-sample-main
npm install
npm run dev
```

With `source: "local"` in `src/config/stream.config.json`, the app connects directly — no OKAS/GDN setup forms.

For OKAS (`"stream"`) or GDN (`"gfn"`) deployments, see [Stream configuration](#stream-configuration). Connection forms live in `src/features/streaming/connection/Forms.tsx`.

---

## Stream configuration

Settings file: [`src/config/stream.config.json`](src/config/stream.config.json)

| `source` | Use case |
|----------|----------|
| `"local"` | Direct WebRTC to Kit on the configured host/ports (Goteverse default) |
| `"stream"` | Omniverse Kit Application Streaming (OKAS) — session created via API in `App.tsx` |
| `"gfn"` | Graphics Delivery Network — requires GFN client credentials in config |

**Local** — set `local.server`, `local.signalingPort`, and `local.mediaPort` (defaults target `127.0.0.1:49100/49101`).

**OKAS / GDN** — see NVIDIA’s [Embedded Web Viewer](https://docs.omniverse.nvidia.com/web-viewer.html) docs for credential and server fields. The `gfn-client-sdk.js` script in `index.html` is only needed for GFN.

---

## Project layout

```
src/
├── app/App.tsx                 # Session bootstrap; mounts StreamOnlyWindow
├── config/stream.config.json   # Stream source and connection defaults
├── context/                    # App-wide mode (CU vs dev)
├── features/
│   ├── streaming/              # WebRTC shell, contexts, shared widgets/overlays
│   │   ├── StreamOnlyWindow.tsx    # Provider stack + view layers
│   │   ├── AppStreamCore.tsx       # WebRTC canvas (AppStreamer)
│   │   ├── AppStreamConnected.tsx  # Context-aware stream mount
│   │   ├── messaging.ts            # sendMessage() helper
│   │   ├── connection/             # OKAS forms, endpoints, AppProps types
│   │   ├── contexts/               # Stream, Navigation, Control, Chat, …
│   │   ├── hooks/eventHandlers/    # Kit → React event routing
│   │   ├── widgets/                # Shared widgets (seat nav, exits, …)
│   │   └── overlays/               # NPC chat, bird-eye, IoT, video, …
│   ├── cu/                     # Production Control Unit UI
│   └── dev/                    # Dev-only tools (hamburger menu, USD edit, …)
├── icons/                      # SVG assets (`@icons/` alias)
├── i18n/                       # EN / SV / FR / ES
└── services/                   # User prefs, settings share, TTS, …
```

**App modes** — `AppModeContext` switches between `cu` (public Control Unit) and `dev` (developer tools). View entry points: `CuViewLayer`, `DevViewLayer`, `SharedWidgetLayer`, `SharedOverlayLayer`.

---

## Streaming and messaging

### WebRTC entry

- [`AppStreamCore.tsx`](src/features/streaming/AppStreamCore.tsx) — wraps `AppStreamer` from `@nvidia/omniverse-webrtc-streaming-library`, handles connect/reconnect and raw `AppStreamer.sendMessage`.
- [`AppStreamConnected.tsx`](src/features/streaming/AppStreamConnected.tsx) — reads React contexts and mounts the stream under the provider stack.

### Outbound messages (web → Kit)

Use the shared helper rather than calling `AppStreamer` directly:

```typescript
import { sendMessage } from '../messaging';

sendMessage('navigationStateSet', { movementMode: 'pointClick', autoMove: true });
```

`setMessageSender()` is wired when the stream connects. Event names and payloads must match the Kit side (`younite.messaging_core_extension`).

### Inbound messages (Kit → web)

[`useCustomEventHandler.ts`](src/features/streaming/hooks/useCustomEventHandler.ts) receives custom events and dispatches to handlers under `hooks/eventHandlers/` (navigation, seats, camera, interactions, world state, etc.). Handlers update the domain React contexts in `features/streaming/contexts/`.

### Message format

Kit custom messages use JSON with `event_type` and `payload`:

```typescript
{
  event_type: 'myEvent',
  payload: { key: value }
}
```

Goteverse wraps outbound traffic through `sendMessage(eventType, payload)`; the stream layer stringifies for `AppStreamer`.

### Viewport interaction

- Click the stream viewport to focus it before keyboard/mouse camera controls apply.
- Alt + LMB drag — orbit; Alt + RMB drag — zoom; MMB drag — pan.
- RMB hold — fly mode (W/A/S/D/Q/E + scroll for speed).

The stream wrapper sets `tabIndex={0}` on the video container in `AppStreamCore.tsx` so keyboard events reach the viewport when focused.

---

## Build and lint

```bash
npm run build    # production bundle → dist/
npm run lint     # ESLint
npm run preview  # serve dist/ locally
```

---

## Troubleshooting

- **Browser console** — first place to check for WebRTC or messaging errors.
- **Kit log** — verify the streaming extension started and the scene loaded.
- **Reconnect** — refreshing the browser mid-session can leave Kit in a bad state; wait a few seconds or restart Kit and the dev server.
- **Node version** — `npm install` warns on unsupported engines; match `package.json` requirements.
- **PowerShell script policy** — if `npm.ps1` is blocked, run `Set-ExecutionPolicy RemoteSigned` in an elevated shell (Windows).

When developing in the full monorepo, prefer `startstream.bat` over manual Kit + `npm run dev` so both sides stay in sync.

---

## Upstream license

Derived from NVIDIA’s Omniverse Web Viewer Sample. Development using the Omniverse Kit SDK is subject to [NVIDIA Omniverse license terms](https://docs.omniverse.nvidia.com/install-guide/latest/common/NVIDIA_Omniverse_License_Agreement.html). See [`LICENSE`](LICENSE) in this directory.
