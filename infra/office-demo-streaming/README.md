# Office workstation → internet demo streaming

Short, **manual** Omniverse demos from a GPU workstation on the office LAN, reachable from **mobile data**.

This is **not** Unreal Pixel Streaming and **not** the AWS G6e broker ([`infra/aws-pixel-streaming`](../aws-pixel-streaming)). It reuses the old office **edge pattern** only: public DNS + TLS reverse proxy + UDP for WebRTC media.

## Architecture

```
Mobile browser
  ├─ HTTPS UI ──────────────► office HAProxy :443 ──► static web-viewer dist (or Vite preview)
  ├─ WSS /signaling/... ────► office HAProxy :443 ──► workstation Kit TCP :49100
  └─ UDP media (or TURN) ───► public IP ────────────► workstation Kit UDP :49100–49200
```

Kit ports (from `younite.usd_viewer_streaming_base.kit`):

| Role | Ports |
|------|--------|
| Signaling (TCP/WebSocket) | `49100` (spectator `49200`) |
| Media (UDP) | `49101` base, range **`49100–49200`** |

Frontend behaviour when the page is served over **HTTPS** (not localhost):

- Signaling uses `wss://<page-host>:443` + path `/signaling/<media-host>/<port>` (see `shouldProxySignaling()`).
- Media still targets the **media host** (page hostname, or `?server=` / `stream.config` override).

## One-time ops setup

### 1. DNS

**Oulu office (this workstation):** use the existing edge hostname and public IP from the legacy UE stack:

| | |
|--|--|
| Hostname | `oulu.youniteai.com` |
| Public IP | `80.75.102.162` |

Confirm the A record still points there (`nslookup oulu.youniteai.com 8.8.8.8`). **As of the last check from this environment the name did not resolve (NXDOMAIN)** — if that is still true, re-create **A** `oulu.youniteai.com` → `80.75.102.162` before the demo (TLS/certbot need DNS too).

(Helsinki legacy names `*.cu.youniteai.com` are a different site — do not use them for this PC.)

Fill [`placeholders.env.example`](placeholders.env.example) into a local `placeholders.env` (gitignored) and set `WORKSTATION_LAN_IP`.

### 2. TLS + HAProxy

On the office edge host (same role as the old Pixel Streaming HAProxy):

1. Ensure a certificate covers `oulu.youniteai.com` (legacy certbot used `-d oulu.youniteai.com` when that zone was active).
2. Install/adapt [`haproxy/goteverse-demo.cfg.example`](haproxy/goteverse-demo.cfg.example):
   - `/signaling*` → WebSocket TCP proxy to **workstation LAN IP:49100**
   - everything else → static files from the published `web-viewer-sample-main/dist` (or a small static file server behind HAProxy)
3. Reload HAProxy only when the demo backend IP is correct.

Optional HTTP basic auth on the UI backend is recommended if the URL may leak.

### 3. Firewall / UDP (required for mobile)

On the office firewall / router, for **demo windows only**:

| Proto | Ports | Destination |
|-------|--------|-------------|
| TCP | `443` | edge HAProxy (if not already open) |
| TCP | `49100` | optional direct debug only; prefer WSS via 443 |
| **UDP** | **`49100–49200`** | **GPU workstation LAN IP** |

Windows Defender Firewall on the workstation (admin PowerShell), demo window only:

```powershell
New-NetFirewallRule -DisplayName "Goteverse Kit WebRTC UDP" -Direction Inbound -Protocol UDP -LocalPort 49100-49200 -Action Allow
New-NetFirewallRule -DisplayName "Goteverse Kit WebRTC TCP" -Direction Inbound -Protocol TCP -LocalPort 49100 -Action Allow
```

Remove after the demo:

```powershell
Remove-NetFirewallRule -DisplayName "Goteverse Kit WebRTC UDP"
Remove-NetFirewallRule -DisplayName "Goteverse Kit WebRTC TCP"
```

See also [`firewall/README.md`](firewall/README.md).

### 4. TURN (only if mobile data fails)

If HTTPS UI + WSS connect but video stays black on **cellular**, add coturn on the edge using [`turn/coturn.conf.example`](turn/coturn.conf.example), then apply Kit ICE overrides from [`kit/ice-servers.demo.overlay.md`](kit/ice-servers.demo.overlay.md) for that session only.

## Demo-day runbook

### Before

1. Confirm DNS resolves to `80.75.102.162`: `nslookup oulu.youniteai.com 8.8.8.8`
2. Confirm HAProxy backend = this workstation’s current LAN IP
3. Open UDP `49100–49200` (and workstation local firewall rules)
4. Build and stage the viewer (from repo root / `web-viewer-sample-main`):

```bat
cd web-viewer-sample-main
npm run build
```

Copy or rsync `dist/` to the path HAProxy serves (or run a static server that HAProxy points at).

Default committed [`stream.config.json`](../../web-viewer-sample-main/src/config/stream.config.json) can stay `127.0.0.1` — on HTTPS the viewer uses the **page hostname** for media. Only if media must hit a different host/IP, use [`stream.config.demo.example.json`](../../web-viewer-sample-main/src/config/stream.config.demo.example.json) (copy to a local override; do not commit secrets).

### Start

1. On the workstation: **`startstream_office_demo.bat`** — single entry point for internet demos (`publicIp`, iOS H.264 experiments, etc.). Do not pass demo `YOUNITE_*` flags via plain `startstream.bat`.
2. Wait until Kit livestream is listening on `49100` (media UDP **`49101`**)
3. From a phone on **Wi‑Fi first**: open `http://10.10.176.23:5173` — proves app path
4. Then **mobile data**: `http://80.75.102.162:5173`

### Stop

1. Quit Kit
2. Close firewall UDP forwards / remove Windows firewall rules
3. Optionally disable the HAProxy backend (deny) so the hostname does not hit a dead Kit

## Verification checklist

Use [`VERIFY.md`](VERIFY.md).

## Explicit non-goals

- Unreal `SignallingWebServer` / Epic frontend
- Always-on exposure of Kit
- AWS G6e session broker for this weekly hour
