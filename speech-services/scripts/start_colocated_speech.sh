#!/usr/bin/env bash
# Start Whisper + Chatterbox + gateway on loopback. Source colocated env first.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
ENV_FILE="${SPEECH_ENV_FILE:-${ROOT_DIR}/.env.colocated}"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "missing ${ENV_FILE}; run scripts/bootstrap_colocated_worker.sh first" >&2
  exit 1
fi

set -a
# shellcheck disable=SC1090
. "${ENV_FILE}"
set +a

export PATH="${HOME}/.local/bin:${PATH}"
cd "${ROOT_DIR}"

nvidia-smi --query-gpu=name,memory.total,memory.used,memory.free --format=csv || true
exec uv run python scripts/run_local_stack.py --ready-timeout-s 900
