#!/usr/bin/env bash
set -euo pipefail

export SPEECH_ASR_WORKER="${SPEECH_ASR_WORKER:-remote}"

exec uv run uvicorn gateway.app:app --host "${SPEECH_HOST:-127.0.0.1}" --port "${SPEECH_PORT:-8088}"
