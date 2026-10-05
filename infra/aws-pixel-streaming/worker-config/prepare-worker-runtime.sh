#!/bin/bash
# Wait until instance user-data has written this boot's runtime env.
set -euo pipefail

READY=/opt/goteverse/config/bootstrap-complete
ENV_FILE=/opt/goteverse/config/worker-runtime.env

for _ in $(seq 1 180); do
  if [ -f "$READY" ] && [ -f "$ENV_FILE" ]; then
    exit 0
  fi
  sleep 2
done

if [ ! -f "$ENV_FILE" ]; then
  echo "worker-runtime.env missing; Kit streaming cannot start" >&2
  exit 1
fi

exit 0
