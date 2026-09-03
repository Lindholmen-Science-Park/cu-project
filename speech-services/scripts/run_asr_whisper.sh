#!/usr/bin/env bash
set -euo pipefail

export SPEECH_ASR_LOAD_MODEL_ON_STARTUP="${SPEECH_ASR_LOAD_MODEL_ON_STARTUP:-true}"
export SPEECH_ASR_ENGINE="whisper"

python_bin=".venv-asr-whisper/bin/python"
if [[ ! -x "${python_bin}" ]]; then
  echo "missing ${python_bin}; run scripts/sync_runtime_env.sh asr-whisper first" >&2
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

exec "${python_bin}" -m uvicorn asr.app:app --host "${SPEECH_ASR_HOST:-127.0.0.1}" --port "${SPEECH_ASR_WHISPER_PORT:-8092}"
