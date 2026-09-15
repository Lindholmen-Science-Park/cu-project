#!/usr/bin/env bash
# Shared entry for manual start and systemd — builds web, starts Vite once, runs Kit supervisor.
#
# Usage:
#   infra/office-demo-streaming/run-office-demo-supervised.sh [scene]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
WEB_ROOT="${REPO_ROOT}/web-viewer-sample-main"
SCENE_ARG="${1:-}"

cd "${REPO_ROOT}"

# Drop stale supervisors from manual test runs — they kill each other's Kit instances.
STOP_EXCLUDE_PID=$$ "${SCRIPT_DIR}/stop-office-demo-supervised.sh" supervisors-only || true
sleep 1

export YOUNITE_STREAM_PUBLIC_IP="${YOUNITE_STREAM_PUBLIC_IP:-80.75.102.162}"
export YOUNITE_H264_MAX_PROFILE="${YOUNITE_H264_MAX_PROFILE:-1}"
export YOUNITE_STREAM_MEDIA_PORT="${YOUNITE_STREAM_MEDIA_PORT:-49101}"
export YOUNITE_SKIP_BUILD="${YOUNITE_SKIP_BUILD:-1}"
export YOUNITE_KIT_RECYCLE_GRACE_SEC="${YOUNITE_KIT_RECYCLE_GRACE_SEC:-90}"
export YOUNITE_KIT_RECYCLE_COOLDOWN_SEC="${YOUNITE_KIT_RECYCLE_COOLDOWN_SEC:-30}"
export YOUNITE_KIT_RECONNECT_WAIT_SEC="${YOUNITE_KIT_RECONNECT_WAIT_SEC:-30}"

if [[ -n "${SCENE_ARG}" ]]; then
  export YOUNITE_SCENE_NAME="${SCENE_ARG}"
fi
export YOUNITE_SCENE_NAME="${YOUNITE_SCENE_NAME:-main_scene}"

if [[ -f "${REPO_ROOT}/.env" ]]; then
  set -a
  # Strip Windows CRLF so `source` does not fail on Linux (status 127).
  # shellcheck disable=SC1091
  source <(sed 's/\r$//' "${REPO_ROOT}/.env")
  set +a
fi

VITE_PID=""
SUPERVISOR_PID=""

port_listening() {
  local port="$1"
  ss -tln 2>/dev/null | grep -q ":${port} "
}

stop_vite() {
  if [[ -n "${VITE_PID}" ]] && kill -0 "${VITE_PID}" 2>/dev/null; then
    echo "Stopping Vite (pid ${VITE_PID})..."
    kill -TERM "${VITE_PID}" 2>/dev/null || true
    sleep 2
    kill -KILL "${VITE_PID}" 2>/dev/null || true
  fi
  VITE_PID=""
}

cleanup() {
  if [[ -n "${SUPERVISOR_PID}" ]] && kill -0 "${SUPERVISOR_PID}" 2>/dev/null; then
    kill -TERM "${SUPERVISOR_PID}" 2>/dev/null || true
    wait "${SUPERVISOR_PID}" 2>/dev/null || true
  fi
  stop_vite
}
trap cleanup EXIT INT TERM

echo "============================================================"
echo "Office internet demo (supervised, Linux)"
echo "  YOUNITE_STREAM_PUBLIC_IP=${YOUNITE_STREAM_PUBLIC_IP}"
echo "  YOUNITE_STREAM_MEDIA_PORT=${YOUNITE_STREAM_MEDIA_PORT}"
echo "  YOUNITE_H264_MAX_PROFILE=${YOUNITE_H264_MAX_PROFILE}"
echo "  Scene=${YOUNITE_SCENE_NAME}"
echo "  Recycle grace=${YOUNITE_KIT_RECYCLE_GRACE_SEC}s cooldown=${YOUNITE_KIT_RECYCLE_COOLDOWN_SEC}s reconnectWait=${YOUNITE_KIT_RECONNECT_WAIT_SEC}s"
echo "  Log: infra/office-demo-streaming/logs/kit-stream.log"
echo "Public URL: http://${YOUNITE_STREAM_PUBLIC_IP}:5173"
echo "============================================================"
echo

echo "Building web viewer..."
(
  cd "${WEB_ROOT}"
  npm run build
)

if port_listening 5173; then
  echo "Vite already listening on :5173 — leaving it running."
else
  echo "Starting Vite on :5173..."
  (
    cd "${WEB_ROOT}"
    exec npm run dev -- --host 0.0.0.0 --port 5173
  ) &
  VITE_PID=$!
fi

chmod +x \
  "${REPO_ROOT}/kit-app-template-main/repo.sh" \
  "${REPO_ROOT}/kit-app-template-main/tools/package.sh" \
  "${REPO_ROOT}/kit-app-template-main/tools/packman/python.sh" \
  "${REPO_ROOT}/kit-app-template-main/tools/packman/packman" \
  "${SCRIPT_DIR}/watch-kit-invalid-state.sh" \
  "${SCRIPT_DIR}/viewer-slot-server.py" 2>/dev/null || true

echo
echo "Starting Kit recycle supervisor..."
"${SCRIPT_DIR}/watch-kit-invalid-state.sh" "${SCENE_ARG}" &
SUPERVISOR_PID=$!
wait "${SUPERVISOR_PID}"
