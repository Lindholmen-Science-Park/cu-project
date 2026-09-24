#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

printf 'Starting Younite USD Viewer Streaming...\n'
printf '=============================================================\n'

if [[ -z "${YOUNITE_SCENE_NAME:-}" ]] && [[ -n "${1:-}" ]]; then
    export YOUNITE_SCENE_NAME="$1"
    printf 'Scene argument detected: %s\n' "$YOUNITE_SCENE_NAME"
fi

scene_name="main_scene.usda"
if [[ -n "${YOUNITE_SCENE_NAME:-}" ]]; then
    scene_name="$YOUNITE_SCENE_NAME"
    if [[ "$scene_name" != *.usda ]]; then
        scene_name="${scene_name}.usda"
    fi
    printf 'Loading scene: %s\n' "$scene_name"
else
    printf 'Using default scene: main_scene.usda\n'
fi

auto_load_arg="--/app/auto_load_usd=./source/data/scenes/${scene_name}"

public_ip_arg=()
if [[ -n "${YOUNITE_STREAM_PUBLIC_IP:-}" ]]; then
    public_ip_arg=(--/exts/omni.kit.livestream.app/primaryStream/publicIp="${YOUNITE_STREAM_PUBLIC_IP}")
    printf 'Stream publicIp override: %s\n' "$YOUNITE_STREAM_PUBLIC_IP"
fi

h264_profile_args=()
if [[ -n "${YOUNITE_H264_MAX_PROFILE:-}" ]]; then
    h264_profile_args=(--/video/maxH264Profile="${YOUNITE_H264_MAX_PROFILE}")
    printf 'H.264 max profile capped: %s\n' "$YOUNITE_H264_MAX_PROFILE"
fi

stream_port_arg=()
if [[ -n "${YOUNITE_STREAM_MEDIA_PORT:-}" ]]; then
    stream_port_arg=(--/exts/omni.kit.livestream.app/primaryStream/streamPort="${YOUNITE_STREAM_MEDIA_PORT}")
    printf 'Stream media UDP port override: %s\n' "$YOUNITE_STREAM_MEDIA_PORT"
fi

tick_rate_arg=()
if [[ -n "${YOUNITE_VIEWPORT_TICK_RATE:-}" ]]; then
    tick_rate_arg=(--/app/viewport/defaults/tickRate="${YOUNITE_VIEWPORT_TICK_RATE}")
    printf 'Viewport tickRate: %s\n' "$YOUNITE_VIEWPORT_TICK_RATE"
fi
printf '\n'

if [[ ! -f "repo.sh" ]]; then
    printf 'ERROR: repo.sh not found. Run from kit-app-template-main.\n' >&2
    exit 1
fi

if [[ "${YOUNITE_SKIP_BUILD:-0}" == "1" ]]; then
    printf 'Skipping repo build (YOUNITE_SKIP_BUILD=1) — using existing _build.\n'
    printf 'Python extensions and .kit settings still load from source.\n\n'
else
    printf 'Building project...\n'
    ./repo.sh build
    printf 'Build completed successfully.\n\n'
fi

printf 'Launching USD Viewer Streaming with RTX Geometry Streaming...\n'
printf 'UJITSO LOD disabled (full-quality geometry for walkthrough experience).\n\n'

export MODEL="${MODEL:-llama3.1-younite}"
printf 'Using AI model: %s\n\n' "$MODEL"

./repo.sh launch younite.usd_viewer_streaming_dev.kit -- \
    "$auto_load_arg" \
    "${public_ip_arg[@]}" \
    "${h264_profile_args[@]}" \
    "${stream_port_arg[@]}" \
    "${tick_rate_arg[@]}" \
    --no-window \
    --enable-crash-reporter \
    --enable-memory-monitoring \
    --enable omni.ujitso.client \
    --/rtx/hydra/geometrystreaming/enabled=true \
    --/UJITSO/enabled=false \
    --/persistent/UJITSO/geometry=false
