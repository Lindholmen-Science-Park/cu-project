#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "usage: scripts/sync_runtime_env.sh <cuda-smoke|asr-whisper|tts-chatterbox>" >&2
  exit 2
fi

profile="$1"
python_version="3.12"
requirements="requirements/${profile}.in"
venv=".venv-${profile}"

case "$profile" in
  cuda-smoke|asr-whisper)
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

lock_requirements="requirements/${profile}.lock.txt"
if [[ -f "$lock_requirements" ]]; then
  requirements="$lock_requirements"
fi

uv venv "$venv" --python "$python_version" --allow-existing --no-project
install_args=(--python "${venv}/bin/python" --torch-backend cu128 -r "$requirements")
if [[ "$profile" == "tts-chatterbox" && -f requirements/tts-chatterbox.overrides.txt ]]; then
  install_args+=(--override requirements/tts-chatterbox.overrides.txt)
fi
uv pip install "${install_args[@]}"
uv pip check --python "${venv}/bin/python"

"${venv}/bin/python" scripts/runtime_smoke.py "$profile"
