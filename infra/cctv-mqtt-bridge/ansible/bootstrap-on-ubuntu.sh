#!/usr/bin/env bash
# Runs on the Ubuntu host (via sudo). Installs Ansible if needed and applies the playbook locally.
set -euo pipefail

cd "$(dirname "$0")"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Re-run as root: sudo bash $0" >&2
  exit 1
fi

if [[ ! -f secrets.yml ]]; then
  echo "secrets.yml is missing next to this script." >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive
export NEEDRESTART_MODE=a
export NEEDRESTART_SUSPEND=1
export PYTHONUNBUFFERED=1
export ANSIBLE_FORCE_COLOR=0
export ANSIBLE_HOST_KEY_CHECKING=False

echo "[goteverse] bootstrap start $(date -Is)"
python3 - <<'PY'
from pathlib import Path
root = Path(".").resolve()
moved = 0
for path in list(root.rglob("*")):
    if not path.is_file():
        continue
    rel = path.name if "\\" in path.name else str(path.relative_to(root))
    if "\\" not in rel:
        continue
    dest = root.joinpath(*rel.split("\\"))
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.resolve() != path.resolve():
        path.replace(dest)
        moved += 1
        print(f"[goteverse] normalized {path} -> {dest}")
print(f"[goteverse] normalized {moved} windows zip paths")
PY
ls -la files templates 2>/dev/null || true
apt-get update -y
apt-get install -y \
  -o Dpkg::Options::=--force-confdef \
  -o Dpkg::Options::=--force-confold \
  ansible python3 python3-venv python3-pip ca-certificates curl
echo "[goteverse] apt done, starting ansible $(date -Is)"

ANSIBLE_CONFIG="${PWD}/ansible.cfg"
export ANSIBLE_CONFIG
stdbuf -oL -eL ansible-playbook -c local -i inventory.local.ini playbook.yml -e @secrets.yml
echo "[goteverse] ansible done $(date -Is)"
