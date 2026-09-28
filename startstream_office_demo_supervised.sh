#!/usr/bin/env bash
# Office internet demo WITH Kit auto-recycle on NVST_R_INVALID_STATE (Linux).
#
# Usage: ./startstream_office_demo_supervised.sh [scene]

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${REPO_ROOT}/infra/office-demo-streaming/run-office-demo-supervised.sh" "$@"
