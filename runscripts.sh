#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOLS_DIR="$ROOT_DIR/kit-app-template-main/source/data/Assets/Tools"
DEFAULT_TOOLS_PYTHON="$ROOT_DIR/kit-app-template-main/_tools_venv/bin/python"
PYTHON_BIN="${TOOLS_PYTHON:-}"

if [[ -z "$PYTHON_BIN" ]]; then
    if [[ -x "$DEFAULT_TOOLS_PYTHON" ]]; then
        PYTHON_BIN="$DEFAULT_TOOLS_PYTHON"
    else
        PYTHON_BIN="python3"
    fi
fi

run_script() {
    local index="$1"
    local label="$2"
    local script="$3"

    printf '[%s] %s\n' "$index" "$label"
    "$PYTHON_BIN" "$TOOLS_DIR/$script"
    printf '    OK: %s\n\n' "$label"
}

printf '========================================\n'
printf 'Running Post-Processing Scripts\n'
printf '========================================\n\n'

run_script 1 "Generating seasonal tree textures..." "generate_seasonal_textures.py"
run_script 2 "Generating frost terrain textures..." "generate_frost_textures.py"

printf '========================================\n'
printf 'Post-processing complete.\n'
printf '========================================\n'
