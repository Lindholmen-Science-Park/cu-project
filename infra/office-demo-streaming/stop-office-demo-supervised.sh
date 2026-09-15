#!/usr/bin/env bash
# Stop supervised office demo processes.
#
# Usage:
#   stop-office-demo-supervised.sh              # full stop (systemd ExecStop)
#   stop-office-demo-supervised.sh supervisors-only   # stale manual supervisors only

set -euo pipefail

MODE="${1:-all}"
# When invoked from run-office-demo-supervised.sh, preserve that parent process.
EXCLUDE_PID="${STOP_EXCLUDE_PID:-}"

stop_matching() {
  local pattern="$1"
  local pid
  local -a targets=()
  while read -r pid; do
    [[ -n "${pid}" && "${pid}" != "$$" ]] || continue
    [[ -n "${EXCLUDE_PID}" && "${pid}" == "${EXCLUDE_PID}" ]] && continue
    targets+=("${pid}")
  done < <(pgrep -f "${pattern}" 2>/dev/null || true)
  ((${#targets[@]} == 0)) && return 0
  for pid in "${targets[@]}"; do
    kill -TERM "${pid}" 2>/dev/null || true
  done
  sleep 1
  for pid in "${targets[@]}"; do
    kill -0 "${pid}" 2>/dev/null || continue
    kill -KILL "${pid}" 2>/dev/null || true
  done
}

stop_kit_stack() {
  stop_matching "watch-kit-invalid-state.sh"
  stop_matching "viewer-slot-server.py"
  stop_matching "younite\\.usd_viewer_streaming"
  stop_matching "repo\\.sh launch younite\\.usd_viewer_streaming"
  sleep 2
  stop_matching "younite\\.usd_viewer_streaming"
  stop_matching "repo\\.sh launch younite\\.usd_viewer_streaming"
}

if [[ "${MODE}" == "supervisors-only" ]]; then
  stop_matching "run-office-demo-supervised\\.sh"
  stop_kit_stack
  exit 0
fi

stop_matching "run-office-demo-supervised.sh"
stop_kit_stack

if ss -tln 2>/dev/null | grep -q ':5173 '; then
  while read -r pid; do
    [[ -n "${pid}" ]] || continue
    kill -TERM "${pid}" 2>/dev/null || true
  done < <(ss -tlnp 2>/dev/null | grep ':5173 ' | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u)
fi

exit 0
