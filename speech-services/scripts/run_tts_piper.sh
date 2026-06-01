#!/usr/bin/env bash
set -euo pipefail

export SPEECH_TTS_LOAD_MODEL_ON_STARTUP="${SPEECH_TTS_LOAD_MODEL_ON_STARTUP:-true}"
export SPEECH_TTS_ENGINE="piper"

exec uv run python -m uvicorn tts.app:app --host "${SPEECH_TTS_HOST:-127.0.0.1}" --port "${SPEECH_TTS_PIPER_PORT:-8093}"
