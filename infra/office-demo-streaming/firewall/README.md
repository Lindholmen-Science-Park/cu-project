# Firewall notes — office demo UDP/TCP

## Why UDP matters

Kit signaling can ride **WSS on TCP 443** through HAProxy. WebRTC **media** is UDP on Kit’s configured range (`49100–49200` in `younite.usd_viewer_streaming_base.kit`). Mobile carriers almost never reach a LAN host without a public mapping for those UDP ports (or a TURN relay).

## Office edge / router

Open **only for the demo window**:

| Direction | Proto | Ports | DNAT / forward to |
|-----------|--------|--------|-------------------|
| Inbound | UDP | 49100–49200 | GPU workstation LAN IP |
| Inbound | TCP | 443 | HAProxy edge (if not already) |

Do **not** leave UDP permanently open if the workstation is often idle with Kit stopped — close forwards after the session.

## Workstation (Windows)

Admin PowerShell helpers live in [`open-demo-ports.ps1`](open-demo-ports.ps1) / [`close-demo-ports.ps1`](close-demo-ports.ps1).

## TURN fallback

If mobile data still fails after UDP is confirmed open, deploy coturn ([`../turn/coturn.conf.example`](../turn/coturn.conf.example)) and Kit ICE overlay ([`../kit/ice-servers.demo.overlay.md`](../kit/ice-servers.demo.overlay.md)). TURN needs its own UDP relay range reachable from the internet (often `3478` + relay ports).
