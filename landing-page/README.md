# AccessCity Pixel Streaming Landing Page

Standalone static landing page for checking availability, starting, and monitoring AWS pixel streaming sessions.

This page is intentionally separate from:

- `kit-app-template-main/`
- `web-viewer-sample-main/`

It does not live inside the Kit app or the NVIDIA sample viewer. It talks to the AWS broker API created by `infra/aws-pixel-streaming`.

When deployed through Terraform, the page is hosted from a private S3 bucket behind CloudFront and receives the broker API endpoint through a generated `config.js`.

The same CloudFront distribution also hosts AccessCity Web Twin at **`/web-twin`** (see `web-twin/` and `LIGHTWEIGHT_WEB_TWIN.md`). That SPA does not use the broker API.

## Run Locally

From this directory:

```bash
python3 -m http.server 8080
```

Open:

```text
http://localhost:8080
```

For local testing, enter the broker API endpoint from Terraform output in the advanced settings, for example:

```text
https://0le9d7hdra.execute-api.eu-north-1.amazonaws.com
```

## What It Does

- Calls `GET /availability` to check whether the service can accept a session.
- Calls `POST /sessions` to request a new AWS streaming session.
- Polls `GET /sessions/{sessionId}` until the worker is ready or errors.
- Shows session ID, worker instance ID, public IP, signaling port, and media port.
- Calls `DELETE /sessions/{sessionId}` to end the session.
- Shows an English unavailable message if all configured session capacity is in use.

## Current Limitation

The page can only exercise the broker flow once these missing pieces exist:

- approved G/VT GPU quota
- custom GPU worker AMI
- `worker_ami_id` set in Terraform
- worker startup script at `/opt/goteverse/start-streaming.sh`

Until then, the page is expected to show that the service is not available because no GPU worker image has been configured.
