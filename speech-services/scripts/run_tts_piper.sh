#!/usr/bin/env bash
set -euo pipefail

export SPEECH_TTS_LOAD_MODEL_ON_STARTUP="${SPEECH_TTS_LOAD_MODEL_ON_STARTUP:-true}"
export SPEECH_TTS_ENGINE="piper"
export SPEECH_TTS_DEFAULT_ENGINE="piper"

python_bin=".venv-tts-piper/bin/python"
if [[ ! -x "${python_bin}" ]]; then
  echo "missing ${python_bin}; create it with: uv venv .venv-tts-piper --python 3.12 && uv pip install --python .venv-tts-piper/bin/python piper-tts fastapi 'uvicorn[standard]' httpx pydantic numpy" >&2
  exit 127
fi

exec "${python_bin}" -m uvicorn tts.app:app --host "${SPEECH_TTS_HOST:-127.0.0.1}" --port "${SPEECH_TTS_PIPER_PORT:-8096}"
