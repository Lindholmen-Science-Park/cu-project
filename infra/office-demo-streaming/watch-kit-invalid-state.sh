#!/usr/bin/env bash
# Office demo: recycle Kit after viewer disconnect (with reconnect window) or INVALID_STATE.
#
# Linux port of watch-kit-invalid-state.ps1 — watches Kit stdout/stderr (kit-stream.log)
# and the carb Kit log. Does NOT rebuild the web app or restart Vite — only Kit.
#
# Usage (from repo root):
#   infra/office-demo-streaming/watch-kit-invalid-state.sh [scene]
# Or:
#   ./startstream_office_demo_supervised.sh [scene]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
KIT_ROOT="${REPO_ROOT}/kit-app-template-main"
LOG_DIR="${SCRIPT_DIR}/logs"
KIT_LOG="${LOG_DIR}/kit-stream.log"
SUPERVISOR_LOG="${LOG_DIR}/kit-supervisor.log"
RECYCLE_FLAG="${LOG_DIR}/recycle-request.flag"

CLIENT_DISCONNECTED_PATTERN='Client disconnected from WebRTC server'
CLIENT_CONNECTED_PATTERN='Client connected to WebRTC server'
STAGE_CORE_LOST_PATTERN='WebRTC connection lost'
STAGE_CORE_ESTABLISHED_PATTERN='WebRTC connection established'
MATCH_PATTERN="${YOUNITE_KIT_MATCH_PATTERN:-NVST_R_INVALID_STATE}"

SCENE_ARG="${1:-}"

mkdir -p "${LOG_DIR}"

SUPERVISOR_LOCK="${LOG_DIR}/kit-supervisor.lock"
exec 9>"${SUPERVISOR_LOCK}"
if ! flock -n 9; then
  echo "Another Kit supervisor is already running (${SUPERVISOR_LOCK})" >&2
  exit 1
fi

# Defaults aligned with startstream_office_demo.bat
export YOUNITE_STREAM_PUBLIC_IP="${YOUNITE_STREAM_PUBLIC_IP:-80.75.102.162}"
export YOUNITE_H264_MAX_PROFILE="${YOUNITE_H264_MAX_PROFILE:-1}"
export YOUNITE_STREAM_MEDIA_PORT="${YOUNITE_STREAM_MEDIA_PORT:-49101}"
export YOUNITE_SKIP_BUILD="${YOUNITE_SKIP_BUILD:-1}"
if [[ -n "${SCENE_ARG}" ]]; then
  export YOUNITE_SCENE_NAME="${SCENE_ARG}"
fi
export YOUNITE_SCENE_NAME="${YOUNITE_SCENE_NAME:-main_scene}"

GRACE_SEC="${YOUNITE_KIT_RECYCLE_GRACE_SEC:-90}"
COOLDOWN_SEC="${YOUNITE_KIT_RECYCLE_COOLDOWN_SEC:-30}"
RECONNECT_WAIT_SEC="${YOUNITE_KIT_RECONNECT_WAIT_SEC:-30}"
VIEWER_SLOT_PORT="${YOUNITE_VIEWER_SLOT_PORT:-5174}"
STABLE_SEC=12

if [[ ! -d "${KIT_ROOT}" ]]; then
  echo "kit-app-template-main not found at ${KIT_ROOT}" >&2
  exit 1
fi

write_supervisor() {
  local line
  line="$(date -u +%Y-%m-%dT%H:%M:%SZ) $*"
  echo "${line}"
  echo "${line}" >> "${SUPERVISOR_LOG}"
}

get_listening_pids() {
  local port="$1"
  ss -tlnp 2>/dev/null | grep ":${port} " | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u
}

get_office_kit_pids() {
  local -a pids=()
  local pid
  while read -r pid; do
    [[ -n "${pid}" ]] && pids+=("${pid}")
  done < <(get_listening_pids 49100)
  while read -r pid; do
    [[ -n "${pid}" ]] && pids+=("${pid}")
  done < <(pgrep -f 'younite\.usd_viewer_streaming' 2>/dev/null || true)
  while read -r pid; do
    [[ -n "${pid}" ]] && pids+=("${pid}")
  done < <(pgrep -f 'repo\.(sh|bat) launch younite\.usd_viewer_streaming' 2>/dev/null || true)
  if ((${#pids[@]} == 0)); then
    return 0
  fi
  printf '%s\n' "${pids[@]}" | sort -u
}

stop_process_tree() {
  local pid="$1"
  [[ -z "${pid}" || "${pid}" -le 0 ]] && return 0
  [[ "${pid}" -eq "$$" ]] && return 0
  kill -TERM -- "-${pid}" 2>/dev/null || kill -TERM "${pid}" 2>/dev/null || true
  sleep 0.5
  kill -KILL -- "-${pid}" 2>/dev/null || kill -KILL "${pid}" 2>/dev/null || true
}

stop_office_kit() {
  local launcher_pid="${1:-}"
  local wait_sec="${2:-45}"
  local -a left listening targets

  write_supervisor "Stopping Kit fully before any new launch..."

  if [[ -n "${launcher_pid}" ]] && kill -0 "${launcher_pid}" 2>/dev/null; then
    stop_process_tree "${launcher_pid}"
  fi

  mapfile -t targets < <(get_office_kit_pids)
  for proc_id in "${targets[@]}"; do
    stop_process_tree "${proc_id}"
  done

  local deadline=$((SECONDS + wait_sec))
  while (( SECONDS < deadline )); do
    mapfile -t left < <(get_office_kit_pids)
    mapfile -t listening < <(get_listening_pids 49100)
    if [[ ${#left[@]} -eq 0 && ${#listening[@]} -eq 0 ]]; then
      write_supervisor "Kit gone; port 49100 free."
      sleep 2
      return 0
    fi
    for pid in "${left[@]}" "${listening[@]}"; do
      stop_process_tree "${pid}"
    done
    sleep 0.5
  done

  mapfile -t left < <(get_office_kit_pids)
  mapfile -t listening < <(get_listening_pids 49100)
  write_supervisor "WARNING: Kit cleanup timed out after ${wait_sec}s (pids=$(IFS=,; echo "${left[*]}"), listen49100=$(IFS=,; echo "${listening[*]}"))"
  return 1
}

get_scene_usda() {
  local name="${YOUNITE_SCENE_NAME// /}"
  if [[ "${name}" != *.usda ]]; then
    name="${name}.usda"
  fi
  echo "./source/data/scenes/${name}"
}

start_office_kit() {
  local scene_arg public_ip_arg media_port_arg h264_arg

  if ! stop_office_kit "" 45; then
    write_supervisor "Refusing to start Kit while previous instance may still be alive."
    return 1
  fi

  echo "# Kit stream log started $(date -u +%Y-%m-%dT%H:%M:%SZ)" > "${KIT_LOG}"

  scene_arg="--/app/auto_load_usd=$(get_scene_usda)"
  public_ip_arg="--/exts/omni.kit.livestream.app/primaryStream/publicIp=${YOUNITE_STREAM_PUBLIC_IP}"
  media_port_arg="--/exts/omni.kit.livestream.app/primaryStream/streamPort=${YOUNITE_STREAM_MEDIA_PORT}"
  h264_arg="--/video/maxH264Profile=${YOUNITE_H264_MAX_PROFILE}"

  write_supervisor "Starting Kit (log=${KIT_LOG})"
  write_supervisor "  publicIp=${YOUNITE_STREAM_PUBLIC_IP} mediaPort=${YOUNITE_STREAM_MEDIA_PORT} h264=${YOUNITE_H264_MAX_PROFILE} scene=${YOUNITE_SCENE_NAME}"

  if [[ "${YOUNITE_SKIP_BUILD}" == "1" ]]; then
    write_supervisor "Skipping repo build (YOUNITE_SKIP_BUILD=1) — using existing _build."
  else
    write_supervisor "Building Kit (repo.sh build)..."
    ( cd "${KIT_ROOT}" && bash ./repo.sh build >> "${KIT_LOG}" 2>&1 )
  fi

  export HOME="${HOME:-/home/local-admin}"
  export DISPLAY="${DISPLAY:-:0}"
  export XAUTHORITY="${XAUTHORITY:-${HOME}/.Xauthority}"
  export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"

  (
    cd "${KIT_ROOT}"
    exec bash ./repo.sh launch younite.usd_viewer_streaming_dev.kit -- \
      "${scene_arg}" \
      "${public_ip_arg}" \
      "${media_port_arg}" \
      "${h264_arg}" \
      --no-window \
      --enable-crash-reporter \
      --enable-memory-monitoring \
      --enable omni.ujitso.client \
      --/rtx/hydra/geometrystreaming/enabled=true \
      --/UJITSO/enabled=false \
      --/persistent/UJITSO/geometry=false
  ) >> "${KIT_LOG}" 2>&1 &

  # Must assign $! in this shell — command substitution would SIGHUP the background job.
  KIT_PID=$!
  disown "${KIT_PID}" 2>/dev/null || true
  sleep 1
  if ! kill -0 "${KIT_PID}" 2>/dev/null; then
    write_supervisor "ERROR: Kit launcher exited within 1s (see ${KIT_LOG})"
    KIT_PID=""
    return 1
  fi
  return 0
}

clear_viewer_slot() {
  local reason="${1:-}"
  curl -sf -X POST "http://127.0.0.1:${VIEWER_SLOT_PORT}/viewer-slot/force-clear" \
    -H 'Content-Type: application/json' \
    -d "{\"reason\":\"${reason}\"}" >/dev/null 2>&1 || true
}

clear_recycle_request() {
  rm -f "${RECYCLE_FLAG}"
}

test_recycle_request_pending() {
  [[ -f "${RECYCLE_FLAG}" ]]
}

resolve_carb_kit_log_path() {
  local stream_log="$1"
  local line candidate found=""
  [[ -f "${stream_log}" ]] || return 0
  while IFS= read -r line; do
    if [[ "${line}" =~ Logging\ to\ file:[[:space:]]+\'?([^\'[:space:]]+\.log)\'? ]]; then
      candidate="${BASH_REMATCH[1]}"
      if [[ -f "${candidate}" ]]; then
        found="${candidate}"
      fi
    fi
  done < "${stream_log}"
  echo "${found}"
}

append_new_log_lines() {
  local path="$1"
  local offset_name="$2"
  local -n offset_ref="${offset_name}"
  local len tmp_file

  [[ -n "${path}" && -f "${path}" ]] || return 0

  len=$(stat -c '%s' "${path}" 2>/dev/null || echo 0)
  if (( len < offset_ref )); then
    offset_ref=0
  fi
  if (( len <= offset_ref )); then
    return 0
  fi

  tmp_file="$(mktemp)"
  tail -c +"$((offset_ref + 1))" "${path}" > "${tmp_file}"
  offset_ref="${len}"
  cat "${tmp_file}"
  rm -f "${tmp_file}"
}

test_line_client_disconnected() {
  local line="$1"
  [[ "${line}" == *"${CLIENT_DISCONNECTED_PATTERN}"* || "${line}" == *"${STAGE_CORE_LOST_PATTERN}"* ]]
}

test_line_client_connected() {
  local line="$1"
  [[ "${line}" == *"${CLIENT_CONNECTED_PATTERN}"* || "${line}" == *"${STAGE_CORE_ESTABLISHED_PATTERN}"* ]]
}

process_log_line() {
  local line="$1"
  local -n scene_loaded_ref="$2"
  local -n had_client_ref="$3"
  local -n busy_while_held_ref="$4"
  local -n reconnect_deadline_ref="$5"
  local -n stable_until_ref="$6"
  local ignore_until="$7"
  local busy_label

  if [[ "${line}" == *"scene.loaded dispatched"* || "${line}" == *"startup_timing: scene_loaded"* ]]; then
    if [[ "${scene_loaded_ref}" -eq 0 ]]; then
      scene_loaded_ref=1
      write_supervisor "Scene loaded"
      if [[ "${had_client_ref}" -eq 1 ]]; then
        write_supervisor "Client already signaling (connected during scene load) - treating as active session"
      fi
    fi
    return 0
  fi

  if [[ "${line}" == *"poisoned NVST session"* ]]; then
    write_supervisor "Detected: ${line}"
    RECYCLE_REASON="poisoned-nvst"
    RECYCLE_COOLDOWN=0
    return 1
  fi

  if test_line_client_connected "${line}"; then
    if [[ "${scene_loaded_ref}" -eq 0 ]]; then
      had_client_ref=1
      write_supervisor "Early Client connected (before scene.loaded) - keep session; wait for scene ready"
      return 0
    fi
    had_client_ref=1
    busy_while_held_ref=0
    if [[ -n "${reconnect_deadline_ref}" ]]; then
      stable_until_ref=$((SECONDS + STABLE_SEC))
      write_supervisor "Client signaling connected - requiring ${STABLE_SEC}s without BUSY/INVALID"
    fi
    return 0
  fi

  if test_line_client_disconnected "${line}"; then
    if [[ "${scene_loaded_ref}" -eq 0 ]]; then
      write_supervisor "Ignoring disconnect before scene.loaded"
      return 0
    fi
    if [[ "${had_client_ref}" -eq 0 ]]; then
      write_supervisor "Ignoring disconnect with no held client"
      return 0
    fi
    reconnect_deadline_ref=$((SECONDS + RECONNECT_WAIT_SEC))
    stable_until_ref=""
    busy_while_held_ref=0
    write_supervisor "Client disconnected - waiting ${RECONNECT_WAIT_SEC}s for stable return"
    return 0
  fi

  local is_busy=0 is_invalid=0
  [[ "${line}" == *"NVST_R_BUSY"* ]] && is_busy=1
  [[ "${line}" == *"${MATCH_PATTERN}"* ]] && is_invalid=1

  if [[ "${is_busy}" -eq 1 || "${is_invalid}" -eq 1 ]]; then
    if [[ -n "${stable_until_ref}" ]]; then
      busy_label="INVALID_STATE"
      [[ "${is_busy}" -eq 1 ]] && busy_label="BUSY"
      write_supervisor "Reconnect unstable (${busy_label}) - recycling Kit immediately"
      RECYCLE_REASON="client-reconnect-busy"
      RECYCLE_COOLDOWN=0
      return 1
    fi
    if [[ -n "${reconnect_deadline_ref}" ]]; then
      return 0
    fi
    if [[ "${is_busy}" -eq 1 && "${had_client_ref}" -eq 1 && "${scene_loaded_ref}" -eq 1 ]]; then
      busy_while_held_ref=$((busy_while_held_ref + 1))
      if [[ "${busy_while_held_ref}" -ge 3 ]]; then
        write_supervisor "Stuck NVST slot (BUSY while client held, count=${busy_while_held_ref}) - recycling"
        RECYCLE_REASON="stuck-slot-busy"
        RECYCLE_COOLDOWN=0
        return 1
      fi
      return 0
    fi
    if [[ "${is_invalid}" -eq 1 ]]; then
      if (( SECONDS < ignore_until )); then
        write_supervisor "Ignoring ${MATCH_PATTERN} during startup grace"
        return 0
      fi
      write_supervisor "Detected: ${line}"
      RECYCLE_REASON="matched"
      RECYCLE_COOLDOWN="${COOLDOWN_SEC}"
      return 1
    fi
  fi

  return 0
}

wait_for_recycle_trigger() {
  local kit_pid="$1"
  local stream_log="$2"
  local ignore_until="$3"

  local stream_offset=0
  local carb_path=""
  local carb_offset=0
  local reconnect_deadline=""
  local stable_until=""
  local had_client=0
  local scene_loaded=0
  local busy_while_held=0
  local -a new_lines
  local line

  RECYCLE_REASON=""
  RECYCLE_COOLDOWN="${COOLDOWN_SEC}"

  write_supervisor "Waiting for Kit carb log path (from stream log 'Logging to file')"

  while true; do
    if ! kill -0 "${kit_pid}" 2>/dev/null; then
      wait "${kit_pid}" 2>/dev/null || true
      write_supervisor "Kit process exited (code=$?)"
      RECYCLE_REASON="exited"
      RECYCLE_COOLDOWN="${COOLDOWN_SEC}"
      return 0
    fi

    if test_recycle_request_pending; then
      write_supervisor "Detected recycle-request.flag (manual recycle request)"
      clear_recycle_request
      RECYCLE_REASON="manual-recycle"
      RECYCLE_COOLDOWN=0
      return 0
    fi

    if [[ -z "${carb_path}" ]]; then
      carb_path="$(resolve_carb_kit_log_path "${stream_log}")"
      if [[ -n "${carb_path}" ]]; then
        write_supervisor "Carb Kit log: ${carb_path}"
        carb_offset=0
      fi
    fi

    mapfile -t new_lines < <(append_new_log_lines "${stream_log}" stream_offset)
    if [[ -n "${carb_path}" ]]; then
      mapfile -t -O "${#new_lines[@]}" new_lines < <(append_new_log_lines "${carb_path}" carb_offset)
    fi

    for line in "${new_lines[@]}"; do
      if ! process_log_line "${line}" scene_loaded had_client busy_while_held reconnect_deadline stable_until "${ignore_until}"; then
        return 0
      fi
    done

    if [[ -n "${stable_until}" && "${SECONDS}" -ge "${stable_until}" ]]; then
      write_supervisor "Client return stayed healthy for ${STABLE_SEC}s - keeping Kit session"
      reconnect_deadline=""
      stable_until=""
    fi

    if [[ -n "${reconnect_deadline}" && -z "${stable_until}" && "${SECONDS}" -ge "${reconnect_deadline}" ]]; then
      write_supervisor "Reconnect window expired (${RECONNECT_WAIT_SEC}s) - recycling Kit immediately"
      RECYCLE_REASON="client-disconnect-timeout"
      RECYCLE_COOLDOWN=0
      return 0
    fi

    sleep 0.5
  done
}

SLOT_PID=""
KIT_PID=""
cleanup_supervisor() {
  write_supervisor "Supervisor stopping - cleaning up Kit"
  stop_office_kit "${KIT_PID:-}" 45 >/dev/null 2>&1 || true
  clear_viewer_slot "supervisor stop"
  if [[ -n "${SLOT_PID}" ]] && kill -0 "${SLOT_PID}" 2>/dev/null; then
    kill "${SLOT_PID}" 2>/dev/null || true
  fi
}
trap cleanup_supervisor EXIT INT TERM

write_supervisor "=== Office Kit recycle supervisor (Linux) ==="
write_supervisor "Pattern=${MATCH_PATTERN} grace=${GRACE_SEC}s cooldown=${COOLDOWN_SEC}s reconnectWait=${RECONNECT_WAIT_SEC}s"
write_supervisor "Viewer disconnect: wait ${RECONNECT_WAIT_SEC}s for reconnect, else recycle immediately"
write_supervisor "Single-viewer claim API: http://127.0.0.1:${VIEWER_SLOT_PORT}/viewer-slot"
write_supervisor "Ctrl+C stops the supervisor (Kit will also be stopped)."

clear_recycle_request
clear_viewer_slot "supervisor start"

python3 "${SCRIPT_DIR}/viewer-slot-server.py" "${VIEWER_SLOT_PORT}" >> "${SUPERVISOR_LOG}" 2>&1 &
SLOT_PID=$!
sleep 0.5

while true; do
  if ! start_office_kit; then
    write_supervisor "Retrying stop+start after ${COOLDOWN_SEC}s..."
    sleep "${COOLDOWN_SEC}"
    continue
  fi

  ignore_until=$((SECONDS + GRACE_SEC))
  write_supervisor "Watching for viewer disconnect / ${MATCH_PATTERN} (grace ${GRACE_SEC}s)"

  wait_for_recycle_trigger "${KIT_PID}" "${KIT_LOG}" "${ignore_until}"

  reason="${RECYCLE_REASON:-unknown}"
  wait_sec="${RECYCLE_COOLDOWN:-${COOLDOWN_SEC}}"

  write_supervisor "Recycle trigger: ${reason} - stopping Kit fully, then cooldown ${wait_sec}s"
  if [[ "${reason}" == "client-disconnect-timeout" ]]; then
    clear_viewer_slot "viewer disconnect timeout"
  fi
  stop_office_kit "${KIT_PID}" 45 >/dev/null 2>&1 || true
  KIT_PID=""
  clear_recycle_request
  if [[ "${wait_sec}" -gt 0 ]]; then
    sleep "${wait_sec}"
  fi
done
