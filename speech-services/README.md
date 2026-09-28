# Goteverse Speech Services

Production-shaped sidecar services for the Goteverse speech path. The browser
calls the gateway-only `/speech/v1` API for final-clip STT and manual TTS
playback. There is no browser speech fallback in the Goteverse UI paths that
use this service.

The active production path is intentionally small:

- STT: Whisper large-v3-turbo through the Faster Whisper sidecar.
- TTS: Chatterbox Multilingual v3 through the Chatterbox sidecar.
- Gateway: the browser-facing FastAPI service that exposes `/speech/v1`.

## Local Setup

Use native Linux or WSL2 Ubuntu for the speech services. Windows remains useful
for browser microphone testing and for running the Goteverse viewer against a
remote speech gateway.

Runtime assumptions:

- Gateway Python: 3.12, managed by the root `uv` environment.
- Whisper runtime Python: 3.12, isolated in `.venv-asr-whisper`.
- Chatterbox runtime Python: 3.14, isolated in `.venv-tts-chatterbox-py314`.
- Gateway port: `8088`.
- Whisper sidecar port: `8092`.
- Chatterbox sidecar port: `8094`.

Create the gateway/dev environment:

```bash
cd speech-services
uv sync --all-groups
```

Create or refresh the runtime environments:

```bash
scripts/sync_runtime_env.sh cuda-smoke
scripts/sync_runtime_env.sh asr-whisper
scripts/sync_runtime_env.sh tts-chatterbox
```

Download the pinned Faster Whisper model into ignored `model-cache/`:

```bash
.venv-asr-whisper/bin/python scripts/download_whisper_models.py
```

For an AMI or another deterministic offline runtime, download the pinned
Chatterbox v3 snapshot into an ignored local directory, then check that the
required local files are present:

```bash
.venv-tts-chatterbox-py314/bin/python scripts/download_chatterbox_model.py \
  --output-dir model-cache/chatterbox
export SPEECH_TTS_CHATTERBOX_MODEL_DIR="$PWD/model-cache/chatterbox"
.venv-tts-chatterbox-py314/bin/python scripts/download_chatterbox_model.py \
  --output-dir "$SPEECH_TTS_CHATTERBOX_MODEL_DIR" \
  --verify-only
```

The download command requests the exact configured Hugging Face revision. The
offline `--verify-only` command checks file completeness; it does not
independently prove where arbitrary pre-existing files came from. Preserve the
downloaded revision in the AMI build record.

When `SPEECH_TTS_CHATTERBOX_MODEL_DIR` is set, startup validates the expected
files and loads Chatterbox through its local-model API; an incomplete snapshot
makes the sidecar unavailable. When it is unset, Chatterbox retains its normal
`from_pretrained()` cache/download behavior for local development.

Optional voice reference clips can be configured with
`voice-assets/voices.local.json`; if that file is absent, the service exposes
the built-in Chatterbox guide voices. Model snapshots and voice files are not
committed. Keep voice assets, generated audio, model caches, uploads, and local
reports out of git.

To try the same stack next to Kit on an existing AWS worker AMI, without
broker or CloudFront changes, see
`infra/aws-pixel-streaming/docs/manual-colocated-speech-test.md`.

## Run The Local Stack

Start Whisper, Chatterbox, and the gateway in one shell:

```bash
uv run python scripts/run_local_stack.py
```

The stack runner prefixes service logs and waits for:

```text
http://127.0.0.1:8088/speech/v1/health/ready
```

You can also run each service separately:

```bash
scripts/run_asr_whisper.sh
scripts/run_tts_chatterbox.sh
scripts/run_gateway.sh
```

The sidecar start scripts fail with an explicit preflight message if their
runtime virtual environment is missing.

Useful gateway checks:

```bash
curl http://127.0.0.1:8088/speech/v1/health/live
curl http://127.0.0.1:8088/speech/v1/health/ready
curl http://127.0.0.1:8088/speech/v1/capabilities
curl http://127.0.0.1:8088/speech/v1/metrics
```

`/speech/v1/health/ready` returns `503` until both sidecars are accepting
requests.

## Smoke Tests

Run STT with local audio files:

```bash
uv run python scripts/stt_smoke.py \
  --sample en=/path/to/en.wav \
  --sample sv=/path/to/sv.webm
```

By default, the script omits the `language` form field so Whisper can detect
the language. Add `--language-mode forced` to send the language from each
`language=/path/audio` sample.

Run TTS and save the generated audio:

```bash
uv run python scripts/tts_smoke.py \
  --text "Hello from the Goteverse speech service." \
  --language en-US \
  --format wav \
  --output reports/local/tts-smoke.wav
```

Run a TTS plus STT roundtrip:

```bash
uv run python scripts/speech_roundtrip_smoke.py \
  --format wav \
  --output reports/local/speech-roundtrip-tts.wav
```

The public STT endpoint is:

```bash
curl -X POST http://127.0.0.1:8088/speech/v1/stt/transcriptions \
  -F mode=final \
  -F audio=@sample.wav
```

The public TTS endpoint is:

```bash
curl -X POST http://127.0.0.1:8088/speech/v1/tts \
  -H 'Content-Type: application/json' \
  -d '{"text":"Hello from Goteverse.","language":"en-US","engine":"auto","format":"wav"}'
```

`engine=auto` resolves to Chatterbox. Explicit `engine=whisper` is accepted for
STT; explicit `engine=chatterbox` is accepted for TTS. Other engines are
rejected.

## Code Quality

Run these before committing Python changes:

```bash
uv run ruff format .
uv run ruff check .
uv run pytest
```

## Layout

```text
speech-services/
  gateway/      public /speech/v1 FastAPI app
  asr/          Whisper ASR sidecar and gateway client
  tts/          Chatterbox TTS sidecar, voice catalog, cache helpers
  shared/       config, logging, metrics, response models
  docker/       future container/runtime assets
  requirements/ runtime profile seeds and lock snapshots
  scripts/      runtime setup and smoke-test helpers
  tests/        gateway, sidecar, and helper tests
```

## Artifact Policy

Do not commit model weights, voice files, generated audio, microphone
recordings, temporary uploads, virtual environments, caches, or downloaded
model artifacts. Keep those in ignored local directories and pin exact versions
or checksums in documentation before production use.
