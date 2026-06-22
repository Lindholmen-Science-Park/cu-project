#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KIT_DIR="$ROOT_DIR/kit-app-template-main"
WEB_DIR="$ROOT_DIR/web-viewer-sample-main"
SCENE_NAME="${1:-}"
WEB_PORT="${GOTEVERSE_WEB_PORT:-5173}"
KIT_PID=""
WEB_PID=""

cleanup() {
    local exit_code=$?

    trap - EXIT INT TERM
    if [[ -n "$WEB_PID" ]] && kill -0 "$WEB_PID" >/dev/null 2>&1; then
        kill "$WEB_PID" >/dev/null 2>&1 || true
    fi
    if [[ -n "$KIT_PID" ]] && kill -0 "$KIT_PID" >/dev/null 2>&1; then
        kill "$KIT_PID" >/dev/null 2>&1 || true
    fi
    wait "$WEB_PID" "$KIT_PID" >/dev/null 2>&1 || true

    exit "$exit_code"
}

trap cleanup EXIT INT TERM

load_env() {
    if [[ -f "$ROOT_DIR/.env" ]]; then
        local line key value
        while IFS= read -r line || [[ -n "$line" ]]; do
            line="${line%$'\r'}"
            [[ "$line" =~ ^[[:space:]]*$ ]] && continue
            [[ "$line" =~ ^[[:space:]]*# ]] && continue

            if [[ "$line" =~ ^[[:space:]]*([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]]; then
                key="${BASH_REMATCH[1]}"
                value="${BASH_REMATCH[2]}"
                if [[ "$value" == \"*\" && "$value" == *\" ]]; then
                    value="${value:1:${#value}-2}"
                elif [[ "$value" == \'*\' && "$value" == *\' ]]; then
                    value="${value:1:${#value}-2}"
                fi
                export "$key=$value"
            else
                printf 'WARNING: Skipping unsupported .env line: %s\n' "$line" >&2
            fi
        done < "$ROOT_DIR/.env"
    else
        printf 'WARNING: .env file not found; AI Agent credentials are not set.\n'
        printf '         Copy .env.example to .env if you need remote AI/transit credentials.\n\n'
    fi
}

check_ollama() {
    printf 'Step 0: Checking Ollama service...\n'
    if curl -fsS http://localhost:11434/api/tags >/dev/null 2>&1; then
        printf 'SUCCESS: Ollama is running - AI chat will be available.\n\n'
    else
        cat <<'EOF'
WARNING: Ollama does not appear to be running.

Startup can continue, but local Ollama-backed AI chat features may not work.

EOF
    fi
}

check_kit_gpu_runtime() {
    if ! grep -qi microsoft /proc/version 2>/dev/null; then
        return
    fi

    if [[ "${GOTEVERSE_SKIP_WSL_VULKAN_CHECK:-0}" == "1" ]]; then
        printf 'WARNING: Skipping WSL runtime guard because GOTEVERSE_SKIP_WSL_VULKAN_CHECK=1.\n\n'
        return
    fi

    cat >&2 <<'EOF'
ERROR: WSL is not a supported runtime target for this Kit streaming app.
       The app builds in WSL, but the runtime needs an RTX-capable GPU through
       Vulkan. CUDA/nvidia-smi can work in WSL while Kit's Vulkan GPU
       enumeration still fails.

       Run on native Ubuntu with the NVIDIA Vulkan driver installed, or use the
       existing Windows scripts. To bypass this guard and try anyway, set:

       GOTEVERSE_SKIP_WSL_VULKAN_CHECK=1 ./startstream.sh
EOF
    exit 1
}

ensure_web_dependencies() {
    cd "$WEB_DIR"
    if [[ ! -d node_modules ]]; then
        printf 'Web dependencies are missing; running npm install...\n'
        npm install
    fi
}

ensure_web_port_free() {
    local port="$1"

    if ! command -v python3 >/dev/null 2>&1; then
        printf 'WARNING: python3 not found; cannot preflight web port %s.\n' "$port"
        return
    fi

    if ! python3 - "$port" <<'PY'
import socket
import sys

port = int(sys.argv[1])
sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
try:
    sock.bind(("0.0.0.0", port))
except OSError:
    sys.exit(1)
finally:
    sock.close()
PY
    then
        cat >&2 <<EOF
ERROR: Web viewer port ${port} is already in use.

Another Vite/web viewer process is probably still running. Stop the old
startstream.sh session or kill the process that owns ${port}, then run this
script again. Otherwise your browser may keep loading the old frontend.

Useful checks on Ubuntu:
  ss -ltnp | grep ':${port}'
  pkill -f 'vite.*${port}'
EOF
        exit 1
    fi
}

printf '========================================\n'
printf 'Starting Younite Streaming Services (Viewer Only)\n'
printf '========================================\n\n'

if [[ -n "$SCENE_NAME" ]]; then
    export YOUNITE_SCENE_NAME="$SCENE_NAME"
    printf 'Scene argument detected: %s\n\n' "$YOUNITE_SCENE_NAME"
else
    printf 'No scene argument provided. Defaulting to main_scene.usda\n\n'
fi

check_ollama
load_env
check_kit_gpu_runtime
ensure_web_port_free "$WEB_PORT"

printf 'Step 1: Starting USD Viewer Streaming with Geometry Streaming...\n'
cd "$KIT_DIR"
if [[ -n "$SCENE_NAME" ]]; then
    ./start_streaming.sh "$SCENE_NAME" &
else
    ./start_streaming.sh &
fi
KIT_PID=$!
printf 'USD Viewer Streaming process started with PID %s.\n\n' "$KIT_PID"

printf 'Step 2: Preparing Web App...\n'
ensure_web_dependencies

printf 'Step 3: Building Web App...\n'
cd "$WEB_DIR"
npm run build
printf 'SUCCESS: Web app build completed successfully.\n\n'

printf 'Step 4: Starting Web App...\n'
npm run dev -- --host 0.0.0.0 --port "$WEB_PORT" --strictPort &
WEB_PID=$!

printf '\n========================================\n'
printf 'Streaming services are starting.\n'
printf 'Web Viewer: http://localhost:%s\n' "$WEB_PORT"
printf 'Kit WebRTC signaling: 127.0.0.1:49100\n'
printf 'Press Ctrl+C to stop both processes.\n'
printf '========================================\n\n'

wait -n "$KIT_PID" "$WEB_PID"
