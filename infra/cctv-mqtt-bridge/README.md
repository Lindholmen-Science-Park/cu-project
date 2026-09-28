# CCTV MQTT bridge (on-prem → AWS)

Ubuntu on site can reach the RUT200 MQTT broker and the internet, but **cannot** open inbound ports. A systemd forwarder on Ubuntu subscribes to MQTT `#`, stores messages locally, and POSTs them to AWS. Data is read from AWS `GET /events` — contract: [`docs/EVENTS_API.md`](docs/EVENTS_API.md). Frölunda home games are served at `GET /calendar` — contract and one-off import procedure: [`docs/CALENDAR_API.md`](docs/CALENDAR_API.md).

The staged non-ML prediction pipeline and its current implementation status are documented in [`docs/PREDICTION_FLOW.md`](docs/PREDICTION_FLOW.md).

```
Axis → RUT200 :1883 → Ubuntu forwarder → HTTPS POST /ingest → DynamoDB + S3
                                                      GET /events ← you / CU
```

**Live AWS (eu-central-1):**

> **Privacy / production warning:** the current unauthenticated raw read API and 90-day raw-event TTL are prototype state, not an approved public production architecture. Do not deploy a Web Twin release that reads raw `/events`. Required decisions, legal sources, retention target and production gates: [`docs/PRIVACY_DATA_GOVERNANCE.md`](docs/PRIVACY_DATA_GOVERNANCE.md).

| | |
|---|---|
| Health | `https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com/health` |
| Ingest | `…/ingest` (`POST`, `x-api-key` / Bearer) |
| Events | `GET …/events` — currently no auth; **prototype/debug only, not approved for public Web Twin production** |

Tokens and MQTT auth live in gitignored `ansible/secrets.yml` and `generated.env`.

## Coworker on Windows (one command)

Give them `infra/cctv-mqtt-bridge/dist/cctv-mqtt-forwarder-windows.zip` (built by `pack-coworker.sh`, gitignored, includes secrets).

They unzip, put Ubuntu **user and password** in `windows.env` (host is already `10.1.116.246`), then:

```powershell
powershell -ExecutionPolicy Bypass -File .\run-from-windows.ps1
```

The PC only uses OpenSSH. Ansible is installed and run **on Ubuntu**. Details: `ansible/COWORKER.md`.

Rebuild zips after AWS/token changes:

```bash
./pack-coworker.sh
```

A Mac zip is still produced as `dist/cctv-mqtt-forwarder-mac.zip`.

## Read events

Contract (query params, JSON fields, tracker payload): [`docs/EVENTS_API.md`](docs/EVENTS_API.md).

```bash
./query-events.sh
./query-events.sh 'topic=dataq/tracker/E827251337F8&limit=50'
```

## Terraform

State is local under `terraform/` (gitignored).

```bash
cd terraform
terraform apply
```

Then run the reviewed one-off calendar import described in [`docs/CALENDAR_API.md`](docs/CALENDAR_API.md). It is deliberately not scheduled and must be updated for a new season.

Then refresh `ansible/secrets.yml` / `generated.env` from `terraform output` and re-run `./pack-coworker.sh`.

If MQTT auth fails, try username `Scandinavium` instead of `scandinavium` in `secrets.yml` and re-run the Windows script.
