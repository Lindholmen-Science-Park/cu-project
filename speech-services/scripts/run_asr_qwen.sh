#!/usr/bin/env bash
set -euo pipefail

export SPEECH_ASR_LOAD_MODEL_ON_STARTUP="${SPEECH_ASR_LOAD_MODEL_ON_STARTUP:-true}"
export SPEECH_ASR_ENGINE="qwen"

exec .venv-asr-qwen/bin/python -m uvicorn asr.app:app --host "${SPEECH_ASR_HOST:-127.0.0.1}" --port "${SPEECH_ASR_PORT:-8091}"
