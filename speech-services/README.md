# Goteverse Speech Services

Production-shaped sidecar services for the Goteverse AI agent speech path.
These services run outside Omniverse Kit. The browser will call `/speech/v1`
directly, then submit final transcripts through the existing `ai.agent.request`
text event.

Phase 3 adds the first local STT route. Qwen3-ASR runs in a separate ASR
process; the gateway keeps the browser-facing `/speech/v1` API stable.

## Local Environment

Use WSL2 Ubuntu or native Linux for speech service and model development.
Windows remains useful for browser microphone testing, Chrome/Edge testing,
NVIDIA driver/WSL CUDA setup, and Omniverse Kit workflows.

Current local assumptions:

- Gateway Python: 3.12
- Chatterbox runtime Python: 3.14, isolated by `scripts/sync_runtime_env.sh`
- Package/environment manager: `uv`
- Gateway port: `8088`
- ASR sidecar port: `8091`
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

Check the skeleton API:

```bash
curl http://127.0.0.1:8088/speech/v1/health/live
curl http://127.0.0.1:8088/speech/v1/health/ready
curl http://127.0.0.1:8088/speech/v1/capabilities
curl http://127.0.0.1:8088/speech/v1/metrics
```

## Local STT

Install or update the Qwen runtime profile:

```bash
scripts/sync_runtime_env.sh asr-qwen
```

Download the pinned Qwen3-ASR models into ignored `model-cache/`:

```bash
.venv-asr-qwen/bin/python scripts/download_qwen_asr_models.py --model all
```

Run the ASR sidecar with the 0.6B model first:

```bash
SPEECH_ASR_ACTIVE_MODEL=small scripts/run_asr_qwen.sh
```

In another shell, run the gateway:

```bash
scripts/run_gateway.sh
```

Run public FLEURS smoke samples through the gateway:

```bash
.venv-asr-qwen/bin/python scripts/stt_smoke.py --source fleurs
```

By default, smoke requests omit the `language` form field so Qwen3-ASR
auto-detects the spoken language. Add `--language-mode forced` when you need
to test an explicit language override.

Run your own recordings through the same route:

```bash
.venv-asr-qwen/bin/python scripts/stt_smoke.py --source custom \
  --sample en=/path/to/en.wav \
  --sample sv=/path/to/sv.webm \
  --sample fr=/path/to/fr.wav \
  --sample es=/path/to/es.wav
```

After the 0.6B route works, repeat the ASR sidecar run with:

```bash
SPEECH_ASR_ACTIVE_MODEL=primary scripts/run_asr_qwen.sh
```

The public STT endpoint is:

```bash
curl -X POST http://127.0.0.1:8088/speech/v1/stt/transcriptions \
  -F mode=final \
  -F audio=@sample.wav
```

The `language` form field is optional. Omit it, or send `language=auto`, for
automatic language detection. Sending `language=en`, `sv`, `fr`, or `es`
forces the recognition language.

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

Initial model candidates to wire later:

- STT primary: Qwen3-ASR 0.6B first, then Qwen3-ASR 1.7B
- STT fallbacks/baselines: KB-Whisper and Whisper large-v3-turbo
- TTS primary: Chatterbox Multilingual
- TTS fallback: Piper
