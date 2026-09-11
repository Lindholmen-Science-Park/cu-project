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

Open `http://localhost:5173`. Dev proxies CMS (`/cms-api`), Gate wayfinding (`/gate-wayfinding` via repo-root `GATE_WAYFINDING_API_KEY`), and HTTPS media (`/media-proxy`) so Mapbox/360 work without CORS on localhost. Share uses the same AWS broker as CU (`VITE_SHARE_API_ENDPOINT` → `POST/GET /shares`).

## Production build

```bash
npm run build
```

Output is `dist/` with asset URLs prefixed `/web-twin/`. Terraform in `infra/aws-pixel-streaming` can upload that folder to the landing-page S3 bucket under the `web-twin/` prefix. Do **not** apply Terraform or otherwise publish to AWS unless someone explicitly asks for a deploy.
