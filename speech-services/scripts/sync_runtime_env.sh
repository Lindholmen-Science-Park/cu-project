#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: scripts/sync_runtime_env.sh <cuda-smoke|asr-qwen|asr-qwen-vllm|asr-whisper|tts-chatterbox>" >&2
  exit 2
fi

profile="$1"
python_version="3.12"
requirements="requirements/${profile}.in"
venv=".venv-${profile}"

case "$profile" in
  cuda-smoke|asr-qwen|asr-qwen-vllm|asr-whisper)
    ;;
  tts-chatterbox)
    python_version="3.14"
    venv=".venv-tts-chatterbox-py314"
    ;;
  *)
    echo "unknown runtime profile: ${profile}" >&2
    exit 2
    ;;
esac

uv venv "$venv" --python "$python_version" --allow-existing --no-project
uv pip install --python "${venv}/bin/python" --torch-backend cu128 -r "$requirements"
uv pip check --python "${venv}/bin/python"

"${venv}/bin/python" scripts/runtime_smoke.py "$profile"
