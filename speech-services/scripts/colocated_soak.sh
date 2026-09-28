#!/usr/bin/env bash
# Repeated Kit + speech checks on one GPU. Does not talk to the broker.
set -euo pipefail

ROUNDS="${1:-8}"
SLEEP_S="${2:-60}"
GATEWAY="${SPEECH_GATEWAY_URL:-http://127.0.0.1:8088}"
STREAM_LOG="${STREAM_LOG:-/var/log/goteverse-streaming.log}"
REPORT="${REPORT:-/tmp/speech-kit-soak.jsonl}"

: > "${REPORT}"

for i in $(seq 1 "${ROUNDS}"); do
  kit_alive=0
  if pgrep -f "/opt/goteverse/start-streaming.sh" >/dev/null; then
    kit_alive=1
  fi

  ready_code="$(curl -sS -m 5 -o /tmp/speech-ready.body -w "%{http_code}" "${GATEWAY}/speech/v1/health/ready" || echo 000)"
  ready_status="$(python3 -c "import json; print(json.load(open('/tmp/speech-ready.body')).get('status','?'))" 2>/dev/null || echo "?")"

  tts_ok=0
  if [[ "${ready_code}" == "200" ]]; then
    if sudo -u ubuntu env HOME=/home/ubuntu PATH=/home/ubuntu/.local/bin:/usr/bin \
      bash -lc "cd /opt/goteverse/speech-services && set -a && . .env.colocated && set +a && uv run python scripts/tts_smoke.py --format wav --output /tmp/tts-soak-${i}.wav --timeout-s 180" \
      >/tmp/tts-soak-${i}.json 2>/tmp/tts-soak-${i}.err; then
      if python3 -c "import json,sys; sys.exit(0 if json.load(open('/tmp/tts-soak-${i}.json')).get('ok') else 1)"; then
        tts_ok=1
      fi
    fi
  fi

  gpu="$(nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader || true)"
  cuda_hits="$(grep -Eic 'cuda oom|out of memory|device-lost' "${STREAM_LOG}" 2>/dev/null || true)"

  printf '{"round":%s,"kit_alive":%s,"speech_http":"%s","speech_status":"%s","tts_ok":%s,"gpu":"%s","cuda_log_hits":%s}\n' \
    "${i}" "${kit_alive}" "${ready_code}" "${ready_status}" "${tts_ok}" "${gpu}" "${cuda_hits}" | tee -a "${REPORT}"

  if [[ "${i}" -lt "${ROUNDS}" ]]; then
    sleep "${SLEEP_S}"
  fi
done
