#!/usr/bin/env bash
# Install speech runtimes and pinned models on an already-running worker AMI.
# Does not start Kit, systemd, a TLS proxy, or any AWS broker/CloudFront path.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
MODEL_ROOT="${SPEECH_MODEL_ROOT:-${ROOT_DIR}/model-cache}"
ENV_FILE="${SPEECH_ENV_FILE:-${ROOT_DIR}/.env.colocated}"

cd "${ROOT_DIR}"

need_cmd() {
  command -v "$1" >/dev/null 2>&1
}

if ! need_cmd curl; then
  echo "curl is required" >&2
  exit 1
fi

if ! need_cmd ffmpeg; then
  if need_cmd sudo && need_cmd apt-get; then
    sudo apt-get update -y
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y ffmpeg
  else
    echo "ffmpeg is required; install it before re-running" >&2
    exit 1
  fi
fi

if ! need_cmd uv; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="${HOME}/.local/bin:${PATH}"
fi
export PATH="${HOME}/.local/bin:${PATH}"

uv python install 3.12 3.14
uv sync --frozen --no-dev
scripts/sync_runtime_env.sh asr-whisper
scripts/sync_runtime_env.sh tts-chatterbox

mkdir -p "${MODEL_ROOT}/whisper" "${MODEL_ROOT}/chatterbox" "${ROOT_DIR}/.cache/speech/tts" "${ROOT_DIR}/tmp/uploads"

export SPEECH_ASR_MODEL_CACHE_DIR="${MODEL_ROOT}/whisper"
export SPEECH_TTS_CHATTERBOX_MODEL_DIR="${MODEL_ROOT}/chatterbox"

.venv-asr-whisper/bin/python scripts/download_whisper_models.py
.venv-tts-chatterbox-py314/bin/python scripts/download_chatterbox_model.py \
  --output-dir "${SPEECH_TTS_CHATTERBOX_MODEL_DIR}"
.venv-tts-chatterbox-py314/bin/python scripts/download_chatterbox_model.py \
  --output-dir "${SPEECH_TTS_CHATTERBOX_MODEL_DIR}" \
  --verify-only

sed \
  -e "s|^SPEECH_ASR_MODEL_CACHE_DIR=.*|SPEECH_ASR_MODEL_CACHE_DIR=${SPEECH_ASR_MODEL_CACHE_DIR}|" \
  -e "s|^SPEECH_TTS_CHATTERBOX_MODEL_DIR=.*|SPEECH_TTS_CHATTERBOX_MODEL_DIR=${SPEECH_TTS_CHATTERBOX_MODEL_DIR}|" \
  -e "s|^SPEECH_TTS_CACHE_DIR=.*|SPEECH_TTS_CACHE_DIR=${ROOT_DIR}/.cache/speech/tts|" \
  -e "s|^TMPDIR=.*|TMPDIR=${ROOT_DIR}/tmp/uploads|" \
  "${ROOT_DIR}/config/speech.colocated.env.example" >"${ENV_FILE}"

echo "Wrote ${ENV_FILE}"
echo "Next: nvidia-smi, start Kit, then scripts/start_colocated_speech.sh"
