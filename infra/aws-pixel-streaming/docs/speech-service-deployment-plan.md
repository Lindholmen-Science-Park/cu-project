# Speech Service Deployment Plan

Reviewed against the merged repository state on 2026-08-18 and deliberately
scoped for the project's current prototype/demo and internal-testing phase.

This is a standalone plan for deploying the implemented speech stack. It uses
three requirement levels:

- **Required deployment work** is part of the first speech deployment.
- **External prerequisite** must be working before deployment, but belongs to
  the shared streaming infrastructure rather than the speech feature branch.
- **Deferred work** is useful later but does not block the first deployment.

The first deployment is intentionally small enough for an internal prototype,
while preserving a browser-facing API that can be retained for later production
use.

## Scope And Intended Outcome

The first deployment has one clear target:

- one configured AWS region
- `max_concurrent_sessions = 1`, meaning the current AWS environment admits at
  most one user session at a time; this is an infrastructure setting, not a
  speech-service API limitation
- `warm_pool_enabled = false`; the first deployment uses the existing cold-start
  worker path
- one speech-enabled `g6e.xlarge` L40S worker containing Kit, Whisper, and
  Chatterbox; use a larger single-GPU G6e size only if the co-location test shows
  that host CPU or memory is insufficient
- an HTTPS hosted viewer that reaches speech through same-origin CloudFront
- access limited to the known public egress IP ranges of the internal team or
  VPN

The deployment is successful when the browser speech flows work through
CloudFront, speech data does not cross session boundaries, and Kit remains stable
during STT and TTS. It does not need a warm pool, multi-region routing,
anonymous public access, automated image creation, or a shared speech fleet.

## Decision Summary

Deploy speech co-located on each GPU worker and reuse the existing dynamic
CloudFront-to-worker pattern already used for signaling.

```text
hosted browser
  -> HTTPS CloudFront viewer
  -> /speech/v1/* behavior
  -> Lambda@Edge validates the existing session lease
  -> HTTPS certificate-valid worker origin:8088
  -> worker TLS reverse proxy
  -> gateway on 127.0.0.1:8089
  -> Whisper sidecar on 127.0.0.1:8092
  -> Chatterbox sidecar on 127.0.0.1:8094
```

This keeps the first deployment close to the current infrastructure and avoids
adding an ALB, private application subnets, ECS/Fargate router, shared speech
fleet, or AMI pipeline before the prototype has demonstrated that it needs any
of them.

The browser-facing contract remains suitable for a later production topology:
the browser calls same-origin `/speech/v1`, the broker selects the authorized
worker, and the gateway API does not depend on AWS routing details. A later
separate speech pool can replace the routing layer without changing the
UI-facing API.

The software architect has confirmed that the deployed signaling path uses
HTTPS between CloudFront and the EC2 worker. The first speech deployment must
reuse that TLS mechanism. The checked-in Terraform and Lambda@Edge code still
describe an HTTP worker-origin hop, so reconciling the repository with the live
HTTPS configuration is required before speech routing is added. Do not create a
second worker TLS design unless inspection shows that the existing live
mechanism cannot serve the speech path.

### Terminology

- **Viewer**: the browser UI hosted through CloudFront.
- **Origin**: the upstream server that CloudFront connects to. For speech in
  this plan, the origin is the session worker's certificate-valid HTTPS proxy
  on port `8088`.
- **Session lease**: `sessionId`, `generation`, and `connectionToken` together.
- **Worker proxy**: the existing worker TLS reverse-proxy mechanism, extended to
  serve speech on port `8088`; this is the only speech component reachable from
  the worker network interface.
- **Gateway**: the FastAPI `/speech/v1` service on `127.0.0.1:8089`.
- **Sidecars**: Whisper on `127.0.0.1:8092` and Chatterbox on
  `127.0.0.1:8094`.

## Current State

This section records what already exists. It is not an implementation checklist.

### Speech Application

- `speech-services/` is the active speech stack.
- STT uses Faster Whisper with Whisper large-v3-turbo.
- TTS uses Chatterbox Multilingual v3.
- The FastAPI gateway exposes `/speech/v1`.
- Browser Web Speech recognition and browser `speechSynthesis` fallbacks have
  been removed from the relevant Goteverse UI paths and must not be restored.
- Avatar and search microphones use gateway-backed `MediaRecorder` STT.
- STT remains click once to start and click again to stop. It fills the existing
  input and does not send automatically.
- Listen buttons use manual gateway TTS. There is no autoplay, and only one TTS
  request/audio playback is active at a time.
- The hosted HTTPS frontend already defaults the speech base URL to the viewer
  origin when no `VITE_SPEECH_SERVICE_URL` override is present.
- The local-development default remains `http://127.0.0.1:8088`; remote HTTP
  development defaults to `http://<viewer-host>:8088`.

### AWS Streaming Infrastructure

The current AWS model assigns one GPU EC2 worker to each user session. It can
also keep unassigned warm workers when warm pooling is enabled:

1. S3 and CloudFront host the landing page and viewer.
2. The broker Lambda creates or claims a worker and stores the session in
   DynamoDB.
3. Worker user data starts Kit and publishes its worker address and ports.
4. The landing page redirects to the viewer with the session id, generation,
   worker address, and connection token.
5. Lambda@Edge validates `/signaling*` requests and rewrites their origin to the
   authorized worker.

The architect reports that the deployed CloudFront-to-worker signaling hop is
HTTPS. The repository does not currently reproduce that behavior:

- `frontend.tf` declares the signaling placeholder origin as `http-only`.
- `lambda/signaling-edge/app.js.tftpl` sets the rewritten custom origin protocol
  to `http`.
- The repository does not show the worker-origin certificate-valid hostname,
  TLS listener, or certificate provisioning used by the live environment.

Treat HTTPS as the intended behavior and the checked-in HTTP settings as
configuration drift. Inspect the deployed CloudFront/Lambda@Edge association and
worker TLS setup, record the exact mechanism, and update the infrastructure code
to recreate it before extending the path for speech.

The first speech deployment extends that shape instead of introducing a second
routing platform.

### Speech Deployment Gaps

The speech application works locally, but the current AWS deployment does not
yet provide a hosted speech path:

- CloudFront has no `/speech/v1/*` behavior.
- The broker authorizes signaling, but it has no speech authorization operation.
- The worker network and startup configuration do not expose a speech proxy on
  port `8088`.
- The repository's worker startup and AMI documentation do not yet define the
  speech services and preloaded model runtime required by this plan.
- The frontend defaults to the correct hosted base URL, but speech requests and
  returned TTS audio fetches do not yet send the existing session lease.
- Whisper and Chatterbox now have exact model revisions and repository download
  scripts. Chatterbox also supports a validated local model directory while
  retaining `from_pretrained()` for local development. The AMI build does not
  yet invoke these scripts or configure the baked Chatterbox directory.

The remaining sections define the work needed to close these gaps.

## Required Changes To Existing Hosted-Viewer Behavior

This section covers two changes to the existing shared CloudFront viewer. It is
not the complete speech work list; new speech routing and runtime work starts in
**Required Speech Deployment Work** below.

### Enforce HTTPS For The Viewer

**Current state:** The viewer distribution's default behavior uses
`viewer_protocol_policy = "allow-all"`, so CloudFront can serve the viewer over
HTTP as well as HTTPS.

**Why it blocks hosted speech:** Browsers normally allow microphone capture only
from secure contexts. A remote viewer opened over HTTP therefore cannot use STT
without a browser-specific insecure-origin workaround.

**Required change:** Set the viewer distribution's default behavior to
`redirect-to-https`. Keep `/speech/v1/*` and `/signaling*` HTTPS-only. The hosted
AWS test path must not depend on the local Chrome insecure-origin flag.

**Acceptance check:** Opening the viewer with an `http://` URL redirects to the
equivalent `https://` URL, after which normal browser microphone permission works.

### Preserve Signaling And Speech Error Responses

**Current state:** The viewer distribution has a global CloudFront
`custom_error_response` that converts every origin `403` into `200 /index.html`.
It acts as an SPA fallback, but it applies to the whole distribution, including
dynamic API behaviors.

**Why it blocks hosted speech:** A rejected signaling or speech request can be
returned as successful HTML instead of its real error status. The frontend then
receives `index.html` where it expects an API or audio response, which hides the
actual authorization or service failure.

**Required change:** Remove the distribution-wide `403 -> 200 /index.html`
custom error response. Do not replace it for the first deployment: the current
viewer uses query parameters rather than pathname-based client routes and does
not require a deep-link fallback. If pathname routing is introduced later, add
a viewer-only request rewrite that explicitly excludes `/signaling*` and
`/speech/v1/*`.

**Acceptance check:** An unauthorized speech or signaling request retains its
real non-`200` status and never returns `index.html`.

## Existing Infrastructure Dependencies And Follow-Up

The items in this section were found while reviewing the shared streaming
infrastructure. They are not speech feature work. An external prerequisite must
be resolved separately before deployment; non-blocking follow-up can wait.

### External Prerequisite: Reconcile Worker-Origin HTTPS

**Architect-confirmed target:** CloudFront connects to the EC2 worker over
HTTPS for the deployed signaling path. Speech must use the same certificate and
worker-origin naming/provisioning mechanism.

**Repository finding:** The current Terraform placeholder origin and the
Lambda@Edge source template packaged by Terraform select HTTP. No matching
worker TLS listener or certificate provisioning is represented in this
checkout.

**Required before speech routing:** Inspect the deployed CloudFront behavior,
published Lambda@Edge version, worker hostname and port, TLS listener, and
certificate provisioning. Then update the checked-in Terraform, Lambda@Edge,
worker bootstrap, and documentation so a normal deployment preserves the live
HTTPS behavior. CloudFront must use a hostname covered by the worker-origin
certificate; do not assume the raw EC2 public DNS name is certificate-valid.
The origin certificate must be issued by a CA CloudFront trusts and present its
complete intermediate chain. The origin hostname must be publicly resolvable,
resolve to the assigned worker before the session is marked ready, and remain
correct for that session's lifetime; stale DNS must never route a new session to
an old worker.

**Acceptance check:** An environment-specific Terraform plan retains an HTTPS
worker origin, the published edge function sets `protocol: 'https'`, and an
end-to-end signaling request succeeds with normal certificate validation. The
same trusted hostname/certificate mechanism is then used for the speech origin.

### External Prerequisite: Preserve The Cold-Session Lease

**Current finding:** `worker-user-data.sh.tftpl` changes every ready session to
`sessionType=warm` and removes `connectionToken`. When a cold worker is launched
for a user, that update overwrites broker-owned lease state needed by signaling
and speech.

**Required before deployment:** Correct the cold-session readiness update in a
separate shared-infrastructure change, then verify that a cold user session keeps
its token and generation through worker readiness and successfully connects to
Kit. Worker readiness should update worker-owned status, address, and port fields
without changing broker-owned session type, token, generation, assignment, or
lease fields.

Warm-pool behavior does not block this deployment because the first environment
uses `warm_pool_enabled = false`. Test and fix warm claiming separately before a
later deployment enables the warm pool.

### Prototype Configuration: Avoid Premature Idle Cleanup

**Current finding:** Cleanup uses an old `updatedAt` value as evidence that a
user worker is idle, while the browser does not refresh that value. This is a
general session-lifecycle issue.

**First-deployment action:** Set the existing
`worker_idle_timeout_minutes = 120` for the restricted speech environment and
end sessions explicitly after tests or demos. This is a configuration
workaround, not a new lease or heartbeat implementation.

**Separate follow-up:** Add a fixed lease or heartbeat-based lifecycle before
the application needs sessions longer than two hours or is opened to public
users.

### Non-Blocking Follow-Up: Worker Reuse Policy

The worker supervisor currently recycles Kit after a client disconnect, while
the infrastructure README says claimed user workers are terminated rather than
recycled. Align that shared lifecycle behavior and its documentation separately.
The speech deployment does not need to choose the general policy: its cleanup
hook must isolate speech data correctly in either case.

### Non-Blocking Follow-Up: Broker Status Response

`GET /sessions/{sessionId}` currently returns the full DynamoDB item, including
the connection token. A token-authenticated poll/delete API and an explicit
token-free status response are recommended broker hardening, but neither is
required for the separate speech authorization operation. Keep this work out of
the speech branch.

### Non-Blocking Follow-Up: Hosted-Viewer Security Headers

`Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff`, HSTS, and a
comprehensive CSP are useful general hardening. `Permissions-Policy:
microphone=(self)` would also document the intended microphone policy. None is
required for this restricted first deployment.

## Required Speech Deployment Work

The following sections describe new work that belongs to the speech deployment.

### CloudFront Request Path

Add an ordered `/speech/v1/*` behavior to the viewer distribution:

- Viewer protocol policy: `https-only`.
- Origin protocol: HTTPS to the certificate-valid worker origin returned by the
  trusted session-routing path. Reuse the reconciled signaling TLS mechanism.
- Allowed methods: CloudFront's seven-method set, because `POST` cannot be
  selected without also enabling `PUT`, `PATCH`, and `DELETE` at the behavior
  level. The edge/proxy allowlist still rejects unsupported methods.
- Cache disabled.
- Query strings not forwarded; the speech contract uses paths, bodies, and
  session headers.
- Forward only the required headers: `Content-Type`, `Accept`,
  `X-Goteverse-Session-Id`, `X-Goteverse-Session-Generation`, and
  `X-Goteverse-Connection-Token`.
- Configure `X-Goteverse-Origin-Secret` as a CloudFront custom origin header. A
  viewer-supplied value with that name is overwritten by CloudFront.
- Associate the Lambda@Edge origin-request function with `include_body=false`.
  The function must authorize and route without reading or replacing STT audio.
- Set the CloudFront origin response timeout to 120 seconds and the worker-proxy
  upstream timeout to 115 seconds. The gateway uses the 100-second ASR and
  110-second TTS timeouts in the worker environment below. The origin-request
  function must also set the rewritten custom origin's `readTimeout` to 120
  seconds; changing only the placeholder origin is not sufficient.
- Ensure the origin-request function preserves the CloudFront-added
  `X-Goteverse-Origin-Secret` while replacing the origin. Keep the secret out of
  the Lambda package and test the resulting header at the worker proxy.
- Do not cache or collapse requests. Gateway/audio responses must use
  `Cache-Control: private, no-store`.

The browser-facing method/path allowlist is:

- `GET /speech/v1/capabilities`
- `POST /speech/v1/stt/transcriptions`
- `POST /speech/v1/tts`
- `GET /speech/v1/tts/cache/<64-hex-digest>.ogg`
- `GET /speech/v1/tts/cache/<64-hex-digest>.wav`

Do not route health, metrics, docs, OpenAPI, or arbitrary `/speech/v1/*` paths
from the browser.

### Session Lease Reuse

Reuse the current browser lease rather than inventing a separate speech token:

- `sessionId`
- `generation`
- `connectionToken`

The frontend sends those values as the dedicated headers above on every speech
request. For each request, the edge function calls:

```text
POST /sessions/{sessionId}/authorize
Content-Type: application/json

{
  "service": "speech",
  "generation": <integer>,
  "connectionToken": "<token>"
}
```

The broker validates:

- session type is `user`
- the worker is in a lease-bearing ready/assigned/active state
- token and generation match
- the exact certificate-valid worker-origin hostname, worker region, and
  `speechPort=8088` come from the broker-owned session record or a trusted
  backend mapping

On success, the broker returns only:

```json
{
  "authorized": true,
  "origin": {
    "hostname": "<certificate-valid-worker-origin-hostname>",
    "port": 8088
  }
}
```

The response uses `Cache-Control: no-store`. The broker never accepts a browser-
supplied worker target or port. Lambda@Edge rewrites the origin from this
response, removes all three browser lease headers, and forwards the unchanged
request body. It sets the origin and `Host` header to the same certificate-valid
hostname; it does not forward the viewer host to the worker. The gateway does
not receive the connection token.

Reuse the origin hostname and certificate mechanism confirmed during the HTTPS
reconciliation prerequisite. Record the trusted hostname or the inputs needed
to derive it alongside the launcher-supplied `workerRegion`; do not accept it
from the browser. Do not copy the current signaling edge code's hard-coded
`eu-north-1` IP-to-hostname conversion into speech routing. Keep the prototype
in one configured region. If the existing live signaling path derives the
hostname, move that exact logic into the shared trusted routing implementation
and represent it in the repository. Create or verify any per-worker DNS mapping
before publishing speech readiness, and remove it as part of worker teardown if
the live mechanism uses explicit records.

The existing signaling authorizer keeps its current `GET` contract for this
deployment. Speech uses the `POST` contract above so its token does not enter API
access URLs. A shared cookie or signed-session redesign is deferred.

### Worker-Origin Protection

Do not bind the Python gateway directly to the worker network interface. Extend
the existing worker TLS reverse-proxy mechanism to listen for speech on port
`8088`, and keep the gateway on loopback port `8089`. If the live worker uses
nginx, extend that nginx configuration; otherwise use its existing TLS
termination component instead of adding a parallel proxy stack.

The proxy must:

- terminate TLS with a certificate valid for the hostname CloudFront uses
- validate `X-Goteverse-Origin-Secret`
- enforce the method/path allowlist
- remove `X-Goteverse-Origin-Secret` and any proxy-only headers before the
  request reaches the gateway
- reject STT request bodies above 13 MiB before FastAPI multipart parsing
- apply bounded upstream timeouts and no-store/security headers
- proxy only to `127.0.0.1:8089`

Use a dedicated worker speech security group for the one CloudFront
origin-facing managed-prefix-list rule on `8088/tcp`. The prefix-list rule has a
large security-group weight and must not be added to the already populated
WebRTC group. The origin secret is required because the prefix list
represents all CloudFront origins, not only this distribution.

Add `speech_origin_secret` as a sensitive Terraform input used by the CloudFront
custom origin header and the root-owned worker proxy configuration. Keep the
value out of the repository, command output, and application logs; treat
Terraform state as sensitive. The Python speech processes do not receive this
secret.

Reuse the live worker-certificate provisioning and renewal mechanism. Commit its
configuration and bootstrap logic, but never commit certificate private keys or
bake undocumented long-lived credentials into the AMI.

Do not bake `speech_origin_secret` into the AMI. Inject it when the worker starts
using the existing private worker-configuration delivery path, write it only to
the root-owned proxy configuration, and ensure neither user data nor bootstrap
logs print it.

Do not add direct public debug ingress for `8088`. Use worker-local curl through
the existing restricted SSH access, or use an SSH tunnel.

## Required Prototype Access Configuration

This plan assumes team/internal testing, not an anonymous public launch.

For the first AWS deployment:

- set `max_concurrent_sessions = 1`
- set `warm_pool_enabled = false`
- set `worker_idle_timeout_minutes = 120`
- keep `stale_session_timeout_minutes = 30` and verify the complete cold start
  stays below it
- keep `enable_multi_region_workers = false`
- restrict both the landing-page and viewer CloudFront distributions to the
  approved team/VPN public egress CIDRs with a WAF IP allowlist
- add `demo_allowed_cidrs` to the broker configuration and reject
  `/availability`, `POST /sessions`, session polling, and session deletion when
  API Gateway `requestContext.http.sourceIp` is outside that allowlist; the
  edge-only authorize operation is exempt and remains lease-protected
- replace wildcard broker CORS with a `broker_cors_origins` list containing only
  the landing/viewer origins
- keep AWS Budgets and the existing concurrency limit as cost backstops

The edge-only authorize route still relies on the random session token and
generation. Browser code does not call it directly, it returns no session
details, and CORS is not treated as authorization.

If the prototype must become anonymously reachable, real user authentication
and stronger abuse controls become required before that change. They are not
needed to prove the internal deployment works.

## Worker Runtime

The speech runtime and models must be present in the worker AMI. Normal
session startup must not install dependencies or download model weights.

Bake into the AMI:

- the deployed `speech-services/` revision and matching Kit worker startup files
- Python 3.12 gateway/Whisper environment
- Python 3.14 Chatterbox environment
- `.venv-asr-whisper` from `scripts/sync_runtime_env.sh asr-whisper`
- `.venv-tts-chatterbox-py314` from
  `scripts/sync_runtime_env.sh tts-chatterbox`
- gateway environment from `uv sync --frozen --no-dev`
- Whisper large-v3-turbo cache
- an exact Chatterbox model snapshot, its Hugging Face cache or local model
  directory, and offline startup configuration
- `ffmpeg`
- the reconciled worker TLS reverse-proxy configuration
- systemd unit files and a basic smoke script

Install Python 3.12 and 3.14 at stable, worker-readable locations and create the
final virtual environments at their AMI runtime paths. They must not contain
interpreter links to a temporary builder account's home directory or uv cache.
Run each environment's smoke command as the final speech account before imaging.

Use Chatterbox built-in voices for this prototype. Fixed project-owned reference
clips and branded voice selection can wait until voice quality and product
requirements are known.

Run gateway, Whisper, and Chatterbox directly on the worker as an unprivileged
speech account with native systemd `Restart=on-failure`, a short bounded restart
delay, and explicit working directories. An intentional `systemctl stop` during
session cleanup must leave the services stopped. Docker, a container registry,
and container images are not part of the first deployment. This is modest
operational plumbing for an EC2 service, not a full hardening project. Detailed
systemd sandboxing can wait.

The repository now provides a small Chatterbox model-prefetch/local-load path.
Use it during AMI creation as follows:

- use Hugging Face snapshot
  `5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18` for the initial deployment,
  configured separately from the already pinned Chatterbox Python-package
  commit
- download that snapshot during the controlled AMI build
- start Chatterbox from the baked local model directory instead of resolving
  the mutable `main` reference at worker boot
- ensure the baked model directory is self-contained and has no links to a
  temporary builder account's Hugging Face cache
- preserve the separately configured model snapshot and Chatterbox package
  revisions in the AMI release metadata; the sidecar reports the configured
  model revision and package revision separately
- verify that a reboot with network model downloads disabled reaches readiness

This is required for reproducible AMI creation; it is not a model-serving or
artifact-registry project.

Writable paths:

```text
/var/cache/goteverse/speech/tts
/var/tmp/goteverse/speech/uploads
/var/log/goteverse-speech*.log
```

Set `TMPDIR=/var/tmp/goteverse/speech/uploads` in both gateway and ASR services.
`SPEECH_UPLOAD_TMP_DIR` is currently only a configuration field and does not
control Starlette's multipart spool location.

Set the exact same absolute `SPEECH_TTS_CACHE_DIR` for the gateway and Chatterbox
sidecar with compatible group ownership. Chatterbox writes the file and the
gateway serves it.

Add a worker-local speech cleanup script. Run it before speech service startup
and whenever the existing supervisor ends or recycles a user session. At session
turnover it stops the speech services and removes upload and TTS-cache contents.
If the worker will be reused, restart the services and wait for speech readiness
before marking the worker available. If the worker will be terminated, do not
restart them; instance termination and root-volume deletion provide the same
session boundary. A general cache eviction service is not required for the first
deployment.

Narrow the current recursive `chown -R ubuntu:ubuntu /opt/goteverse` so it does
not take ownership of root-managed model caches, speech environments, proxy
configuration, or service files.

Give the unprivileged speech account only the OS groups and device access needed
for `nvidia-smi`, PyTorch CUDA, model reads, and the writable paths above. Verify
GPU access as that account before creating the AMI; do not run a sidecar as root
to work around device-permission errors.

Do not add speech-specific worker IAM permissions. Reuse the worker's existing
read access to the private artifact/configuration bucket. If reconciling the
already-deployed TLS mechanism reveals an existing certificate source that
needs additional IAM access, represent only that least-privilege shared TLS
permission in the infrastructure code rather than treating it as speech model
access.

### Repository And Private Artifact Handoff

The architect should be able to build the worker from the branch plus normal
AWS configuration. Keep these items in the repository:

- speech source, frozen dependency locks, and model IDs/revisions
- systemd units, worker TLS proxy configuration, and environment template
- dependency-install, exact-model-prefetch, smoke-test, and session-cleanup
  scripts
- a concise manual AMI build/runbook and the fields to record for each image

Do not commit Python environments, model weights or caches, generated audio,
uploads, reports, secrets, TLS private keys, or custom voice recordings.

For the first deployment, download the pinned public Whisper and Chatterbox
artifacts while building the AMI, then prove offline startup. Chatterbox's
built-in voices are contained in its model artifacts, so no separate voice
files or `voices.local.json` are required. If the AMI builder cannot reach the
model host, store a checksum-verified cache archive in the existing private AWS
artifact location and give the architect access to it; do not send it through
Git. Future project-owned reference clips must also be transferred through an
approved private channel with their usage rights and checksums recorded.
Record the source URL, immutable revision, checksum information, and license for
each baked model in the image release notes.

## Worker Environment

Keep local defaults unchanged. Put these AWS values in
`/opt/goteverse/config/speech.env`, owned by `root:goteverse-speech` with mode
`0640`:

```bash
SPEECH_ENV=aws-poc
SPEECH_SERVICE_VERSION=<release-commit-or-version>
SPEECH_LOG_LEVEL=INFO
SPEECH_HOST=127.0.0.1
SPEECH_PORT=8089
SPEECH_CORS_ORIGINS=https://<viewer-domain>,https://<cloudfront-viewer-domain>
SPEECH_STT_MAX_DURATION_S=60
SPEECH_STT_MAX_UPLOAD_MB=12
SPEECH_TTS_MAX_TEXT_CHARS=1200

SPEECH_ASR_WORKER=remote
SPEECH_ASR_DEFAULT_ENGINE=whisper
SPEECH_ASR_ENGINE=whisper
SPEECH_ASR_WHISPER_SERVICE_URL=http://127.0.0.1:8092
SPEECH_ASR_HOST=127.0.0.1
SPEECH_ASR_WHISPER_PORT=8092
SPEECH_ASR_MODEL_CACHE_DIR=/opt/goteverse/speech-models/whisper
SPEECH_ASR_WHISPER_MODEL=mobiuslabsgmbh/faster-whisper-large-v3-turbo
SPEECH_ASR_WHISPER_REVISION=0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf
SPEECH_ASR_LOAD_MODEL_ON_STARTUP=true
SPEECH_ASR_WHISPER_DEVICE=cuda
SPEECH_ASR_WHISPER_COMPUTE_TYPE=float16
SPEECH_ASR_MAX_ACTIVE_REQUESTS=1
SPEECH_ASR_MAX_QUEUE_SIZE=1
SPEECH_ASR_REQUEST_TIMEOUT_S=100

SPEECH_TTS_WORKER=remote
SPEECH_TTS_DEFAULT_ENGINE=chatterbox
SPEECH_TTS_ENGINE=chatterbox
SPEECH_TTS_CHATTERBOX_SERVICE_URL=http://127.0.0.1:8094
SPEECH_TTS_HOST=127.0.0.1
SPEECH_TTS_CHATTERBOX_PORT=8094
SPEECH_TTS_CHATTERBOX_T3_MODEL=v3
SPEECH_TTS_CHATTERBOX_REVISION=github-65b18437192794391a0308a8f705b1e33e633948
SPEECH_TTS_CHATTERBOX_PACKAGE_SHA256=83782500e3ad4e7c919132e9d7eb8755f29f57c5bde5ec48c655ca23a4eb113c
SPEECH_TTS_CHATTERBOX_MODEL_REVISION=5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18
SPEECH_TTS_CHATTERBOX_MODEL_DIR=/opt/goteverse/speech-models/chatterbox
SPEECH_TTS_LOAD_MODEL_ON_STARTUP=true
SPEECH_TTS_CHATTERBOX_DEVICE=cuda
SPEECH_TTS_MAX_ACTIVE_REQUESTS=1
SPEECH_TTS_MAX_QUEUE_SIZE=2
SPEECH_TTS_REQUEST_TIMEOUT_S=110

SPEECH_TTS_CACHE_DIR=/var/cache/goteverse/speech/tts
HF_HOME=/opt/goteverse/speech-models/huggingface
HF_HUB_OFFLINE=1
TRANSFORMERS_OFFLINE=1
TMPDIR=/var/tmp/goteverse/speech/uploads
```

The HTTPS reverse proxy listens on worker port `8088`. Name the Terraform value
`speech_proxy_port`; `speech_gateway_port` is incorrect because the gateway
itself listens on `8089`.

## Readiness

When `enable_speech_services=true`, mark the user session ready only after all
of these are true:

- Kit scene readiness succeeds.
- `GET http://127.0.0.1:8089/speech/v1/health/ready` returns `200`.
- An authenticated HTTPS request through the worker proxy, using the exact
  certificate-valid origin hostname and local address override (for example,
  `curl --resolve` to `127.0.0.1`), reaches `/speech/v1/capabilities`. This tests
  SNI, the certificate, proxy authorization, and upstream routing without
  depending on public-IP hairpin behavior.
- The published origin hostname resolves to the assigned worker address.

Start Kit and speech in parallel. Requiring all checks produces a demo that is ready
when the landing page redirects. If speech readiness fails, keep the session out
of `ready`, log which readiness check failed, and let the existing stale-start
cleanup remove the worker. Confirm that the complete cold start, including model
load, TLS/DNS readiness, and Kit readiness, stays below the configured
`stale_session_timeout_minutes = 30`.

A speech-enabled viewer artifact and `enable_speech_services=true` are deployed
as one matched release. Rollback uses the previous viewer artifact and sets the
flag to `false`; it never enables browser recognition or synthesis.

## Frontend Work Required

The frontend does not need a new production base-URL mechanism: hosted HTTPS
already defaults to `window.location.origin`.

Required changes are limited to:

- Add one speech request helper that reuses `getQuerySessionLease()` and sends
  `X-Goteverse-Session-Id`, `X-Goteverse-Session-Generation`, and
  `X-Goteverse-Connection-Token` on capabilities, STT, TTS, and TTS-cache
  requests. A hosted request with an incomplete lease fails locally instead of
  sending an unauthenticated request.
- Fetch the returned TTS `audio_url` with those headers, create a temporary
  object URL for playback, and revoke it during cleanup.
- Keep direct-gateway development requests lease-free when there is no page
  session, including localhost and the existing remote-HTTP/VPN test path.
- Do not set `VITE_SPEECH_SERVICE_URL` in the hosted build; the existing code
  then uses `window.location.origin`. In the repository root `.env.example`,
  leave the localhost override commented out so copying the example does not
  accidentally override the hosted default.
- Preserve current STT/TTS interaction behavior and every no-browser-fallback
  guarantee.

Removing the connection token from the viewer URL and redesigning signaling
reconnect around an in-memory lease is desirable later, but it is not necessary
to prove this restricted prototype deployment.

## HTTPS Configuration Gate

Before speech routing is implemented, reconcile the architect-confirmed live
HTTPS worker-origin behavior with the repository as described above. The exact
deployed hostname, port, TLS termination component, certificate source, and
certificate installation or renewal path must be known and represented in code.

Do not proceed with an HTTP speech origin as a temporary shortcut. This gate
does not require an ALB, ECS, or a new certificate platform: reuse the smallest
existing worker TLS mechanism that already supports signaling.

## Implementation Order

Use the following order as the implementation checklist:

1. **Reconcile the live worker-origin HTTPS configuration**
   - Inspect the deployed CloudFront behavior, Lambda@Edge version, worker TLS
     listener, origin hostname/DNS lifecycle, and certificate provisioning.
   - Update the Terraform, edge template, worker bootstrap, and documentation so
     the checked-in infrastructure reproduces that behavior.
   - Prove signaling still works over HTTPS before adding speech routing.
2. **Resolve and verify the external session prerequisite**
   - Primary file:
     `infra/aws-pixel-streaming/templates/worker-user-data.sh.tftpl`.
   - In a separate shared-infrastructure change, make cold-worker readiness
     preserve broker-owned session fields.
   - With `warm_pool_enabled=false`, prove that the landing page creates a cold
     session, the worker becomes ready, and the viewer connects to Kit with the
     original token and generation.
3. **Add speech authorization to the broker**
   - Primary file: `infra/aws-pixel-streaming/lambda/broker/app.py`.
   - Add `POST /sessions/{sessionId}/authorize` for `service=speech` and return
     the recorded origin descriptor.
   - Ensure the broker/launcher records `workerRegion`; publish the exact
     certificate-valid worker-origin hostname and `speechPort=8088` without
     changing broker-owned lease fields.
4. **Update the frontend speech client**
   - Primary file: `web-viewer-sample-main/src/services/speechService.ts`.
   - Add the shared lease-header request helper.
   - Fetch TTS audio with the same helper and manage its object URL.
   - Leave `VITE_SPEECH_SERVICE_URL` unset in the hosted environment and keep its
     example localhost value commented out.
5. **Build the worker runtime and image**
   - Primary areas:
     `infra/aws-pixel-streaming/templates/worker-user-data.sh.tftpl` and
     `speech-services/scripts/`.
   - Add the TLS proxy configuration, native systemd units, the speech
     user/environment, writable paths, and loopback bindings.
   - Verify CUDA access as the unprivileged speech account.
   - Use the exact Chatterbox model pin/prefetch path to bake both pinned model
     snapshots and frozen runtime environments into the AMI.
   - Add the worker-local smoke and session-cleanup scripts and CloudWatch log
     files.
6. **Add Terraform, CloudFront, and access configuration**
   - Primary files: `infra/aws-pixel-streaming/frontend.tf`,
     `infra/aws-pixel-streaming/network.tf`,
     `infra/aws-pixel-streaming/signaling-edge.tf`, and
     `infra/aws-pixel-streaming/lambda/signaling-edge/app.js.tftpl`.
   - Add `enable_speech_services=false`, `speech_proxy_port=8088`,
     and `demo_allowed_cidrs`.
   - Set one concurrent session, disable warm pooling and multi-region workers,
     set the prototype idle timeout to 120 minutes, and retain the 30-minute
     stale-start threshold.
   - Force viewer HTTPS and stop the SPA fallback from rewriting signaling or
     speech errors.
   - Add the `/speech/v1/*` behavior, Lambda@Edge speech handling, origin secret,
     HTTPS worker origin, dedicated worker security group, WAF CIDR allowlist,
     broker CIDR check, and restricted broker CORS configuration. Mark
     `speech_origin_secret` as a sensitive variable.
   - Preserve the origin secret during dynamic origin replacement, set the
     rewritten origin timeout, and keep the secret out of the edge package and
     AMI.
7. **Deploy and verify**
   - Bake one documented AMI, deploy with one concurrent session, and run the
     verification plan below before internal demo use.

Do not add the production ALB/router topology, private application subnets,
Packer/Image Builder, a new shared speech fleet, or a new end-user identity
platform as part of these changes.

## AMI Build

Manual AMI creation is appropriate for this prototype if it is recorded well
enough to reproduce manually:

1. Start a GPU build instance from the current worker base.
2. Put the Kit app at the existing `/opt/goteverse/app` location and the speech
   revision at `/opt/goteverse/speech-services`. Install the frozen gateway,
   Whisper, and Chatterbox environments on the same OS/architecture used by the
   final worker, and install `ffmpeg`.
3. Run the repository's prefetch scripts to place the exact Whisper and
   Chatterbox snapshots under `/opt/goteverse/speech-models`. For Chatterbox,
   run from `/opt/goteverse/speech-services`:

   ```bash
   .venv-tts-chatterbox-py314/bin/python scripts/download_chatterbox_model.py \
     --output-dir /opt/goteverse/speech-models/chatterbox
   ```

   This download command establishes the pinned model provenance. A later
   `--verify-only` run checks that the required local files remain present; it
   does not independently identify arbitrary pre-existing files. Record the
   configured revision in the AMI release notes. Do not download either model
   from a mutable branch during normal worker startup.
4. Install the reconciled TLS proxy configuration, certificate bootstrap,
   systemd units, speech user, read-only runtime/model ownership, writable
   paths, environment file, cleanup hook, and smoke scripts.
5. Start the services as the actual speech user, then disable model-network
   access and prove a reboot reaches readiness without downloads.
6. Run gateway, STT, TTS, cache-fetch, HTTPS proxy-auth, and body-limit smoke
   checks.
7. Record the repository commit, AMI base, Python versions, driver/CUDA/PyTorch
   versions, exact model snapshot commits, relevant checksums, and important
   configuration in the image release notes.
8. Confirm the baked image and runtime writable paths fit comfortably within
   the configured 256 GiB worker root volume, with enough free space for logs,
   uploads, generated audio, and package/model update headroom.
9. Stop the services and sanitize the build instance: remove smoke-test uploads
   and generated audio, speech caches that contain generated media, temporary
   files, service/bootstrap logs, shell history, copied runtime secrets, TLS
   private keys, and any model-host credentials. Retain the read-only model
   weights and frozen environments. The resulting AMI must fetch deployment
   secrets and worker certificates through the approved startup path.
10. Create the AMI and update `worker_ami_id`, then launch a fresh worker from
    it and repeat the offline readiness and end-to-end smoke checks.

Automating this with Packer or EC2 Image Builder is deferred until the team is
creating AMIs often enough for automation to pay for itself.

## Verification Plan

### Repository Checks

- Frontend build succeeds.
- Speech `ruff` and `pytest` checks succeed.
- Terraform formatting, validation, and an environment-specific plan succeed
  before applying.
- Generated assets, caches, model files, build output, and local reports remain
  uncommitted.
- The checked-in signaling and speech origins both select HTTPS, and the
  configured origin hostname matches the certificate provisioning mechanism.
- The Chatterbox package commit and model snapshot commit are recorded
  separately; no deployment path resolves a mutable model `main` at worker
  startup.

### Worker Smoke

On the worker:

```bash
curl -fsS http://127.0.0.1:8089/speech/v1/health/live
curl -fsS http://127.0.0.1:8089/speech/v1/health/ready
curl -fsS http://127.0.0.1:8089/speech/v1/capabilities
```

Then verify:

- the unprivileged speech account can run `nvidia-smi` and a PyTorch CUDA smoke
  test without elevated privileges
- one STT upload
- one Chatterbox synthesis and cache fetch
- TLS certificate and full-chain validation through the worker-origin hostname
- the origin hostname resolves to the current worker, and the authenticated
  HTTPS proxy check succeeds before the worker publishes readiness
- proxy access with the correct `X-Goteverse-Origin-Secret`
- proxy rejection when `X-Goteverse-Origin-Secret` is missing or incorrect
- `413` for an over-limit upload, including without a useful `Content-Length`
- temporary upload cleanup and gateway access to Chatterbox-created cache files
- reboot starts all models without network downloads
- stopping a speech process causes its systemd unit to restart it, while a
  deliberate session-cleanup stop does not race with automatic restart

### Existing Session Prerequisite And Speech Isolation

- The existing cold user path preserves its lease, redirects successfully, and
  connects to Kit before speech-specific changes are deployed.
- The deployed environment reports `warm_pool_enabled=false` and
  `worker_idle_timeout_minutes=120`.
- The session remains available beyond the old ten-minute timeout.
- Speech authorization rejects an incorrect token, generation, or session id.
- Speech uploads, generated audio, and in-flight work are cleared at session
  turnover, regardless of whether the existing lifecycle terminates or reuses
  the worker.
- Worker teardown removes or invalidates any per-worker origin DNS/certificate
  mapping, and the expired session lease cannot reach a later worker.
- The complete cold start reaches ready before the 30-minute stale-session
  cleanup threshold.

### Hosted Browser

- HTTP viewer URL redirects to HTTPS and microphone permission works without an
  insecure-origin Chrome flag.
- Signaling still connects through `/signaling*`.
- Capabilities, STT, TTS, and TTS cache fetch work through same-origin
  `/speech/v1/*`.
- CloudFront reaches both signaling and speech worker origins over HTTPS with
  normal certificate validation.
- Avatar and search microphones preserve click-start/click-stop, state messages,
  transcript-fill, and manual-send behavior.
- Avatar, NPC bubble, and interaction-box Listen buttons remain manual and keep
  one active request/playback.
- TTS cache audio is fetched with lease headers and its object URL is revoked.
- Invalid or inactive leases return `403`; overload/body/error responses retain
  their real status instead of returning `index.html`.
- No failure invokes browser Web Speech or browser `speechSynthesis`.

### Co-Location Gate

Run Kit interaction while triggering STT and TTS on the intended L40S worker.
Use a 30-minute manual session with normal scene movement and at least five STT
and five TTS requests. The pass criteria are:

- no CUDA OOM or service/Kit restart
- no clearly visible stream stutter during ordinary use
- speech completes within the configured timeout
- record peak GPU memory, host memory, and disk use; none reaches its configured
  or physical limit

If host CPU or RAM is the constraint while the L40S still has headroom, try a
larger single-GPU G6e size before designing a separate speech fleet. If GPU
co-location itself is unstable, preserve `/speech/v1` and evaluate a separate
speech worker pool later.

### Logging And Access

- Direct public worker requests that do not come through the authorized origin
  fail.
- The viewer and browser broker routes are unavailable outside the configured
  test CIDRs.
- Logs do not contain connection tokens, origin secrets, microphone bytes,
  transcripts, TTS input text, or generated audio.
- The AMI, worker user data, launch-template output, and model artifact metadata
  contain no origin secret, TLS private key, or model-host credential.
- Keep CloudFront access logging that records the token-bearing signaling path
  disabled for this prototype.

## Rollout And Rollback

1. Reconcile and verify the live worker-origin HTTPS configuration in the
   repository.
2. Resolve and verify the external cold-session prerequisite.
3. Implement the speech broker, frontend, proxy, worker, and Terraform changes
   above.
4. Bake one documented speech-enabled worker AMI.
5. Deploy to a restricted PoC environment with one concurrent session,
   multi-region disabled, and built-in Chatterbox voices.
6. Run worker, session, browser, access, body-limit, and co-location tests.
7. Use it for internal demos only after those tests pass.

For rollback, keep the previous viewer artifact and worker AMI/launch-template
version. Stop new session creation, wait for the current prototype session to
end or terminate it through the existing broker flow, then roll the viewer and
AMI back together. Do not restore browser speech fallbacks as a rollback
mechanism.

## Deferred Until Needed

The non-blocking follow-up items identified earlier are also deferred. Additional
future improvements that should not block this prototype deployment are:

- an ALB plus regional router, private application subnets, or private workers
- a separate autoscaled speech GPU pool
- public user identity/JWT integration and anonymous-use abuse protection
- hash-only lease-token storage, signed cookies, or removal of the signaling
  token from the URL
- browser heartbeat, renewable leases, and sophisticated session recovery
- an IAM-authenticated worker-status API replacing direct DynamoDB updates
- mTLS and automated multi-secret rotation
- Packer or EC2 Image Builder
- multi-region speech routing and cleanup
- full metrics pipelines, latency histograms, dashboards, and production alarms
- general cache eviction policies beyond per-session worker cleanup
- fixed branded voice references and their delivery pipeline
- formal production privacy and retention controls

Revisit these when the application is preparing for external users, longer-lived
sessions, more than a small number of concurrent workers, or repeated releases.
