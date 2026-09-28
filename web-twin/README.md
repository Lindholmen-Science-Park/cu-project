# AccessCity Web Twin

Lightweight browser twin. Product brief: [`../LIGHTWEIGHT_WEB_TWIN.md`](../LIGHTWEIGHT_WEB_TWIN.md).

Public production path: **`/web-twin`** on the same CloudFront distribution as `landing-page/`.

## Local

From this directory:

```bash
npm install
npm run dev
```

Vite reads env from the **repo-root** `.env`. Copy keys from `.env.example` (here) and/or the root `.env.example`. `VITE_MAPBOX_TOKEN` is required for the map.

Open `http://localhost:5173`. Dev proxies CMS (`/cms-api`), Gate wayfinding (`/gate-wayfinding` via repo-root `GATE_WAYFINDING_API_KEY`), and HTTPS media (`/media-proxy`) so Mapbox/360 work without CORS on localhost. Share and AI chat use the same AWS broker as CU / WordPress (`VITE_SHARE_API_ENDPOINT` → `POST/GET /shares`, `POST /chat`). Local Vite `POST /ai-chat` is only a fallback when that endpoint is unset.

Remaining work: [`docs/TODO.md`](docs/TODO.md). Session logs: founding + Phase 1 ([`docs/FOUNDING_PHASE1.md`](docs/FOUNDING_PHASE1.md)); map Get directions / Mapbox-through-walls ([`docs/WAYFINDING_LITE.md`](docs/WAYFINDING_LITE.md)); indoor GATE Helmert ([`docs/GATE_WAYFINDING_ALIGNMENT.md`](docs/GATE_WAYFINDING_ALIGNMENT.md)); AI guide chat ([`docs/AI_CHAT.md`](docs/AI_CHAT.md)). Foyer splat: [`docs/FOYER_SPLAT.md`](docs/FOYER_SPLAT.md).

## Production build

```bash
npm run build
```

Output is `dist/` with asset URLs prefixed `/web-twin/`. Terraform in `infra/aws-pixel-streaming` can upload that folder to the landing-page S3 bucket under the `web-twin/` prefix. Do **not** apply Terraform or otherwise publish to AWS unless someone explicitly asks for a deploy.
