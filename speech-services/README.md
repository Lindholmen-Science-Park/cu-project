# Goteverse Speech Services

Production-shaped sidecar services for the Goteverse AI agent speech path.
These services run outside Omniverse Kit. The browser will call `/speech/v1`
directly, then submit final transcripts through the existing `ai.agent.request`
text event.

Phase 3 added the first local STT route. ASR runs in separate worker processes;
the gateway keeps the browser-facing `/speech/v1` API stable. Phase 4 adds
faster-whisper/CTranslate2 and makes Whisper large-v3-turbo the default
production STT path. Qwen3-ASR and KB-Whisper remain explicit evaluation
routes, not automatic production fallbacks. The current TTS path follows the
same rule: Chatterbox is the default local route after quality and capacity
checks, while Piper remains an explicit low-resource route.

## Local Environment

Use WSL2 Ubuntu or native Linux for speech service and model development.
Windows remains useful for browser microphone testing, Chrome/Edge testing,
NVIDIA driver/WSL CUDA setup, and Omniverse Kit workflows.

Current local assumptions:

- Gateway Python: 3.12
- Chatterbox runtime Python: 3.14, isolated by `scripts/sync_runtime_env.sh`
- Package/environment manager: `uv`
- Gateway port: `8088`
- Default Whisper ASR sidecar port: `8092`
- Optional Qwen ASR sidecar port: `8091`
- Default Chatterbox TTS sidecar port: `8094`
- Optional Piper TTS sidecar port: `8093`
- Frontend dev origin: `http://localhost:5173`
- Future RTX 5070 Ti model testing should use recent NVIDIA drivers and
  CUDA 12.8-compatible PyTorch/runtime builds.

Create the local environment:

```bash
cd speech-services
uv sync --all-groups
```

Run the gateway:

```bash
scripts/run_gateway.sh
```

After the Whisper and Chatterbox runtime profiles, model cache, and local voice
manifest are present, run the default local stack in one shell:

```bash
uv run python scripts/run_local_stack.py
```

The stack runner starts Whisper ASR, Chatterbox TTS, and the gateway as
separate processes, prefixes their logs, and waits for
`/speech/v1/health/ready`. Piper is not part of the default stack.

Check the gateway process API:

```bash
curl http://127.0.0.1:8088/speech/v1/health/live
curl http://127.0.0.1:8088/speech/v1/capabilities
curl http://127.0.0.1:8088/speech/v1/metrics
```

`/speech/v1/health/ready` returns `503` until the default ASR and TTS
sidecars are accepting requests. With the default local stack running it should
return `200`.

## Local STT

Install or update the Whisper runtime profile:

```bash
scripts/sync_runtime_env.sh asr-whisper
```

Download the pinned faster-whisper production model into ignored
`model-cache/`:

```bash
.venv-asr-whisper/bin/python scripts/download_whisper_models.py --model turbo
```

Run the default ASR sidecar:

```bash
scripts/run_asr_whisper.sh
```

In another shell, run the gateway:

```bash
scripts/run_gateway.sh
```

Run public FLEURS smoke samples through the gateway:

```bash
.venv-asr-whisper/bin/python scripts/stt_smoke.py --source fleurs
```

By default, smoke requests use the gateway default engine and omit the
`language` form field, so Whisper large-v3-turbo detects the spoken language.
Add `--language-mode forced` when you need to test an explicit language
override.

Run your own recordings through the same route:

```bash
.venv-asr-whisper/bin/python scripts/stt_smoke.py --source custom \
  --sample en=/path/to/en.wav \
  --sample sv=/path/to/sv.webm \
  --sample fr=/path/to/fr.wav \
  --sample es=/path/to/es.wav
```

Run Qwen3-ASR only for explicit comparison or follow-up evaluation:

```bash
scripts/sync_runtime_env.sh asr-qwen
.venv-asr-qwen/bin/python scripts/download_qwen_asr_models.py --model all
SPEECH_ASR_ACTIVE_MODEL=small scripts/run_asr_qwen.sh
```

The public STT endpoint is:

```bash
curl -X POST http://127.0.0.1:8088/speech/v1/stt/transcriptions \
  -F mode=final \
  -F audio=@sample.wav
```

The optional `engine` form field defaults to `whisper`, which routes to
Whisper large-v3-turbo. Send `engine=primary` or `engine=qwen` only for
explicit Qwen requests. The gateway does not automatically retry failures
through another model.

The `language` form field is optional. Omit it, or send `language=auto`, for
automatic language detection. Sending `language=en`, `sv`, `fr`, or `es`
forces the recognition language.

## Local TTS

Chatterbox is the default TTS engine. Piper remains available as an explicit
low-resource route and for local comparison.

Create an ignored local voice manifest at `voice-assets/voices.local.json`:

```json
{
  "voices": [
    {
      "id": "en-US-guide-piper",
      "language": "en-US",
      "engine": "piper",
      "model_path": "piper/en_US-guide.onnx",
      "config_path": "piper/en_US-guide.onnx.json",
      "package_sha256": "sha256-of-selected-piper-voice"
    },
    {
      "id": "en-US-guide-chatterbox",
      "language": "en-US",
      "engine": "chatterbox",
      "reference_audio_path": "chatterbox/en-US-guide.wav",
      "package_sha256": "sha256-of-selected-reference-audio"
    }
  ]
}
```

Paths are resolved relative to the manifest file. Keep the manifest, Piper
voice files, Chatterbox reference clips, generated audio, and cache files out
of git.

Do not assume generated reference clips are commercially clean by default. The
local guide clips used during evaluation were generated from Piper voices, and
some Piper voices are derived from the Lessac voice. That path is acceptable
for non-commercial local evaluation, but production/commercial deployments
should use owned or explicitly licensed reference recordings.

The gateway and TTS sidecars must use the same `SPEECH_TTS_CACHE_DIR` path. In
local development this works when all processes run from `speech-services/`.
In containers or separate hosts, mount a shared cache volume at that path.

`ogg_opus` output requires `ffmpeg`; request `format=wav` for a no-conversion
smoke test.

Run the default Chatterbox sidecar:

```bash
scripts/sync_runtime_env.sh tts-chatterbox
scripts/run_tts_chatterbox.sh
```

Run the optional Piper sidecar for low-resource mode or comparison:

```bash
scripts/run_tts_piper.sh
```

In another shell, run the gateway:

```bash
scripts/run_gateway.sh
```

Smoke-test default Chatterbox synthesis through the public gateway:

```bash
uv run python scripts/tts_smoke.py \
  --text "Hello from the Goteverse speech service." \
  --language en-US \
  --voice-id en-US-guide-chatterbox \
  --format wav \
  --output reports/local/tts-smoke.wav
```

Run the default TTS plus STT roundtrip smoke:

```bash
uv run python scripts/speech_roundtrip_smoke.py \
  --voice-id en-US-guide-chatterbox \
  --output reports/local/speech-roundtrip-tts.wav
```

The public TTS endpoint is:

```bash
curl -X POST http://127.0.0.1:8088/speech/v1/tts \
  -H 'Content-Type: application/json' \
  -d '{"text":"Hello from Goteverse.","language":"en-US","engine":"auto","format":"ogg_opus"}'
```

`engine=auto` uses `SPEECH_TTS_DEFAULT_ENGINE`, currently `chatterbox`.
`engine=piper` must be selected explicitly. The gateway does not automatically
retry failures through another TTS engine.

## Local STT Benchmarks

Install or update the Whisper benchmark runtime profile:

```bash
scripts/sync_runtime_env.sh asr-whisper
```

Download the pinned faster-whisper benchmark models into ignored
`model-cache/`:

```bash
.venv-asr-whisper/bin/python scripts/download_whisper_models.py --model all
```

Run Qwen, Whisper, and the gateway in separate shells:

```bash
SPEECH_ASR_ACTIVE_MODEL=small scripts/run_asr_qwen.sh
scripts/run_asr_whisper.sh
scripts/run_gateway.sh
```

Compare the same audio through the explicit engines:

```bash
.venv-asr-qwen/bin/python scripts/stt_compare.py --source custom \
  --sample en=/path/to/en.wav \
  --sample sv=/path/to/sv.wav \
  --sample fr=/path/to/fr.wav \
  --sample es=/path/to/es.wav \
  --output reports/local/stt-compare.json
```

The comparison script defaults to forced language hints. The Whisper sidecar
uses Whisper large-v3-turbo for all supported languages by default. Set
`SPEECH_ASR_WHISPER_USE_LANGUAGE_MODELS=true` on the Whisper sidecar when you
intentionally want `language=sv` to select KB-Whisper for benchmark runs. Add
`--language-mode auto` when testing model language detection behavior instead.

Run a FLEURS Swedish WER/CER evaluation through the gateway:

```bash
.venv-asr-qwen/bin/python scripts/fleurs_sv_eval.py \
  --engine primary \
  --model-label qwen3-asr-0.6b \
  --output reports/local/fleurs-sv-qwen-small.json \
  --resource-port 8091
```

The script downloads `google/fleurs` `sv_se` into ignored `data/fleurs/` and
writes ignored JSON reports under `reports/local/`.

Run a Common Voice Swedish evaluation through the same gateway path:

```bash
SPEECH_ASR_WHISPER_USE_LANGUAGE_MODELS=true scripts/run_asr_whisper.sh
```

Then run the evaluator in another shell:

```bash
.venv-asr-qwen/bin/python scripts/common_voice_sv_eval.py \
  --engine whisper \
  --model-label kb-whisper-medium \
  --output reports/local/common-voice-sv-kb-whisper-medium.json \
  --resource-port 8092 \
  --gpu-baseline-mb 2786
```

The Common Voice evaluator uses the accessible Hugging Face parquet mirror
`fixie-ai/common_voice_17_0` with config `sv-SE`, downloads data into ignored
`data/common-voice/`, and records summary quality, latency, throughput, RAM,
and NVIDIA VRAM metrics. `--gpu-baseline-mb` should be the `nvidia-smi`
`memory.used` value captured before starting the ASR worker; it lets the report
include a practical model VRAM delta even when WSL reports per-process VRAM as
`N/A`.

When benchmarking omitted language hints with a specific faster-whisper model,
preselect that model in the Whisper sidecar before running the evaluator. For
example, set `SPEECH_ASR_WHISPER_DEFAULT_LANGUAGE=sv` and
`SPEECH_ASR_WHISPER_USE_LANGUAGE_MODELS=true` before
`scripts/run_asr_whisper.sh` to test KB-Whisper medium with `--language-mode
auto`. Without those settings, the Whisper sidecar defaults to Whisper
large-v3-turbo.

Create and smoke-test the local runtime profiles:

```bash
scripts/sync_runtime_env.sh cuda-smoke
scripts/sync_runtime_env.sh asr-qwen
scripts/sync_runtime_env.sh asr-qwen-vllm
scripts/sync_runtime_env.sh asr-whisper
scripts/sync_runtime_env.sh tts-chatterbox
```

These commands install runtime packages only. They do not download model
weights, voice files, benchmark recordings, or generated audio.

## Local Capacity Checks

The capacity helper sends traffic through the public gateway and samples worker
RAM/VRAM by sidecar port. Use it after the relevant workers are already
running.

```bash
uv run python scripts/speech_capacity.py \
  --scenario mixed-whisper-chatterbox \
  --sample en=/path/to/en.wav \
  --sample sv=/path/to/sv.wav \
  --requests 8 \
  --concurrency 1 \
  --asr-resource-port 8092 \
  --tts-resource-port 8094 \
  --output reports/local/mixed-whisper-chatterbox.json
```

Run `mixed-whisper-piper` when measuring the explicit low-resource Piper path.
Keep the local machine otherwise idle enough for meaningful latency and memory
numbers.

Exact package versions from the local setup are recorded in:

- `requirements/cuda-smoke.lock.txt`
- `requirements/asr-qwen.lock.txt`
- `requirements/asr-qwen-vllm.lock.txt`
- `requirements/asr-whisper.lock.txt`
- `requirements/tts-chatterbox.lock.txt`

## Code Quality

Format and lint the speech services before committing Python changes:

```bash
uv run ruff format .
uv run ruff check .
uv run pytest
```

## Layout

```text
speech-services/
  gateway/      public /speech/v1 FastAPI app
  asr/          ASR worker interface, gateway client, Qwen sidecar app
  tts/          TTS worker interface and stub
  shared/       config, logging, metrics, response models
  benchmarks/   future quality/latency benchmark harness
  docker/       future container/runtime assets
  requirements/ runtime profile seeds and lock snapshots
  scripts/      environment recording and smoke-test helpers
  tests/        skeleton API tests
```

## Model Artifact Policy

Do not commit model weights, voice files, generated audio, microphone
recordings, temporary uploads, virtual environments, caches, or downloaded
model artifacts. Keep them in ignored local directories and pin exact versions
or checksums in documentation before production use.

Configured model candidates:

- STT production default: Whisper large-v3-turbo
- STT evaluation candidates: Qwen3-ASR 0.6B, Qwen3-ASR 1.7B, and KB-Whisper
- TTS production default: Chatterbox Multilingual
- TTS low-resource route: Piper
