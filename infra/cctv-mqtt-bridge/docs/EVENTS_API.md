# CCTV events API

Live Axis / DataQ MQTT, forwarded from Ubuntu to AWS. **The current read API is public** (no Authorization), but this is prototype/debug state and **not approved for public Web Twin production**. Tracker events can be pseudonymous personal data even without video or names. The production target is an authenticated raw API plus a separate anonymous aggregate API. See [`PRIVACY_DATA_GOVERNANCE.md`](PRIVACY_DATA_GOVERNANCE.md). `POST /ingest` is for the on-prem forwarder only.

**Base:** `https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com`  
**CORS:** `GET`/`POST`/`OPTIONS`, `Access-Control-Allow-Origin: *`  
**Queryable window:** DynamoDB TTL **90 days** (sampled rows). This is a documented current-state compliance deviation, not the approved retention target. Default query is the **last 60 minutes**.  
**Tracker sampling:** `dataq/tracker` is stored at most **once per object per 30 s** in Lambda (Ubuntu still sends 1 Hz; AWS drops extras). `dataq/path`, sound-pressure, and other topics are kept.  
**Order:** newest first.

| Method | Path | Auth |
|--------|------|------|
| `GET` | `/health` | none → `{"ok": true}` |
| `GET` | `/events` | none |
| `POST` | `/ingest` | `Authorization: Bearer <ingest token>` or `x-api-key` — not for the SPA |

---

## `GET /events`

```
GET https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/events
GET https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/events?limit=20
GET https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/events?topic=dataq/tracker/E8272521FEA2&limit=50
GET https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/events?serial=E8272521FEA2&limit=50
GET https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/events?since=1790169000000&until=1790170000000&limit=200
```

### Query parameters

| Name | Type | Default | Notes |
|------|------|---------|--------|
| `limit` | int | `200` | Clamped 1…1000. |
| `since` | unix **ms** | now − 1 h | Inclusive lower bound (`receivedAtMs`). |
| `until` | unix **ms** | now + 1 min | Inclusive upper bound. Must be ≥ `since`. |
| `topic` | string | *(all topics)* | **Exact** MQTT topic. `dataq/tracker` does **not** match `dataq/tracker/E8272521FEA2`. |
| `serial` | string | *(any)* | Camera serial from payload or topic suffix. Applied after the Dynamo query (fetch is widened, then filtered). |

`since` / `until` are the time the **Ubuntu forwarder received** the MQTT message (`receivedAtMs`), not always the camera `payload.timestamp`.

Without `topic`, the API walks UTC hour buckets (at most 48 hours of buckets per request). For a long range, pass `since`/`until` and a `topic` when you can.

### Response envelope

```json
{
  "events": [ /* Event */ ],
  "count": 2
}
```

`count` is `events.length` (this page), not a total in the store.

### Event object

| Field | Type | Meaning |
|-------|------|---------|
| `id` | string | Forwarder UUID for this MQTT message. |
| `topic` | string | MQTT topic as published. |
| `payload` | object or string | Parsed JSON when the broker payload was JSON; otherwise the raw string. |
| `receivedAtMs` | number | Unix ms when Ubuntu ingested the message. |
| `serial` | string or null | From `payload.serial` / `payload.hostname`, else last path segment of `dataq/…/<serial>`. |
| `truncated` | boolean | `true` if payload was cut at ~300k characters. |

---

## Typical `payload` shapes

Topics are whatever the Axis / DataQ broker publishes (`#` subscribe). These are the ones seen in production.

### `dataq/tracker/<SERIAL>`

New object pose ~1 s (moving) / ~2 s (idle) on the broker. AWS **stores ~1 sample / 30 s per object**. `x`,`y`,`w`,`h` are **camera image pixels**, not WGS84.

```json
{
  "class": "Human",
  "confidence": 87,
  "age": 9.3,
  "distance": 43,
  "directions": 0,
  "x": 593,
  "y": 149,
  "w": 88,
  "h": 222,
  "cx": 637,
  "cy": 371,
  "dx": 82,
  "dy": -410,
  "bx": 555,
  "by": 781,
  "timestamp": 1790169641925,
  "birth": 1790169632628,
  "idle": 0.2,
  "speed": 47,
  "maxSpeed": 47,
  "id": "792143",
  "active": true,
  "color": "Red",
  "color2": "Black",
  "isOnGround": false,
  "serial": "E8272521FEA2"
}
```

| Field | Meaning (as published) |
|-------|-------------------------|
| `class` | e.g. `Human`, `Car`, `Bag`, `Head` |
| `id` | Tracker object id (stable while the object is tracked) |
| `x`,`y`,`w`,`h` | Bounding box in the camera frame |
| `cx`,`cy` | Box centre |
| `timestamp` | Camera clock, unix ms |
| `active` | Object currently tracked |
| `serial` | Camera serial (same as topic suffix) |

Other keys (`confidence`, `age`, `idle`, `speed`, `color`, `bag`, `face`, …) appear when DataQ sends them. Do not require every key.

### `dataq/path`

Path summary after the object is lost: `id`, `serial`, `class`, `timestamp`, `path: [{x, y}, …]` (pixel polyline).

### Sound / other topics

Wildcard capture: new classes and Axis built-in broker topics (e.g. sound pressure) show up under their own `topic` strings without an API change. Inspect `topic` on a wide `GET /events?limit=50`.

---

## Prototype browser access — do not use for production Web Twin

```js
const res = await fetch(
  "https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/events?limit=50"
);
const { events, count } = await res.json();
```

No bearer in the current prototype. Do not put the ingest token in Vite env. Production Web Twin must use the anonymous `now`/`history`/`forecast` aggregate boundary specified in [`PRIVACY_DATA_GOVERNANCE.md`](PRIVACY_DATA_GOVERNANCE.md), not raw events.

CLI: `infra/cctv-mqtt-bridge/query-events.sh` and `query-events.sh 'limit=20'`.
