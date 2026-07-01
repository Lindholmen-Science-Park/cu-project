#!/usr/bin/env bash
set -euo pipefail

export SPEECH_TTS_LOAD_MODEL_ON_STARTUP="${SPEECH_TTS_LOAD_MODEL_ON_STARTUP:-true}"
export SPEECH_TTS_ENGINE="chatterbox"

python_bin=".venv-tts-chatterbox-py314/bin/python"
if [[ ! -x "${python_bin}" ]]; then
  echo "missing ${python_bin}; run scripts/sync_runtime_env.sh tts-chatterbox first" >&2
  exit 127
fi

cuda_lib_path="$("${python_bin}" - <<'PY'
from pathlib import Path
import site

paths = []
for base in site.getsitepackages():
    for relative in ("nvidia/cublas/lib", "nvidia/cudnn/lib"):
        path = Path(base) / relative
        if path.exists():
            paths.append(str(path))
print(":".join(paths))
PY
)"
if [[ -n "${cuda_lib_path}" ]]; then
  export LD_LIBRARY_PATH="${cuda_lib_path}${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"
fi

exec "${python_bin}" -m uvicorn tts.app:app --host "${SPEECH_TTS_HOST:-127.0.0.1}" --port "${SPEECH_TTS_CHATTERBOX_PORT:-8094}"
