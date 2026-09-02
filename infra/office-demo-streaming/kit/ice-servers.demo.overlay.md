# Kit ICE / publicIp (required behind NAT)

TCP signaling can succeed while the UI still shows **connection timeout** if media
candidates advertise the LAN IP (`10.10.176.23`) instead of the office public IP.

NVIDIA setting (do **not** change Kit bind from `0.0.0.0`):

```text
--/exts/omni.kit.livestream.app/primaryStream/publicIp=80.75.102.162
```

Easiest: stop Kit, run from repo root:

```bat
startstream_office_demo.bat
```

That sets `YOUNITE_STREAM_PUBLIC_IP` and launches via `startstream.bat`.

Also ensure UDP media matches Kit’s stream port / office DNAT:

| Port | When |
|------|------|
| **UDP 49101–49200** | Oulu office edge (default for `startstream_office_demo.bat`) |
| **UDP 47998** | Only if edge DNAT still uses classic Omniverse media and you leave `YOUNITE_STREAM_MEDIA_PORT` unset |

## Step 1 — public STUN (try before TURN)

For a one-off demo you may temporarily set in the **running** kit profile (revert after):

```toml
[settings.app.livestream]
webrtc.iceServers = [
    { urls = ["stun:stun.l.google.com:19302"] },
]
```

Restart Kit after editing. Prefer a local uncommitted override over committing STUN/TURN into `*_base.kit`.

## Step 2 — TURN (if cellular still fails)

After coturn is up ([`../turn/coturn.conf.example`](../turn/coturn.conf.example)):

```toml
[settings.app.livestream]
webrtc.iceServers = [
    { urls = ["stun:stun.l.google.com:19302"] },
    {
        urls = ["turn:80.75.102.162:3478", "turn:oulu.youniteai.com:3478"],
        username = "goteverse-demo",
        credential = "REPLACE_ME",
    },
]
```

Also open UDP `3478` and the coturn relay range on the office firewall.

Revert ICE settings and stop coturn when the demo ends.
