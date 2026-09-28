#!/usr/bin/env bash
# Run on a Mac: installs the MQTT forwarder on the Ubuntu host in inventory.ini.
set -euo pipefail

cd "$(dirname "$0")"

if [[ ! -f inventory.ini ]]; then
  cp inventory.ini.example inventory.ini
  echo "Edit ansible/inventory.ini: set YOUR_UBUNTU_HOST and YOUR_SSH_USER, then run this script again." >&2
  exit 1
fi

if grep -q YOUR_UBUNTU_HOST inventory.ini; then
  echo "Edit ansible/inventory.ini: replace YOUR_UBUNTU_HOST and YOUR_SSH_USER." >&2
  exit 1
fi

if [[ ! -f secrets.yml ]]; then
  echo "Missing ansible/secrets.yml (MQTT + AWS ingest). Ask Aki for the filled package." >&2
  exit 1
fi

if ! command -v ansible-playbook >/dev/null 2>&1; then
  if command -v brew >/dev/null 2>&1; then
    echo "Installing Ansible with Homebrew…"
    brew install ansible
  else
    echo "Install Homebrew, then: brew install ansible" >&2
    exit 1
  fi
fi

echo "Connecting to Ubuntu and installing the forwarder."
echo "Enter the Ubuntu sudo password if asked."
exec ansible-playbook -i inventory.ini playbook.yml -e @secrets.yml -K "$@"
