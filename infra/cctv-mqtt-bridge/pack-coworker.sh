#!/usr/bin/env bash
# Build coworker zips (Windows primary, Mac leftover). Includes secrets.yml; do not commit dist/.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"

if [[ ! -f "${ROOT}/ansible/secrets.yml" ]]; then
  echo "Run terraform apply first so ansible/secrets.yml exists." >&2
  exit 1
fi

stage_common() {
  local stage="$1"
  mkdir -p "${stage}"
  cp "${ROOT}/ansible/ansible.cfg" "${stage}/"
  cp "${ROOT}/ansible/playbook.yml" "${stage}/"
  cp "${ROOT}/ansible/inventory.local.ini" "${stage}/"
  cp "${ROOT}/ansible/inventory.ini.example" "${stage}/"
  cp "${ROOT}/ansible/secrets.yml" "${stage}/"
  cp "${ROOT}/ansible/bootstrap-on-ubuntu.sh" "${stage}/"
  cp -R "${ROOT}/ansible/files" "${stage}/files"
  cp -R "${ROOT}/ansible/templates" "${stage}/templates"
  rm -f "${stage}/files/test_mqtt_forwarder.py" "${stage}/files/"*.pyc
  rm -rf "${stage}/files/__pycache__"
  chmod +x "${stage}/bootstrap-on-ubuntu.sh"
}

pack_zip() {
  local name="$1"
  rm -f "${ROOT}/dist/${name}.zip"
  (
    cd "${ROOT}/dist"
    zip -qry "${name}.zip" "${name}"
  )
  echo "Package: ${ROOT}/dist/${name}.zip"
}

rm -rf "${ROOT}/dist/cctv-mqtt-forwarder-windows" "${ROOT}/dist/cctv-mqtt-forwarder-mac"
mkdir -p "${ROOT}/dist"

WIN="${ROOT}/dist/cctv-mqtt-forwarder-windows"
stage_common "${WIN}"
cp "${ROOT}/ansible/run-from-windows.ps1" "${WIN}/"
cp "${ROOT}/ansible/windows.env.example" "${WIN}/"
cp "${ROOT}/ansible/windows.env.example" "${WIN}/windows.env"
cp "${ROOT}/ansible/COWORKER.md" "${WIN}/README.md"
pack_zip cctv-mqtt-forwarder-windows

MAC="${ROOT}/dist/cctv-mqtt-forwarder-mac"
stage_common "${MAC}"
cp "${ROOT}/ansible/run-from-mac.sh" "${MAC}/"
cp "${ROOT}/ansible/COWORKER.md" "${MAC}/README.md"
chmod +x "${MAC}/run-from-mac.sh"
pack_zip cctv-mqtt-forwarder-mac
