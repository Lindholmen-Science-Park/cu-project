# AWS Pixel Streaming PoC Infrastructure

Terraform root for the first self-managed AWS pixel streaming environment for Goteverse/Omniverse.

The PoC model is:

- one browser session uses one GPU EC2 worker
- the broker launches the worker from a custom AMI
- the worker writes readiness and connection details to DynamoDB
- an optional scheduled warm pool keeps a spare worker ready during demo hours
- cleanup terminates stale or idle workers and scales warm capacity down outside the schedule

## Prerequisites

- AWS account access with permissions for VPC, EC2, IAM, Lambda, API Gateway, DynamoDB, S3, CloudWatch, EventBridge, and Budgets.
- G6e On-Demand quota in the selected region.
- Terraform `>= 1.6`.
- A custom GPU worker AMI before the first real streaming test.

The default region is `eu-central-1`. Confirm G6e availability and quota before applying GPU worker tests.

## Remote State

This root intentionally starts with local Terraform state for a quick PoC. Before multiple people operate the environment, move state to an S3 backend with DynamoDB locking.

Suggested backend shape:

```hcl
terraform {
  backend "s3" {
    bucket         = "<terraform-state-bucket>"
    key            = "aws-pixel-streaming/poc.tfstate"
    region         = "eu-central-1"
    dynamodb_table = "<terraform-lock-table>"
    encrypt        = true
  }
}
```

## Configure

Create a local variables file:

```bash
cp terraform.tfvars.example terraform.tfvars
```

Set at least:

- `aws_region`
- `worker_ami_id` after the AMI exists
- `allowed_webrtc_cidrs`, preferably restricted to office or VPN public CIDRs
- `budget_alert_emails`

`terraform.tfvars` is ignored by git.

Create the worker runtime environment file:

```bash
cp .env.example worker.env
```

Fill `worker.env` with the real AI Agent, Nucleus, Cesium, Västtrafik, and WAQI values. `worker.env` is ignored by git and Terraform uploads it to the private artifact bucket as `worker-config/worker.env`; the worker bootstrap then sources it before starting Kit. Do not put real credentials in `.env.example`.

## Deploy Baseline

```bash
terraform init
terraform plan
terraform apply
```

If `worker_ami_id` is empty, the baseline infrastructure can still be created, but `POST /sessions` returns a configuration error until an AMI is supplied.

Useful outputs:

```bash
terraform output api_endpoint
terraform output landing_page_url
terraform output landing_page_acm_validation_records
terraform output landing_page_dns_target
terraform output artifact_bucket_name
terraform output session_table_name
```

`terraform apply` also publishes the standalone landing page from `../../landing-page` to a private S3 bucket served through CloudFront. The generated `config.js` contains the broker API endpoint, so the deployed landing page does not require users to enter the API URL manually.

The same CloudFront distribution serves AccessCity Web Twin at **`/web-twin`**. Build `web-twin/` first (`npm run build` there) so `web-twin/dist` exists; Terraform can then upload it to the `web-twin/` S3 prefix. Output: `terraform output web_twin_url`. Do not apply this as part of ordinary Web Twin development — only on an explicit deploy request.

## Custom Domain Cutover

CloudFront custom domains need ACM certificates in `us-east-1`, even when the rest of the PoC runs in `eu-north-1`.

The safe cutover flow is:

1. Set `landing_page_domain_names` and `create_landing_page_acm_certificate = true`.
2. Keep `attach_landing_page_custom_domain = false`.
3. Apply Terraform and send `landing_page_acm_validation_records` to the DNS administrator.
4. After ACM is `ISSUED`, set `attach_landing_page_custom_domain = true` and apply again.
5. Send `landing_page_dns_target` for the final `accesscity.cu-project.eu` DNS record.

See `docs/dns-cutover.md` for the current Peter email draft and DNS values.

Manual Kit + speech co-location on one existing AMI, without the broker:
`docs/manual-colocated-speech-test.md`.

## Worker AMI Checklist

Build the AMI from a Linux GPU-capable base image. It should contain:

- NVIDIA driver stack compatible with the chosen G6e/G6 instance family.
- Omniverse Kit runtime and the packaged Goteverse streaming app.
- The streaming `.kit` configuration from the Kit app template flow.
- AWS CLI or an equivalent worker agent able to update DynamoDB.
- CloudWatch agent if worker logs should be shipped automatically.
- `/opt/goteverse/start-streaming.sh`, executable, starting the app and WebRTC services.

The bootstrap template at `templates/worker-user-data.sh.tftpl` expects the AMI to provide `/opt/goteverse/start-streaming.sh`.

### Updating The Worker App / AMI

Follow `docs/aws-update-ubuntu-gate.md` on every AWS update. Development is on Windows; the pull lands on the Linux workstation; GPU workers are Ubuntu. Gate A (line endings, bash, paths) runs on that workstation. The user starts staging by hand with `./startstream_office_demo_supervised.sh`; do not start the stream. Gate B (Kit smoke on the current AMI) runs before a new AMI is cut. A Windows `startstream.bat` success does not prove the worker boots. A pull is not the update. Ship every surface the end user hits in that same update: viewer and landing page, broker and cleanup, worker-config on the running workers, and for a Kit or asset change the mirror, a loaded AMI in both regions, and replacement of warm workers still on the previous image. If a worker is already up, use a free warm one as the update machine and mirror this staging machine's app and assets onto it, deleting files the worker alone still has. Mirror `source/data/nucleus/` only after the user says there is nothing to update or that this machine's copy is current. Keep that machine reserved and send the user its viewer URL. After they confirm, create the AMI from that loaded machine, copy it to the other region, and point the broker at both so the landing page serves the new image.

EC2 AMIs are immutable: you cannot update an existing AMI in place. The practical update path is to patch a running build/test instance, verify it, create a new AMI from that instance, and point `worker_ami_id` at the new AMI.

For the AI Agent production fix, the AMI must contain an app build where `source/apps/younite.usd_viewer_streaming_base.kit` loads `younite.ai_agent_extension`. After copying a fresh app build to the instance, verify:

```bash
grep -n "younite.ai_agent_extension" /opt/goteverse/app/source/apps/younite.usd_viewer_streaming_base.kit
grep -n "younite.usd_viewer_streaming_base.kit" /opt/goteverse/start-streaming.sh
```

Start Kit on the instance and check the worker log:

```bash
sudo rm -f /var/log/goteverse-streaming.log
set -a
. /opt/goteverse/config/worker.env
set +a
cd /opt/goteverse/app
nohup /opt/goteverse/start-streaming.sh >/var/log/goteverse-streaming.log 2>&1 &
sleep 20
grep "\[ai_agent\]" /var/log/goteverse-streaming.log
```

Expected startup lines include `API client targeting ...` and `AgentService ready ... ONLINE`. If the log says `OFFLINE (missing credentials)`, fix `worker.env` in S3 or `/opt/goteverse/config/worker.env` before creating the AMI. After sending a browser chat message, the log should include `[ai_agent] POST ...` and `[ai_agent] Sending: ...`.

Once verified, create a new AMI from the patched instance, update `worker_ami_id` in `terraform.tfvars`, run `terraform apply`, and start a fresh session. Existing sessions and already-running workers will not pick up the new AMI.

## Anonymous chat proxy (WordPress / CU)

The same HTTP API exposes `POST /chat` so public pages (the cu-project.eu WordPress prototype) can talk to Saga without embedding city-agent credentials in HTML. The Lambda reads `AI_AGENT_API_URL` / `AI_AGENT_USERNAME` / `AI_AGENT_PASSWORD` from Terraform variables and forwards only `{prompt, session_id, app_language}`.

Set the secrets in `terraform.tfvars` (gitignored), then apply:

```hcl
ai_agent_api_url  = "https://accesscity.goteborg.se/api/chat"
ai_agent_username = "..."
ai_agent_password = "..."
```

```bash
API_ENDPOINT="$(terraform output -raw api_endpoint)"
curl -X POST "$API_ENDPOINT/chat" \
  -H "Content-Type: application/json" \
  -d '{"prompt":"Hello","app_language":"en"}'
```

The WordPress page **and Web Twin** call `{api_endpoint}/chat`. Do not put `AI_AGENT_USERNAME` / `AI_AGENT_PASSWORD` in `prototype.html` or the Twin SPA. API Gateway HTTP APIs time out at 30s; the proxy uses a 28s upstream timeout. Twin session log: `web-twin/docs/AI_CHAT.md`.

## Session API

After apply:

```bash
API_ENDPOINT="$(terraform output -raw api_endpoint)"
curl "$API_ENDPOINT/availability"
curl -X POST "$API_ENDPOINT/sessions"
curl "$API_ENDPOINT/sessions/<session-id>"
curl -X DELETE "$API_ENDPOINT/sessions/<session-id>"
```

`GET /availability` returns whether the broker can accept another session. If all configured session slots are already in use, `POST /sessions` returns `503` and the landing page tells the user the service is currently unavailable.

`GET /sessions/<session-id>` returns the DynamoDB record. Once the worker has bootstrapped successfully, the record should include `publicIp`, `signalingPort`, and `mediaPort`.

When `warm_pool_enabled = true`, cleanup reconciles the warm pool on each run. During the configured weekday local-hours window it keeps `warm_pool_target_ready` spare workers warming or ready, capped by `max_concurrent_sessions - active user sessions`. `POST /sessions` first claims a ready warm worker atomically, falls back to a warming spare if one is already booting, and then triggers reconciliation so the next spare starts in the background when capacity allows. After the viewer disconnects, the same URL can reconnect for 5 minutes (`DISCONNECT_RECONNECT_SECONDS`). Cleanup then returns that worker to the warm pool and drops the lease. **Yes, leave now** calls `POST /sessions/{id}/release` and returns the worker immediately. The machine stays in the pool with `workerStatus=restarting` until Kit is ready again, so the next landing page does not claim a stream that is still closing. A viewer who stays connected is not on that clock; cleanup still terminates an idle user worker after `worker_idle_timeout_minutes`.

## First End-to-End Test

1. Apply the baseline infra with a valid `worker_ami_id`.
2. Upload any worker runtime configuration to `s3://$(terraform output -raw artifact_bucket_name)/worker-config/`.
3. Call `POST /sessions`.
4. Watch the session item in DynamoDB move from `starting` to `ready`.
5. Confirm the EC2 instance has a public IP and that ports `49100-49200` are reachable from the allowed test network.
6. Open `terraform output -raw landing_page_url` and start a session from the landing page.
7. End the session with `DELETE /sessions/<session-id>` and confirm the instance terminates.

## Cost Controls

GPU workers are `g6e.xlarge`. Two previous leaks left tagged instances running for days after DynamoDB session rows disappeared (1-hour TTL, region move, or `terminating` never retried) and produced four-figure bills. Cleanup must not trust DynamoDB as the only source of truth.

- GPU instances are only launched by the broker and are tagged with `Project`, `Environment`, `Workload`, and `SessionId`.
- Cleanup runs every minute. It still terminates stale starting sessions, idle user workers, and warm workers outside the weekday schedule.
- The same run then **describes EC2 by tag** in `aws_region`, worker fallbacks, and `worker_sweep_regions` (defaults include historical `eu-central-1` and `eu-north-1`). Any tagged worker without a live session, older than `worker_max_lifetime_minutes` (default 8 hours), or above `max_concurrent_sessions` is terminated.
- New launches get a 3-minute grace so `RunInstances` → DynamoDB `PutItem` is not a race. After that, no live row means terminate.
- DynamoDB session TTL is 24 hours and worker heartbeats refresh `expiresAt`. Do not rely on TTL to stop GPUs; TTL only garbage-collects rows.
- Scheduled warm capacity is controlled by `warm_pool_enabled`, `warm_pool_target_ready`, `warm_pool_start_hour`, `warm_pool_end_hour`, and `warm_pool_timezone`.
- CloudWatch metric `AccessCity/PixelStreaming/RunningWorkerCount` is published every run. Alarms fire when the count stays above `max_concurrent_sessions`, when cleanup errors, or when cleanup stops running. `budget_alert_emails` also subscribe to the worker-guard SNS topic (confirm the subscription email).
- AWS Budgets is created only when `budget_alert_emails` is non-empty.
- EBS snapshots, CloudWatch logs, public IPv4 addresses, and data transfer can still create costs even when GPU capacity is zero.

See `docs/gpu-session-cost-options.md` for the Johan discussion notes comparing cold starts, longer warm idle windows, scheduled warm capacity, and always-on GPU workers.

## Current PoC Limits

- Workers are placed in public subnets to keep the first WebRTC test simple.
- No TURN server is included yet.
- No production CI/CD or multi-account promotion flow is included.
- The broker is intentionally minimal and unauthenticated; add authentication before exposing it beyond controlled PoC testing.
