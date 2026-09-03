#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KIT_DIR="$ROOT_DIR/kit-app-template-main"
DATA_DIR="$KIT_DIR/source/data"
TOOLS_REQ="$DATA_DIR/Assets/Tools/requirements.txt"
TOOLS_VENV="$KIT_DIR/_tools_venv"

log() {
    printf '\n%s\n%s\n%s\n' "----------------------------------------" "$1" "----------------------------------------"
}

warn() {
    printf 'WARNING: %s\n' "$1" >&2
}

require_command() {
    local name="$1"
    local install_hint="$2"

    if ! command -v "$name" >/dev/null 2>&1; then
        printf 'ERROR: Required command not found: %s\n' "$name" >&2
        printf '       Install it with: %s\n' "$install_hint" >&2
        exit 1
    fi
}

check_assets() {
    local missing=0
    local required_paths=(
        "$DATA_DIR/nucleus/skandinavium/Skandinavium.usda"
        "$DATA_DIR/nucleus/skandinavium/Assets"
        "$DATA_DIR/nucleus/city_tiles/Tiles"
        "$DATA_DIR/nucleus/city_tiles/References"
        "$DATA_DIR/nucleus/symbolic_buildings"
        "$DATA_DIR/nucleus/videos"
        "$DATA_DIR/nucleus/sounds"
    )

    for path in "${required_paths[@]}"; do
        if [[ ! -e "$path" ]]; then
            printf 'MISSING: %s\n' "${path#"$ROOT_DIR"/}" >&2
            missing=1
        fi
    done

    if [[ "$missing" -ne 0 ]]; then
        cat >&2 <<EOF

ERROR: Required local Nucleus assets are missing.
       Extract the asset archive so it creates:
       kit-app-template-main/source/data/nucleus/...

       Example:
       unzip -oq ~/Downloads/nucleus.zip -d kit-app-template-main/source/data -x '__MACOSX/*' '*/._*' '._*'
EOF
        exit 1
    fi
}

create_tools_venv() {
    if [[ -x "$TOOLS_VENV/bin/python" ]]; then
        return
    fi

    printf 'Creating Python tools environment at %s\n' "${TOOLS_VENV#"$ROOT_DIR"/}"
    if python3 -m venv "$TOOLS_VENV"; then
        return
    fi

    if command -v uv >/dev/null 2>&1; then
        printf 'python3 -m venv failed; retrying with uv.\n'
        uv venv "$TOOLS_VENV"
        return
    fi

    cat >&2 <<'EOF'
ERROR: Could not create the Python tools virtualenv.
       Install python3.12-venv and retry:
       sudo apt-get install -y python3.12-venv
EOF
    exit 1
}

install_tool_requirements() {
    if [[ ! -f "$TOOLS_REQ" ]]; then
        printf 'NOTE: No Tools requirements file found; skipping Python dependency install.\n'
        return
    fi

    local py="$TOOLS_VENV/bin/python"
    printf 'Installing Python tool dependencies from %s\n' "${TOOLS_REQ#"$ROOT_DIR"/}"

    if "$py" -m pip --version >/dev/null 2>&1; then
        "$py" -m pip install --disable-pip-version-check -r "$TOOLS_REQ"
        return
    fi

    if command -v uv >/dev/null 2>&1; then
        uv pip install --python "$py" -r "$TOOLS_REQ"
        return
    fi

    cat >&2 <<'EOF'
ERROR: The tools virtualenv has no pip, and uv is not available.
       Install python3.12-venv or uv, then retry.
EOF
    exit 1
}

printf '========================================\n'
printf 'Goteverse Project Setup (Ubuntu/Linux)\n'
printf '========================================\n'

log "Step 0: Checking local prerequisites"
require_command python3 "sudo apt-get install -y python3 python3.12-venv"
require_command curl "sudo apt-get install -y curl"

if command -v git-lfs >/dev/null 2>&1; then
    git lfs install --local >/dev/null 2>&1 || warn "git lfs install --local failed; continuing."
else
    warn "git-lfs is not installed. Install it with: sudo apt-get install -y git-lfs"
fi

if command -v nvidia-smi >/dev/null 2>&1; then
    nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader || true
else
    warn "nvidia-smi was not found. Kit streaming may fail without a visible NVIDIA GPU."
fi

log "Step 1: Checking local Nucleus assets"
check_assets
printf 'OK: Required local assets are present.\n'

log "Step 2: Installing Python dependencies"
create_tools_venv
install_tool_requirements
printf 'OK: Python dependencies are installed.\n'

log "Step 3: Running post-processing scripts"
TOOLS_PYTHON="$TOOLS_VENV/bin/python" "$ROOT_DIR/runscripts.sh"

printf '\n========================================\n'
printf 'Setup complete.\n'
printf 'NOTE: Nucleus pull is intentionally skipped on Linux local setup.\n'
printf '========================================\n'
