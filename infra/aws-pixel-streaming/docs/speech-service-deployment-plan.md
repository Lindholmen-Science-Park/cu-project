# Speech Service Deployment Plan

This plan covers deploying the Goteverse `speech-services` gateway, STT worker,
and TTS worker into the current AWS pixel-streaming deployment.

The original design note in `Goteverse Documentation/AI_AGENT_SPEECH_STT_TTS_ARCHITECTURE.md`
is still useful background, but the implementation has moved on in a few
important ways:

- Browser Web Speech and browser `speechSynthesis` fallbacks have been removed
  from the Goteverse UI paths in scope.
- The frontend now calls the gateway-only `/speech/v1` API for both STT and TTS.
- STT defaults to Whisper large-v3-turbo through the Whisper sidecar.
- TTS currently defaults to Chatterbox Multilingual v3 through the Chatterbox
  sidecar, with Piper kept as an explicit lower-resource route.
- Chatterbox can use built-in default voices when no local reference-voice
  manifest is present, though voice quality still needs production validation.

## Current AWS Deployment Shape

The current Terraform root is `infra/aws-pixel-streaming`.

The deployment model is per-session GPU EC2:

1. The landing page is hosted from S3 through CloudFront.
2. The broker Lambda handles `POST /sessions`.
3. The broker starts one GPU worker from a custom AMI.
4. Worker user data syncs `worker-config/worker.env` from the private artifact
   bucket into `/opt/goteverse/config/`.
5. The worker supervisor starts `/opt/goteverse/start-streaming.sh`.
6. The worker updates the DynamoDB session record with `publicIp`,
   `signalingPort=49100`, and `mediaPort=47998` after Kit reports scene
   readiness.
7. The landing page redirects the user to the hosted viewer with query params
   containing the worker IP, session id, generation, and connection token.
8. The hosted viewer connects to signaling through CloudFront `/signaling*`,
   where Lambda@Edge authorizes the session lease and proxies to the worker.

The relevant files are:

- `infra/aws-pixel-streaming/templates/worker-user-data.sh.tftpl`
- `infra/aws-pixel-streaming/network.tf`
- `infra/aws-pixel-streaming/frontend.tf`
- `infra/aws-pixel-streaming/signaling-edge.tf`
- `infra/aws-pixel-streaming/lambda/signaling-edge/app.js.tftpl`
- `infra/aws-pixel-streaming/lambda/broker/app.py`

The current worker security group only opens Omniverse/WebRTC ports. Speech port
`8088` is not exposed by Terraform today.

## Recommended First Deployment

Deploy speech as a co-located sidecar stack on each GPU worker instance.

This matches the current one-browser-session-per-worker model and keeps speech
state tied to the same worker/session lifecycle as the stream. It also avoids a
new shared speech fleet, load balancer, routing layer, and cross-session
capacity model before we have production measurements.

The recommended production path is:

```text
browser
  -> HTTPS CloudFront viewer origin
  -> /speech/v1/* CloudFront behavior
  -> Lambda@Edge session-lease authorization
  -> HTTP worker-public-dns:8088/speech/v1/*
  -> speech gateway on the worker
  -> localhost Whisper ASR sidecar on 8092
  -> localhost Chatterbox TTS sidecar on 8094
```

Only the gateway should bind publicly on the worker. The ASR and TTS sidecars
should stay bound to `127.0.0.1`.

Co-location is acceptable as the first AWS implementation because each worker is
already dedicated to one active user. It is not capacity-proven yet. Before
calling this production-ready, run a render-stability gate on the L40S worker:

- Kit/WebRTC stream active at normal quality.
- Whisper STT active with `SPEECH_ASR_MAX_ACTIVE_REQUESTS=1`.
- Chatterbox TTS active with `SPEECH_TTS_MAX_ACTIVE_REQUESTS=1`.
- No visible stream stutter.
- No unacceptable frame-time, WebRTC jitter, or latency regression.
- No CUDA OOM or Kit instability.

If that gate fails, keep the same public `/speech/v1` API and move speech to a
separate GPU speech pool later. The frontend should not need a product-level
rewrite for that move.

## Public Routing And HTTPS

The deployed viewer is normally loaded from CloudFront over HTTPS. Browser
microphone access requires a secure context, and HTTPS pages cannot reliably call
`http://worker-ip:8088` because that is mixed content.

Do not expose the speech gateway directly as `http://public-ip:8088` for the
hosted viewer path. Use a same-origin CloudFront route instead.

Add an ordered CloudFront behavior for `/speech/v1/*`:

- Allowed methods: all seven CloudFront methods: `GET`, `HEAD`, `OPTIONS`,
  `PUT`, `PATCH`, `POST`, and `DELETE`. CloudFront does not support a
  four-method subset; enabling `POST` means using the seven-method set, while
  the speech gateway still rejects unsupported routes/methods.
- Cache disabled.
- Query strings forwarded.
- Required request headers forwarded, including at least `content-type`; using
  the existing `headers = ["*"]` pattern is acceptable for the first PoC.
- Origin placeholder similar to the existing signaling placeholder.
- Lambda@Edge origin-request function rewrites the origin to the authorized
  worker public DNS on port `8088`. The edge function does not need to inspect
  the STT upload body; it only authorizes and rewrites the origin, then
  CloudFront forwards the original request to the worker.

The edge function should reuse the existing session lease:

- `server`
- `sessionId`
- `generation`
- `connectionToken`
- optional `speechPort`, defaulting to `8088`

The current speech frontend does not automatically append the page's session
lease to fetches. That must be added before the CloudFront proxy path can work.
Every gateway request, including returned TTS cache audio URLs, needs the same
lease params or an equivalent short-lived authorization header.

## Broker And Session Authorization

The existing Lambda@Edge authorizer calls:

```text
GET /sessions/{sessionId}/authorize?server=...&signalingPort=...&generation=...&connectionToken=...
```

That endpoint currently validates only the signaling port. Speech needs a small
broker extension.

Recommended change:

- Add `speechPort = 8088` to the DynamoDB session item when the worker becomes
  ready.
- Extend authorization to accept `service=speech` and `speechPort=8088`, or add
  a separate `GET /sessions/{sessionId}/authorize-service`.
- Validate:
  - session type is `user`
  - status is `ready`, `assigned`, or `active`
  - token and generation match
  - requested server matches `publicIp`
  - requested speech port matches the recorded `speechPort`

Do not let Lambda@Edge proxy arbitrary ports or private/reserved IPs.

## Worker Runtime

The AMI should contain the speech runtime. Do not download models during normal
session startup.

Bake into the worker AMI:

- `speech-services/` source at the same application revision as the viewer and
  Kit app.
- `uv`.
- Python 3.12 for gateway and Whisper runtime.
- Python 3.14 for Chatterbox runtime.
- `.venv-asr-whisper` created by `scripts/sync_runtime_env.sh asr-whisper`.
- `.venv-tts-chatterbox-py314` created by
  `scripts/sync_runtime_env.sh tts-chatterbox`.
- Gateway environment from `uv sync --all-groups`.
- Whisper large-v3-turbo model cache under ignored `speech-services/model-cache`.
- Chatterbox v3 model cache used by the installed GitHub v3 runtime.
- Optional `voice-assets/voices.local.json` only if we decide to use fixed
  project-owned reference clips instead of Chatterbox built-in voices.
- `ffmpeg`, because browser-preferred TTS playback uses `ogg_opus`; `wav` can
  remain the emergency smoke-test format.

Suggested runtime layout:

```text
/opt/goteverse/app/                 Kit app
/opt/goteverse/speech-services/     speech gateway and sidecars
/opt/goteverse/config/worker.env    runtime environment synced from S3
/var/log/goteverse-speech.log       speech stack logs
/var/cache/goteverse/speech/tts     generated TTS cache
/var/tmp/goteverse/speech/uploads   temporary STT uploads
```

Use systemd units for the production worker if possible:

- `goteverse-speech-asr-whisper.service`
- `goteverse-speech-tts-chatterbox.service`
- `goteverse-speech-gateway.service`
- optional `goteverse-stream-supervisor.service`

If systemd is too much for the first PoC, add a speech supervisor next to the
existing stream supervisor. The important requirement is that speech failures
are logged, restartable, and included in readiness.

## Worker Environment

Add speech entries to `infra/aws-pixel-streaming/.env.example` and real
`worker.env`.

Initial co-located defaults:

```bash
SPEECH_ENV=aws-poc
SPEECH_HOST=0.0.0.0
SPEECH_PORT=8088
SPEECH_CORS_ORIGINS=https://<viewer-domain>,https://<cloudfront-viewer-domain>

SPEECH_ASR_WORKER=remote
SPEECH_ASR_DEFAULT_ENGINE=whisper
SPEECH_ASR_WHISPER_SERVICE_URL=http://127.0.0.1:8092
SPEECH_ASR_HOST=127.0.0.1
SPEECH_ASR_WHISPER_PORT=8092
SPEECH_ASR_MAX_ACTIVE_REQUESTS=1
SPEECH_ASR_MAX_QUEUE_SIZE=1

SPEECH_TTS_WORKER=remote
SPEECH_TTS_DEFAULT_ENGINE=chatterbox
SPEECH_TTS_CHATTERBOX_SERVICE_URL=http://127.0.0.1:8094
SPEECH_TTS_HOST=127.0.0.1
SPEECH_TTS_CHATTERBOX_PORT=8094
SPEECH_TTS_MAX_ACTIVE_REQUESTS=1
SPEECH_TTS_MAX_QUEUE_SIZE=2

SPEECH_TTS_CACHE_DIR=/var/cache/goteverse/speech/tts
SPEECH_UPLOAD_TMP_DIR=/var/tmp/goteverse/speech/uploads
```

If Chatterbox co-location causes render instability, switch the worker config
deliberately to Piper:

```bash
SPEECH_TTS_DEFAULT_ENGINE=piper
SPEECH_TTS_PIPER_SERVICE_URL=http://127.0.0.1:8093
```

That would also require baking Piper and selected Piper voices into the AMI.

## Worker Readiness

The current worker marks itself ready after Kit scene readiness only. For speech
deployment, readiness should require both:

- Kit scene ready.
- `GET http://127.0.0.1:8088/speech/v1/health/ready` returns `200`.

Start speech and Kit in parallel to reduce warm-up time, then mark the DynamoDB
session ready only after both gates pass.

For rollback safety, make this configurable:

```bash
GOTEVERSE_REQUIRE_SPEECH_READY=1
```

During a temporary rollout, setting it to `0` can let the stream come up even if
speech is unavailable, but the speech UI will show service errors.

## Frontend Build And Runtime Config

The current frontend default for `VITE_SPEECH_SERVICE_URL` is fine for local
development but not for the hosted CloudFront viewer:

- Localhost defaults to `http://127.0.0.1:8088`.
- Remote HTTP testing defaults to `http://<current-host>:8088`.
- Hosted HTTPS CloudFront needs same-origin `/speech/v1` proxying.

Remaining frontend deployment work:

- Add a production speech base URL mode that uses the current viewer origin and
  appends the session lease to all `/speech/v1` gateway calls.
- Ensure returned TTS `audio_url` values also resolve through the same proxied
  URL with authorization.
- Build the production viewer with that mode enabled.
- Keep local developer behavior unchanged.

The minimal deployment target is either:

```bash
VITE_SPEECH_SERVICE_URL=https://<viewer-domain>
```

or a code-supported same-origin setting such as:

```bash
VITE_SPEECH_SERVICE_URL=.
```

The exact value should be chosen when the frontend proxy helper is implemented
and tested. Do not ship a hosted viewer that still points to `127.0.0.1:8088`.

## Terraform Work Left

Infra changes to implement:

1. Add worker security-group ingress for gateway port `8088`.
   Prefer the AWS-managed CloudFront origin-facing prefix list for production
   traffic, plus optional explicit debug CIDRs for direct smoke testing.
2. Add a `speech_gateway_port` variable, default `8088`.
3. Add a `/speech/v1/*` ordered cache behavior to the viewer CloudFront
   distribution with the seven-method allowed set required for `POST`.
4. Extend or rename the Lambda@Edge function so it can proxy both signaling and
   speech.
5. Add broker authorization support for speech service leases.
6. Add `speechPort` and optionally `speechStatus` to worker DynamoDB updates.
7. Add speech log files to the CloudWatch agent config in worker user data.
8. Add speech env keys to `infra/aws-pixel-streaming/.env.example`.
9. Document the AMI build/update process for speech runtimes and model caches.
10. Add outputs only if operators need them, for example the worker speech port
    or viewer distribution id already exists.

## Speech Service Work Left

Service/runtime changes to implement:

1. Add production-oriented start scripts or systemd unit examples for gateway,
   Whisper, and Chatterbox.
2. Add a production smoke script that checks:
   - gateway live
   - gateway ready
   - STT upload
   - TTS synthesis
   - TTS cache URL fetch
3. Add an AWS worker runbook to `speech-services/README.md` or infra docs.
4. Decide whether production Chatterbox uses built-in voices or fixed
   project-owned reference clips.
5. If fixed reference clips are used, define how `voice-assets/` is delivered to
   the AMI and record checksums.
6. Confirm cache and upload directories are created with correct ownership.
7. Confirm no request logs include raw audio or synthesized text.
8. Add capacity defaults for the L40S worker after testing.

## AMI Build Work Left

The current infra assumes a custom AMI but does not define how to build it.
Speech deployment should not rely on manual shell history.

Short-term acceptable path:

1. Patch a GPU build instance manually.
2. Install speech runtimes and model caches.
3. Add startup units/scripts.
4. Run the smoke tests.
5. Create a new AMI.
6. Update `worker_ami_id`.
7. Run `terraform apply`.

Better follow-up:

- Add Packer or EC2 Image Builder for the worker AMI.
- Pin the git commit, Python runtime versions, model revisions, package hashes,
  and smoke-test outputs as AMI metadata or generated release notes.

## Test Plan

Run these checks in order.

### Direct Worker Smoke

On a running worker:

```bash
curl -fsS http://127.0.0.1:8088/speech/v1/health/live
curl -fsS http://127.0.0.1:8088/speech/v1/health/ready
curl -fsS http://127.0.0.1:8088/speech/v1/capabilities
```

Then run one STT request and one TTS request locally on the worker.

### Browser Through CloudFront

From the hosted viewer:

- Open a session through the landing page.
- Confirm `/signaling*` still connects.
- Confirm `/speech/v1/capabilities` succeeds through CloudFront.
- Avatar mic records and fills the input.
- Top-right search mic records and fills the search field.
- Avatar Listen button generates and plays audio.
- NPC bubble Listen button generates and plays audio.
- Interaction-box Listen button generates and plays audio.
- Closing overlays cancels in-flight STT/TTS.

### Render Stability

On the L40S worker:

- Run normal stream interaction for at least a short manual session.
- Trigger STT while moving in the scene.
- Trigger Chatterbox TTS while moving in the scene.
- Watch Kit logs, speech logs, GPU memory, and visible stream smoothness.
- Repeat with warm worker and cold-start worker paths.

### Failure Checks

- Stop the speech gateway and verify UI shows service-unavailable messages.
- Stop the TTS sidecar and verify Listen buttons fail without browser fallback.
- Stop the ASR sidecar and verify mic paths fail without browser fallback.
- Use an expired or missing session token and verify CloudFront speech proxy
  returns 403.
- Confirm a different worker IP cannot be reached with another session's token.

## Rollout Plan

1. Implement same-origin speech proxy support in the frontend.
2. Add Terraform speech proxy and authorization support.
3. Bake a speech-enabled worker AMI.
4. Deploy to a dev/poc environment with `max_concurrent_sessions = 1`.
5. Test direct worker and CloudFront speech paths.
6. Run the L40S co-location stability gate.
7. If stable, enable speech readiness as required for warm workers.
8. If unstable, switch TTS to Piper or plan a separate speech pool before public
   demo use.
9. Update the AWS runbook with AMI id, versions, rollback steps, and known
   capacity limits.

## Open Decisions

- Should production Chatterbox use built-in voices or fixed project-owned
  reference clips?
- Is Chatterbox acceptable co-located with Kit on the current L40S worker, or
  should TTS default to Piper until a separate speech pool exists?
- Should speech readiness block session readiness from day one, or be a staged
  rollout flag?
- Should AMI builds remain manual for the next demo, or should Packer/Image
  Builder be added before deploying speech?
- Should direct worker `8088` debug ingress be enabled temporarily, or should
  all browser testing go through CloudFront from the start?
