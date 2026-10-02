#!/usr/bin/env bash
# CPU speech fallback for this staging workstation. Does not start Kit.
# Piper female voices + Faster Whisper small (int8).
# Gateway listens on 0.0.0.0:8088. The phone uses the viewer origin; Vite proxies /speech there.
# Port 8088 is not forwarded to the office demo.
set -euo pipefail

cd "$(dirname "$0")/.."
export PATH="${HOME}/.local/bin:${PATH}"

export SPEECH_TTS_ENGINE=piper
export SPEECH_TTS_DEFAULT_ENGINE=piper
export SPEECH_TTS_PIPER_PORT="${SPEECH_TTS_PIPER_PORT:-8096}"
export SPEECH_TTS_PIPER_SERVICE_URL="http://127.0.0.1:${SPEECH_TTS_PIPER_PORT}"
export SPEECH_TTS_PIPER_VOICES_DIR="${SPEECH_TTS_PIPER_VOICES_DIR:-voice-assets/piper}"
export SPEECH_TTS_CACHE_DIR="${SPEECH_TTS_CACHE_DIR:-.cache/speech/tts}"

export SPEECH_ASR_WHISPER_DEVICE=cpu
export SPEECH_ASR_WHISPER_COMPUTE_TYPE=int8
export SPEECH_ASR_WHISPER_MODEL="${SPEECH_ASR_WHISPER_MODEL:-Systran/faster-whisper-small}"
export SPEECH_ASR_WHISPER_REVISION="${SPEECH_ASR_WHISPER_REVISION:-536b0662742c02347bc0e980a01041f333bce120}"
export SPEECH_ASR_WHISPER_MODEL_PATH="${SPEECH_ASR_WHISPER_MODEL_PATH:-model-cache/faster-whisper-small}"
export SPEECH_ASR_HOST=127.0.0.1
export SPEECH_ASR_WHISPER_PORT="${SPEECH_ASR_WHISPER_PORT:-8092}"

export SPEECH_HOST=0.0.0.0
export SPEECH_PORT="${SPEECH_PORT:-8088}"
export SPEECH_CORS_ORIGINS="${SPEECH_CORS_ORIGINS:-*}"

if [[ ! -d "${SPEECH_ASR_WHISPER_MODEL_PATH}" ]]; then
  echo "missing ${SPEECH_ASR_WHISPER_MODEL_PATH}; download Systran/faster-whisper-small there first" >&2
  exit 1
fi

bash scripts/run_asr_whisper.sh &
asr_pid=$!
bash scripts/run_tts_piper.sh &
tts_pid=$!
bash scripts/run_gateway.sh &
gateway_pid=$!

trap 'kill "$asr_pid" "$tts_pid" "$gateway_pid" 2>/dev/null || true' INT TERM EXIT
wait -n "$asr_pid" "$tts_pid" "$gateway_pid"
