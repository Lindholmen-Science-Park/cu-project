#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="${ROOT}/generated.env"
if [[ -f "${ENV_FILE}" ]]; then
  # shellcheck disable=SC1090
  source "${ENV_FILE}"
fi
API_ENDPOINT="${API_ENDPOINT:-https://2rnjtxuvhj.execute-api.eu-central-1.amazonaws.com}"
QS="${1:-limit=50}"
exec curl -sS "${API_ENDPOINT}/events?${QS}"
