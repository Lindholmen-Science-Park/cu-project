#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
test -f "${ROOT_DIR}/.env.colocated"
cp "${ROOT_DIR}/systemd/goteverse-speech.service" /etc/systemd/system/goteverse-speech.service
systemctl daemon-reload
systemctl enable --now goteverse-speech
systemctl is-active goteverse-speech
