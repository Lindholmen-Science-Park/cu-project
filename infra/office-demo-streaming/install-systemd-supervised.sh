#!/usr/bin/env bash
# Install and enable goteverse-office-demo-supervised systemd unit.
#
# Usage (from repo root):
#   sudo infra/office-demo-streaming/install-systemd-supervised.sh

set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run with sudo: sudo $0" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
UNIT_NAME="goteverse-office-demo-supervised.service"
UNIT_SRC="${SCRIPT_DIR}/systemd/${UNIT_NAME}"
UNIT_DST="/etc/systemd/system/${UNIT_NAME}"

chmod +x \
  "${REPO_ROOT}/startstream_office_demo_supervised.sh" \
  "${SCRIPT_DIR}/run-office-demo-supervised.sh" \
  "${SCRIPT_DIR}/stop-office-demo-supervised.sh" \
  "${SCRIPT_DIR}/watch-kit-invalid-state.sh" \
  "${SCRIPT_DIR}/viewer-slot-server.py" \
  "${REPO_ROOT}/kit-app-template-main/repo.sh" \
  "${REPO_ROOT}/kit-app-template-main/tools/package.sh" \
  "${REPO_ROOT}/kit-app-template-main/tools/packman/python.sh" \
  "${REPO_ROOT}/kit-app-template-main/tools/packman/packman"

# Rewrite paths if repo is not at the default location.
sed "s|/home/local-admin/Goteverse/goteverse_omniverse_study|${REPO_ROOT}|g" \
  "${UNIT_SRC}" > "${UNIT_DST}"

systemctl daemon-reload
systemctl enable "${UNIT_NAME}"

echo
echo "Installed ${UNIT_DST}"
echo
echo "Before first start, ensure:"
echo "  1) npm install in web-viewer-sample-main"
echo "  2) Kit built at least once (cd kit-app-template-main && ./repo.sh build)"
echo "  3) NVIDIA driver + active desktop/GPU session (DISPLAY=:0 in unit file)"
echo "  4) Firewall forwards TCP 5173, TCP/UDP 49100, UDP 49101-49200"
echo
echo "Start now:"
echo "  sudo systemctl start ${UNIT_NAME}"
echo
echo "Status / logs:"
echo "  systemctl status ${UNIT_NAME}"
echo "  journalctl -u ${UNIT_NAME} -f"
echo "  tail -f ${REPO_ROOT}/infra/office-demo-streaming/logs/kit-supervisor.log"
